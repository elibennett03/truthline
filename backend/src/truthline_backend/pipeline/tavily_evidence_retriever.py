"""Evidence retrieval priority 1: the Tavily Search API (AGENTS.md section 2.1)."""

import logging
import re
import time
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ValidationError

from truthline_backend.config import get_settings
from truthline_backend.pipeline.models import NEWS_SOURCE_QUALITY, Claim, Source
from truthline_backend.pipeline.stages import EvidenceRetriever
from truthline_backend.rate_limit import (
    RateLimit,
    RateLimitExceeded,
    SlidingWindowRateLimiter,
)

logger = logging.getLogger(__name__)

TAVILY_SEARCH_URL = "https://api.tavily.com/search"

# Tavily's limits for a free development key (docs.tavily.com, checked
# 2026-10-21): 100 requests/min, and 1,000 credits a month on the free plan,
# where a basic search costs 1 credit. Monthly credits outlive the process,
# so they aren't tracked here: once they run out Tavily answers 432.
TAVILY_LIMITS = (RateLimit(max_calls=100, period=60),)

# Tavily rejects longer queries.
MAX_QUERY_CHARS = 400

# Everything that uses the key shares one limiter.
shared_tavily_limiter = SlidingWindowRateLimiter("Tavily", TAVILY_LIMITS)

_STATUS_MESSAGES = {
    401: "Tavily rejected the API key (check TAVILY_API_KEY in backend/.env)",
    429: "Tavily is rate limiting us",
    432: "this month's free Tavily credits are used up",
    433: "the Tavily pay-as-you-go limit is reached",
}


def tavily_failure(status_code: int) -> str:
    """What an error status from Tavily means, in words."""
    return _STATUS_MESSAGES.get(status_code, f"Tavily answered HTTP {status_code}")


class RetrievalError(RuntimeError):
    """The web search failed."""


class TavilyResult(BaseModel):
    """One result in Tavily's search response. Other fields are ignored."""

    url: str = ""
    title: str = ""
    content: str = ""


class TavilyResponse(BaseModel):
    """Tavily's search response. Other fields are ignored."""

    results: list[TavilyResult] = []


def domain_heir(url: str) -> list[str]:
    """The site's domain and each parent, down to the last two labels.

    >>> domain_heir("https://one.hello.example.com/page")
    ['one.hello.example.com', 'hello.example.com', 'example.com']
    """
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return []
    domain = re.sub(r"^www\.", "", host.strip(".").lower())
    labels = domain.split(".")
    return [".".join(labels[i:]) for i in range(max(len(labels) - 1, 1))]


def check_source_quality(url: str) -> float | None:
    """The site's rating in `NEWS_SOURCE_QUALITY`, or None if it has none.

    A subdomain gets its parent's rating, so edition.cnn.com counts as cnn.com.
    """
    for domain in domain_heir(url):
        if (quality := NEWS_SOURCE_QUALITY.get(domain)) is not None:
            return quality
    return None


def parse_tavily_response(body: bytes, max_snippet_chars: int) -> list[Source]:
    """The sources in a Tavily search response body.

    Raises `RetrievalError` if the body isn't the expected JSON.
    """
    try:
        response = TavilyResponse.model_validate_json(body)
    except ValidationError as error:
        raise RetrievalError(f"Unexpected Tavily response: {error}") from error
    return [
        Source(
            url=result.url,
            title=result.title.strip() or result.url,
            snippet=_shorten(" ".join(result.content.split()), max_snippet_chars),
            quality=check_source_quality(result.url),
        )
        for result in response.results
        if result.url
    ]


class TavilyEvidenceRetriever(EvidenceRetriever):
    """Searches the web for each claim with Tavily's basic search.

    The claim text itself is the query. Each result becomes a `Source` whose
    snippet is the most relevant text Tavily found on that page.

    Requests are throttled to stay under Tavily's per-minute limit. Raises
    `RetrievalError` if the search fails.
    """

    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        api_key: str | None = None,
        max_results: int = 5,
        chunks_per_source: int = 2,
        max_snippet_chars: int = 700,
        timeout: float = 10.0,
        rate_limiter: SlidingWindowRateLimiter | None = None,
    ) -> None:
        if api_key is None:
            secret = get_settings().tavily_api_key
            if secret is None:
                raise RuntimeError("TAVILY_API_KEY is not set (see backend/.env).")
            api_key = secret.get_secret_value()
        self._client = client or httpx.AsyncClient()
        self._api_key = api_key
        self._max_results = max_results
        self._chunks_per_source = chunks_per_source
        self._max_snippet_chars = max_snippet_chars
        self._timeout = timeout
        self._rate_limiter = rate_limiter or shared_tavily_limiter

    async def retrieve(self, claim: Claim) -> list[Source]:
        """Return up to `max_results` web sources about the claim."""
        try:
            await self._rate_limiter.acquire()
            started = time.perf_counter()
            response = await self._client.post(
                TAVILY_SEARCH_URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "query": claim.text[:MAX_QUERY_CHARS],
                    "search_depth": "basic",
                    "max_results": self._max_results,
                    "chunks_per_source": self._chunks_per_source,
                    "include_answer": False,
                    "include_raw_content": False,
                },
                timeout=self._timeout,
            )
        except RateLimitExceeded as error:
            raise RetrievalError(str(error)) from error
        except httpx.HTTPError as error:
            raise RetrievalError(f"Tavily search failed: {error!r}") from error

        if response.status_code != 200:
            raise RetrievalError(
                f"Search failed: {tavily_failure(response.status_code)}"
            )
        sources = parse_tavily_response(response.content, self._max_snippet_chars)
        logger.info(
            "Found %d sources in %.0f ms for: %s",
            len(sources),
            (time.perf_counter() - started) * 1000,
            claim.text,
        )
        return sources


def _shorten(text: str, max_chars: int) -> str:
    """`text` cut to at most `max_chars`, at a word boundary, with an ellipsis."""
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rsplit(" ", 1)[0] + "…"
