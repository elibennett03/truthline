"""Turns an LLM's confidence and the quality of its sources into one number.

The source ratings are in `data/domain_quality.csv` (see the README beside it).
The factors are a judgement call, not a measured result. `score_run.py` reports
how often verdicts are right at each confidence, which is how to test them.
"""

import csv
from collections.abc import Sequence
from functools import cache
from importlib import resources
from urllib.parse import urlsplit

from truthline_backend.pipeline.models import Source, Verdict

# The LLM's number is multiplied by between this (no real evidence) and 1, so
# good sources leave it alone and only weak ones lower it.
WEAKEST_EVIDENCE_FACTOR = 0.7

# A site rated this high counts as fully trustworthy. Scores above it don't say
# much: an encyclopedia shouldn't count for less than a newswire.
TRUSTED_QUALITY = 0.8

# Relying on one source is less sure than on two that agree, but not by much.
SINGLE_SOURCE_FACTOR = 0.9

# The ratings are of news sites, and although big sites of other kinds are in
# them, many aren't. Being missing says nothing either way about a site's quality.
UNRATED_QUALITY = 0.5


@cache
def _ratings() -> dict[str, float]:
    data = resources.files(__package__) / "data" / "domain_quality.csv"
    with data.open(encoding="utf-8", newline="") as file:
        return {row["domain"]: float(row["pc1"]) for row in csv.DictReader(file)}


def domain_quality(url: str) -> float:
    """The quality of the site at `url`, from 0 to 1.

    A subdomain gets its parent's rating, so news.bbc.co.uk counts as bbc.co.uk.
    """
    try:
        host = urlsplit(url).hostname
    except ValueError:
        return UNRATED_QUALITY
    if not host:
        return UNRATED_QUALITY
    labels = host.lower().rstrip(".").split(".")
    ratings = _ratings()
    # Stops at two labels, so a bare "uk" is never looked up.
    for start in range(len(labels) - 1):
        if (rating := ratings.get(".".join(labels[start:]))) is not None:
            return rating
    return UNRATED_QUALITY


def evidence_strength(sources: Sequence[Source]) -> float:
    """How strong the cited sources are, from 0 to 1.

    Goes by the best one, so also citing a lesser site never counts against a
    verdict that a good one supports.
    """
    if not sources:
        return 0.0
    best = max(domain_quality(source.url) for source in sources)
    strength = min(best / TRUSTED_QUALITY, 1.0)
    return strength * SINGLE_SOURCE_FACTOR if len(sources) == 1 else strength


def blend_confidence(
    llm_confidence: int, verdict: Verdict, sources: Sequence[Source]
) -> int:
    """The confidence to show, from 0 to 100.

    An unverifiable verdict keeps the LLM's number, because weak sources are
    a reason for that verdict and shouldn't lower confidence in it.
    """
    llm = max(0, min(100, llm_confidence))
    if verdict is Verdict.UNVERIFIABLE:
        return llm
    span = 1 - WEAKEST_EVIDENCE_FACTOR
    factor = WEAKEST_EVIDENCE_FACTOR + span * evidence_strength(sources)
    return round(llm * factor)
