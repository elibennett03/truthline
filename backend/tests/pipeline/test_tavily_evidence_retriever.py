import asyncio
import json
from collections.abc import Callable

import httpx
import pytest

from truthline_backend.pipeline.models import Claim, Source
from truthline_backend.pipeline.tavily_evidence_retriever import (
    RetrievalError,
    TavilyEvidenceRetriever,
    check_source_quality,
    domain_heir,
    parse_tavily_response,
)
from truthline_backend.rate_limit import RateLimitExceeded

CLAIM = Claim(id="c1", segment_id="s1", text="The Eiffel Tower is 500 metres tall.")


def result(url: str, title: str = "Title", content: str = "Snippet.") -> dict:
    return {"url": url, "title": title, "content": content, "score": 0.9}


def answer(response: httpx.Response) -> Callable[[httpx.Request], httpx.Response]:
    """A Tavily stand-in that gives the same response to every request."""
    return lambda request: response


def ok(*results: dict) -> Callable[[httpx.Request], httpx.Response]:
    """A Tavily stand-in that answers every search with `results`."""
    body = {"query": "q", "results": list(results), "response_time": "1.2"}
    return answer(httpx.Response(200, json=body))


class RecordingLimiter:
    """Counts `acquire` calls, or raises like a used-up quota."""

    def __init__(self, raises: bool = False) -> None:
        self.acquired = 0
        self._raises = raises

    async def acquire(self, cost: float = 1) -> None:
        if self._raises:
            raise RateLimitExceeded("quota used up")
        self.acquired += 1


def retriever(handler: Callable[[httpx.Request], httpx.Response], **kwargs):
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    kwargs.setdefault("rate_limiter", RecordingLimiter())
    return TavilyEvidenceRetriever(client=client, api_key="tvly-test", **kwargs)


def retrieve(retriever: TavilyEvidenceRetriever, claim: Claim = CLAIM) -> list[Source]:
    return asyncio.run(retriever.retrieve(claim))


def test_runs_a_basic_search_for_the_claim_text_with_the_api_key():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return ok()(request)

    retrieve(retriever(handler))

    [request] = requests
    assert str(request.url) == "https://api.tavily.com/search"
    assert request.headers["Authorization"] == "Bearer tvly-test"
    body = json.loads(request.content)
    assert body["query"] == CLAIM.text
    assert body["search_depth"] == "basic"
    assert body["max_results"] == 5
    assert body["include_answer"] is False


def test_turns_each_result_into_a_source():
    handler = ok(
        result("https://en.wikipedia.org/wiki/Eiffel_Tower", "Eiffel Tower", "330 m."),
        result("https://www.britannica.com/x", "Britannica", "It is 330 m tall."),
    )

    sources = retrieve(retriever(handler))

    assert sources == [
        Source(
            url="https://en.wikipedia.org/wiki/Eiffel_Tower",
            title="Eiffel Tower",
            snippet="330 m.",
            quality=0.55,
        ),
        Source(
            url="https://www.britannica.com/x",
            title="Britannica",
            snippet="It is 330 m tall.",
            quality=0.88,
        ),
    ]


def test_no_results_give_no_sources():
    assert retrieve(retriever(ok())) == []


def test_untitled_results_use_the_url_and_urlless_ones_are_skipped():
    handler = ok(result("https://a.example", title=" "), result("", title="No URL"))

    sources = retrieve(retriever(handler))

    assert [(s.url, s.title) for s in sources] == [
        ("https://a.example", "https://a.example")
    ]


def test_long_snippets_are_cut_at_a_word_boundary():
    handler = ok(result("https://a.example", content="word " * 100))

    [source] = retrieve(retriever(handler, max_snippet_chars=52))

    assert len(source.snippet) <= 52
    assert source.snippet.endswith("word…")


def test_long_claims_are_cut_to_tavilys_query_limit():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return ok()(request)

    retrieve(retriever(handler), Claim(id="c", segment_id="s", text="x" * 500))

    assert len(json.loads(requests[0].content)["query"]) == 400


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (401, "rejected the API key"),
        (432, "credits are used up"),
        (500, "HTTP 500"),
    ],
)
def test_error_responses_raise_with_a_readable_reason(status: int, message: str):
    handler = answer(httpx.Response(status, json={"detail": {}}))

    with pytest.raises(RetrievalError, match=message):
        retrieve(retriever(handler))


def test_network_errors_raise():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route to host", request=request)

    with pytest.raises(RetrievalError, match="Tavily search failed"):
        retrieve(retriever(handler))


def test_an_unexpected_body_raises():
    handler = answer(httpx.Response(200, text="<html>oops</html>"))

    with pytest.raises(RetrievalError, match="Unexpected Tavily response"):
        retrieve(retriever(handler))


def test_acquires_the_rate_limiter_before_every_search():
    limiter = RecordingLimiter()
    search = retriever(ok(), rate_limiter=limiter)

    retrieve(search)
    retrieve(search)

    assert limiter.acquired == 2


def test_a_used_up_quota_raises_without_searching():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return ok()(request)

    with pytest.raises(RetrievalError, match="quota used up"):
        retrieve(retriever(handler, rate_limiter=RecordingLimiter(raises=True)))
    assert requests == []


def test_domain_heir_lists_the_domain_and_its_parents() -> None:
    assert domain_heir("https://www.one.hello.example.com:8443/page") == [
        "one.hello.example.com",
        "hello.example.com",
        "example.com",
    ]


def test_check_source_quality_uses_the_parent_domain_rating() -> None:
    assert check_source_quality("https://apnews.com/article/x") == 0.95
    assert check_source_quality("https://www.bbc.co.uk/news/x") == 0.92
    assert check_source_quality("https://edition.cnn.com/x") == 0.82


def test_check_source_quality_is_none_for_unrated_or_broken_urls() -> None:
    assert check_source_quality("https://unknown-blog.example/x") is None
    assert check_source_quality("not a url") is None
    assert check_source_quality("http://[::1") is None


def test_parsed_sources_carry_the_site_rating() -> None:
    body = json.dumps(
        {"results": [result("https://reuters.com/a"), result("https://x.example/b")]}
    ).encode()
    sources = parse_tavily_response(body, max_snippet_chars=100)
    assert [source.quality for source in sources] == [0.95, None]
