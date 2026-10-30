"""Fact-check a text conversation with the backend pipeline, skipping speech-to-text.

Each segment of a dataset is fed to the pipeline as if it had just been
transcribed, `--delay` seconds apart, and the claims, verdicts and per-stage
timings are printed as they arrive. The claims found are then matched to the
dataset's expected claims by text similarity (so check the matches by eye)
for a rough precision, recall and verdict accuracy. A smoke test, not the
full evaluation.

Calls the real Groq and Tavily APIs, so it needs GROQ_API_KEY and
TAVILY_API_KEY in backend/.env.

    uv run --project backend python evaluation/scripts/check_transcript.py \\
        evaluation/datasets/travel_chat.json
"""

import argparse
import asyncio
import difflib
import json
import logging
import re
import statistics
import uuid
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

from truthline_backend.pipeline.factory import create_pipeline
from truthline_backend.pipeline.models import (
    ClaimDetectedMessage,
    ClaimVerifiedMessage,
    ErrorMessage,
    StageTimings,
    TranscriptSegment,
    TranscriptSegmentMessage,
)

logger = logging.getLogger("check_transcript")

# Claims at least this similar (0 to 1, after ignoring case and punctuation)
# count as the same claim.
MATCH_THRESHOLD = 0.6

# Roughly how fast people talk, to give segments plausible times.
WORDS_PER_SECOND = 2.5


async def segments(
    texts: Sequence[str], delay: float
) -> AsyncIterator[TranscriptSegment]:
    """The texts as transcript segments, `delay` seconds apart, like live speech."""
    for index, text in enumerate(texts):
        if index:
            await asyncio.sleep(delay)
        now = datetime.now(UTC)
        spoken = timedelta(seconds=len(text.split()) / WORDS_PER_SECOND)
        yield TranscriptSegment(
            id=str(uuid.uuid4()), text=text, start_time=now - spoken, end_time=now
        )


def similarity(a: str, b: str) -> float:
    def normalise(text: str) -> str:
        return " ".join(re.sub(r"[^\w\s]", " ", text.casefold()).split())

    return difflib.SequenceMatcher(None, normalise(a), normalise(b)).ratio()


def match_claims(
    expected: Sequence[str], found: Sequence[str]
) -> dict[int, tuple[int, float]]:
    """Pair each expected claim with at most one found claim, most similar first.

    Returns {expected index: (found index, similarity)}.
    """
    pairs = sorted(
        (
            (similarity(e, f), i, j)
            for i, e in enumerate(expected)
            for j, f in enumerate(found)
        ),
        reverse=True,
    )
    matches: dict[int, tuple[int, float]] = {}
    used: set[int] = set()
    for score, i, j in pairs:
        if score < MATCH_THRESHOLD:
            break
        if i not in matches and j not in used:
            matches[i] = (j, score)
            used.add(j)
    return matches


def describe_timings(timings: StageTimings) -> str:
    return (
        f"{timings.total_ms / 1000:.1f} s: detect {timings.detection_ms / 1000:.1f}, "
        f"search {timings.retrieval_ms / 1000:.1f}, "
        f"verify {timings.verification_ms / 1000:.1f}"
    )


def site(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")


def report(
    expected: Sequence[dict],
    claims: dict[str, str],
    verdicts: dict[str, ClaimVerifiedMessage],
) -> None:
    found_ids = list(claims)
    found = [claims[id] for id in found_ids]
    matches = match_claims([e["text"] for e in expected], found)

    logger.info("\nExpected claims:")
    correct = 0
    for i, claim in enumerate(expected):
        if i not in matches:
            logger.info("  MISSED  [%s] %s", claim["verdict"], claim["text"])
            continue
        j, score = matches[i]
        message = verdicts.get(found_ids[j])
        got = message.result.verdict if message else "no verdict"
        correct += got == claim["verdict"]
        mark = "ok     " if got == claim["verdict"] else "WRONG  "
        logger.info(
            "  %s expected %s, got %s: %s", mark, claim["verdict"], got, claim["text"]
        )
        logger.info("          found as (similarity %.2f): %s", score, found[j])
    matched = {j for j, _ in matches.values()}
    for j, text in enumerate(found):
        if j not in matched:
            logger.info("  EXTRA   %s", text)

    logger.info("\nSummary:")
    logger.info(
        "  Detection: %d of %d expected claims found (recall %.0f%%), "
        "%d of %d claims found were expected (precision %.0f%%)",
        len(matches),
        len(expected),
        100 * len(matches) / len(expected),
        len(matches),
        len(found),
        100 * len(matches) / len(found) if found else 0,
    )
    if matches:
        logger.info(
            "  Verdicts: %d of %d matched claims right (%.0f%%)",
            correct,
            len(matches),
            100 * correct / len(matches),
        )
    timings = [message.timings for message in verdicts.values()]
    if timings:
        logger.info(
            "  Latency, segment to verdict: median %.1f s, max %.1f s "
            "(mean detect %.1f s, search %.1f s, verify %.1f s)",
            statistics.median(t.total_ms for t in timings) / 1000,
            max(t.total_ms for t in timings) / 1000,
            statistics.mean(t.detection_ms for t in timings) / 1000,
            statistics.mean(t.retrieval_ms for t in timings) / 1000,
            statistics.mean(t.verification_ms for t in timings) / 1000,
        )


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dataset", type=Path, help="a dataset .json file")
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="seconds between segments (default 1)",
    )
    parser.add_argument(
        "--verbose", action="store_true", help="also show the pipeline's own logs"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logger.setLevel(logging.INFO)
    if args.verbose:
        logging.getLogger("truthline_backend").setLevel(logging.INFO)

    dataset = json.loads(args.dataset.read_text())
    try:
        pipeline = create_pipeline()
    except RuntimeError as error:
        raise SystemExit(f"Can't start the pipeline: {error}") from None

    logger.info("%s\n", dataset["title"])
    claims: dict[str, str] = {}
    verdicts: dict[str, ClaimVerifiedMessage] = {}
    async for message in pipeline.run(segments(dataset["segments"], args.delay)):
        match message:
            case TranscriptSegmentMessage(segment=segment):
                logger.info("> %s", segment.text)
            case ClaimDetectedMessage(claim=claim):
                claims[claim.id] = claim.text
                logger.info("    claim:        %s", claim.text)
            case ClaimVerifiedMessage(result=result, timings=timings):
                verdicts[result.claim_id] = message
                logger.info(
                    "    %-13s %s (%s)",
                    result.verdict.upper() + ":",
                    claims[result.claim_id],
                    describe_timings(timings),
                )
                sources = ", ".join(site(s.url) for s in result.sources) or "none"
                logger.info("                  %s [%s]", result.explanation, sources)
            case ErrorMessage(message=text, fatal=fatal):
                logger.info("    %s %s", "FATAL ERROR:" if fatal else "error:", text)
    report(dataset["expectedClaims"], claims, verdicts)


if __name__ == "__main__":
    asyncio.run(main())
