import asyncio
import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from truthline_backend.pipeline.models import LinkText
from truthline_backend.pipeline.tavily_link_reader import (
    LinkError,
    TavilyLinkReader,
    article_text,
    page_title,
    shorten_to_sentences,
    video_transcript,
)
from truthline_backend.rate_limit import RateLimitExceeded

PROSE = "Napoleon was close to average height for the French men of his era."

PAGE = f"""\
[Jump to content](#bodyContent)

[![](/logo.svg) ![Wiki](/mark.svg)](/wiki/Main_Page)

* [(Top)](#)
* [1 Etymology](#Etymology)

# Napoleon *complex*

![A cartoon](https://example.com/a(1).jpg)
{PROSE}[[1]](#cite_note-1)

## Research

The [myth](/w/Myth "Myth") was spread by **British** artists then.[2][citation needed]
* A list item that is a full sentence of prose stays in the text.
* [Home page of the site](/a) [About the people here](/b) [Contact us today please](/c).
| A table row | that is long | enough to count as many words in a line. |

Short line.
A long line that has no sentence ending so it is a label not prose at all

## See also

This related material is after the end of the article and should go.
"""


def ok(content: str | None) -> Callable[[httpx.Request], httpx.Response]:
    body = {"results": [{"url": "u", "raw_content": content}], "failed_results": []}
    return lambda request: httpx.Response(200, json=body)


def failed() -> Callable[[httpx.Request], httpx.Response]:
    body = {"results": [], "failed_results": [{"url": "u", "error": "Failed"}]}
    return lambda request: httpx.Response(200, json=body)


class NoLimit:
    async def acquire(self, cost: float = 1) -> None:
        pass


def reader(handler, **kwargs) -> TavilyLinkReader:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    kwargs.setdefault("rate_limiter", NoLimit())
    return TavilyLinkReader(client=client, api_key="tvly-test", **kwargs)


def read(handler, url: str = "https://example.com/a", **kwargs) -> LinkText:
    return asyncio.run(reader(handler, **kwargs).read(url))


def test_article_text_keeps_only_the_prose():
    assert article_text(PAGE).splitlines() == [
        PROSE,
        "The myth was spread by British artists then.",
        "A list item that is a full sentence of prose stays in the text.",
    ]


def test_an_end_section_at_the_top_does_not_end_the_article():
    text = (
        f"## Related stories\n\n{PROSE}\n\n"
        "## Notes\n\nThis comes after the notes section."
    )

    assert article_text(text) == PROSE


def test_underscores_inside_words_survive():
    line = "The variable snake_case_name is used in the program all the time."

    assert article_text(line) == line


def test_page_title_is_the_first_heading_without_markup():
    assert page_title(PAGE, "https://example.com/a") == "Napoleon complex"


def test_page_title_falls_back_to_the_host():
    assert page_title("No heading.", "https://example.com/a") == "example.com"


def test_video_transcript_has_only_the_spoken_words():
    markdown = (
        "# A video\n### Description\nNot this part.\n### Transcript\n"
        "[0:01] [Music]\n[0:05] ♪ Mars has two moons ♪\n[1:02:03] called Phobos.\n"
    )

    assert video_transcript(markdown) == "Mars has two moons called Phobos."


def test_a_video_without_a_transcript_section_has_no_words():
    assert video_transcript("# A video\n### Description\nHello.") == ""


def test_shorten_cuts_at_a_sentence_end():
    text = "One two. Three four! Five six seven."

    assert shorten_to_sentences(text, 22) == "One two. Three four!"
    assert shorten_to_sentences(text, 100) == text


def test_shorten_cuts_at_a_word_if_there_is_no_sentence_end():
    assert shorten_to_sentences("one two three four", 9) == "one two"


def test_read_asks_tavily_for_the_page_with_the_key():
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return ok(PAGE)(request)

    read(handler)

    assert str(requests[0].url) == "https://api.tavily.com/extract"
    assert requests[0].headers["Authorization"] == "Bearer tvly-test"
    assert json.loads(requests[0].content)["urls"] == ["https://example.com/a"]


def test_read_cuts_long_text_and_says_how_much_there_was():
    sentence = "Mars has two moons called Phobos and Deimos today. "

    link = read(ok(sentence * 100), max_chars=120)

    assert len(link.text) <= 120
    assert link.text.endswith("Deimos today.")
    assert link.total_chars == len(sentence * 100) - 1


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=abc",
        "https://youtu.be/abc",
        "https://m.youtube.com/watch?v=abc",
    ],
)
def test_youtube_links_use_the_transcript(url: str):
    markdown = f"# A video\n{PROSE}\n### Transcript\n[0:01] Spoken words"

    assert read(ok(markdown), url=url).text == "Spoken words"


def test_a_video_with_no_transcript_is_an_error():
    with pytest.raises(LinkError, match="no transcript"):
        read(ok("# A video\n### Description\nHello."), url="https://youtu.be/abc")


def test_a_page_with_no_prose_is_an_error():
    with pytest.raises(LinkError, match="article text"):
        read(ok("# Menu\n* [Home](/)\n"))


@pytest.mark.parametrize("handler", [failed(), ok(None), ok("")])
def test_a_page_tavily_could_not_read_is_an_error(handler):
    with pytest.raises(LinkError, match="Is the link right"):
        read(handler)


@pytest.mark.parametrize(
    ("status", "message"), [(401, "API key"), (432, "credits"), (500, "HTTP 500")]
)
def test_error_statuses_say_what_went_wrong(status: int, message: str):
    with pytest.raises(LinkError, match=message):
        read(lambda request: httpx.Response(status))


def test_an_unexpected_answer_is_an_error():
    with pytest.raises(LinkError, match="unexpected"):
        read(lambda request: httpx.Response(200, content=b"not json"))


def test_a_network_failure_is_an_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    with pytest.raises(LinkError, match="Couldn't reach"):
        read(handler)


def test_a_used_up_rate_limit_is_an_error():
    class UsedUp:
        async def acquire(self, cost: float = 1) -> None:
            raise RateLimitExceeded("quota used up")

    with pytest.raises(LinkError, match="quota used up"):
        read(ok(PAGE), rate_limiter=UsedUp())


def test_link_text_serializes_like_the_shared_fixture():
    fixture = json.loads(
        (Path(__file__).parents[1] / "fixtures" / "link_text.json").read_text("utf-8")
    )
    link = LinkText(
        title="Napoleon complex",
        text="Napoleon was close to average height for his era.",
        total_chars=4911,
    )

    assert link.model_dump(by_alias=True) == fixture
