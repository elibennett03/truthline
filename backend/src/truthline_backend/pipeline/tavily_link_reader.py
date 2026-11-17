"""Turns a link into text to check, with Tavily's Extract API (AGENTS.md 4.2).

Tavily fetches the page, so the backend never connects to a URL someone typed,
and a link can't be used to reach machines on the demo's network. It returns
web pages as markdown, and YouTube videos as markdown with a transcript section.
This module reduces that to plain sentences. From there a link is like any
other text, so the app sends it through the usual text path.
"""

import logging
import re
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ValidationError

from truthline_backend.config import get_settings
from truthline_backend.pipeline.models import LinkText
from truthline_backend.pipeline.tavily_evidence_retriever import (
    shared_tavily_limiter,
    tavily_failure,
)
from truthline_backend.rate_limit import RateLimiter, RateLimitExceeded

logger = logging.getLogger(__name__)

TAVILY_EXTRACT_URL = "https://api.tavily.com/extract"

# About 2 to 3 minutes of speech. Articles state facts far more densely than
# conversations do, and each claim uses thousands of tokens of the free tier's
# daily limit, so only the start of a long page is checked.
MAX_LINK_CHARS = 2_500

# A kept line needs this many words, which drops menus, captions and headlines.
MIN_WORDS_IN_LINE = 8

_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
_TRANSCRIPT_HEADING = re.compile(r"^#+\s*transcript\s*$", re.IGNORECASE | re.MULTILINE)
_CAPTION_NOISE = re.compile(r"\[[^\]]*\]|♪")

_IMAGE = re.compile(r"!\[[^\]]*\]\((?:[^()]|\([^()]*\))*\)")
_LINK = re.compile(r"\[([^\]]*)\]\((?:[^()]|\([^()]*\))*\)")
_CITATION = re.compile(
    r"\[(?:\d+|[a-z]|[^\]]*needed[^\]]*|\*[^\]]*\*)\]", re.IGNORECASE
)
_BULLET = re.compile(r"^\s*(?:[*+-]|\d+\.)\s+")
_EMPHASIS = re.compile(r"(?<!\w)[*_`]{1,3}(?=\S)|(?<=\S)[*_`]{1,3}(?!\w)")
_HEADING = re.compile(r"^#+\s*(.*?)\s*#*$")
# Sections that end an article's own text, whatever comes after them.
_END_OF_ARTICLE = re.compile(
    r"^(references|notes|see also|external links|further reading|bibliography"
    r"|sources|citations|footnotes|related (articles|stories)|comments)$",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"[.!?][\"'”’)]*$")
_LAST_SENTENCE_END = re.compile(r".*[.!?][\"'”’)]*(?=\s)", re.DOTALL)


class LinkError(RuntimeError):
    """The link couldn't be turned into text. The message is safe to show."""


class _ExtractResult(BaseModel):
    url: str = ""
    raw_content: str | None = None


class _ExtractFailure(BaseModel):
    url: str = ""
    error: str = ""


class _ExtractResponse(BaseModel):
    results: list[_ExtractResult] = []
    failed_results: list[_ExtractFailure] = []


def page_title(markdown: str, url: str) -> str:
    """The page's first top-level heading, or else the link's host."""
    for line in markdown.splitlines():
        if line.startswith("# ") and (title := _strip_markup(line[2:]).strip()):
            return title
    return urlsplit(url).hostname or url


def article_text(markdown: str) -> str:
    """The prose of a web page in Tavily's markdown, one paragraph per line."""
    paragraphs = []
    for raw_line in markdown.splitlines():
        if heading := _HEADING.match(raw_line.strip()):
            if paragraphs and _END_OF_ARTICLE.match(_strip_markup(heading[1]).strip()):
                break
            continue
        if raw_line.lstrip().startswith("|"):  # A table row.
            continue
        line = _strip_markup(raw_line)
        words = len(line.split())
        if words < MIN_WORDS_IN_LINE or not _SENTENCE_END.search(line):
            continue
        # Mostly links is a menu or a list of related stories, even if long.
        linked_words = sum(len(m[1].split()) for m in _LINK.finditer(raw_line))
        if linked_words * 2 > words:
            continue
        paragraphs.append(line)
    return "\n".join(paragraphs)


def video_transcript(markdown: str) -> str:
    """The spoken words of a video in Tavily's markdown, or "" if it has none.

    Timestamps and sound labels like "[Music]" are removed.
    """
    heading = _TRANSCRIPT_HEADING.search(markdown)
    if heading is None:
        return ""
    return " ".join(_CAPTION_NOISE.sub(" ", markdown[heading.end() :]).split())


def shorten_to_sentences(text: str, max_chars: int) -> str:
    """`text` cut to at most `max_chars`, at a sentence end if there is one."""
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    if sentence := _LAST_SENTENCE_END.match(cut):
        return sentence[0].rstrip()
    return cut.rsplit(" ", 1)[0]


def _strip_markup(line: str) -> str:
    line = _IMAGE.sub("", line)
    # Citations first: "[[1]](#cite-1)" is only a link once the "[1]" has gone.
    line = _CITATION.sub("", line)
    line = _LINK.sub(r"\1", line)
    line = _CITATION.sub("", line)
    line = _BULLET.sub("", line)
    line = _EMPHASIS.sub("", line)
    return " ".join(line.split())


class TavilyLinkReader:
    """Gets the text behind a link. Raises `LinkError` if there's none to check."""

    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        api_key: str | None = None,
        timeout: float = 30.0,
        rate_limiter: RateLimiter | None = None,
        max_chars: int = MAX_LINK_CHARS,
    ) -> None:
        if api_key is None:
            secret = get_settings().tavily_api_key
            if secret is None:
                raise LinkError("TAVILY_API_KEY is not set (see backend/.env).")
            api_key = secret.get_secret_value()
        self._client = client or httpx.AsyncClient()
        self._api_key = api_key
        self._timeout = timeout
        self._rate_limiter = rate_limiter or shared_tavily_limiter
        self._max_chars = max_chars

    async def read(self, url: str) -> LinkText:
        """The readable text at `url`, cut to `max_chars`."""
        markdown = await self._extract(url)
        if urlsplit(url).hostname in _YOUTUBE_HOSTS:
            text = video_transcript(markdown)
            if not text:
                raise LinkError("That video has no transcript to check.")
        else:
            text = article_text(markdown)
            if not text:
                raise LinkError("Couldn't find any article text on that page.")
        logger.info("Read %d characters from %s", len(text), url)
        return LinkText(
            title=page_title(markdown, url),
            text=shorten_to_sentences(text, self._max_chars),
            total_chars=len(text),
        )

    async def _extract(self, url: str) -> str:
        try:
            await self._rate_limiter.acquire()
            response = await self._client.post(
                TAVILY_EXTRACT_URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"urls": [url], "extract_depth": "basic"},
                timeout=self._timeout,
            )
        except RateLimitExceeded as error:
            raise LinkError(str(error)) from error
        except httpx.HTTPError as error:
            logger.warning("Tavily extract failed: %r", error)
            raise LinkError("Couldn't reach the service that reads links.") from error
        if response.status_code != 200:
            reason = tavily_failure(response.status_code)
            raise LinkError(f"Couldn't read that link: {reason}.")
        try:
            body = _ExtractResponse.model_validate_json(response.content)
        except ValidationError as error:
            raise LinkError("Got an unexpected answer reading that link.") from error
        for result in body.results:
            if result.raw_content:
                return result.raw_content
        for failure in body.failed_results:
            logger.info("Tavily couldn't read %s: %s", failure.url, failure.error)
        raise LinkError("Couldn't read that page. Is the link right?")
