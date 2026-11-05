"""Turns an LLM's confidence and the quality of its sources into one number.

The source ratings are in `data/domain_quality.csv` (see the README beside it).
The weights are a judgement call, not a measured result. `score_run.py` reports
how often verdicts are right at each confidence, which is how to test them.
"""

import csv
from collections.abc import Sequence
from functools import cache
from importlib import resources
from urllib.parse import urlsplit

from truthline_backend.pipeline.models import Source, Verdict

LLM_WEIGHT = 0.7
EVIDENCE_WEIGHT = 0.3

# Evidence counts in full from this many cited sources.
FULL_EVIDENCE_SOURCES = 3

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


def evidence_score(sources: Sequence[Source]) -> float:
    """How strong the cited sources are, from 0 to 100, by quality and number."""
    if not sources:
        return 0.0
    quality = sum(domain_quality(source.url) for source in sources) / len(sources)
    coverage = min(len(sources), FULL_EVIDENCE_SOURCES) / FULL_EVIDENCE_SOURCES
    return 100 * quality * coverage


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
    return round(LLM_WEIGHT * llm + EVIDENCE_WEIGHT * evidence_score(sources))
