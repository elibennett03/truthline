import pytest

from truthline_backend.pipeline.models import Source, Verdict
from truthline_backend.pipeline.source_quality import (
    UNRATED_QUALITY,
    blend_confidence,
    domain_quality,
    evidence_score,
)


def source(url: str) -> Source:
    return Source(url=url, title="T", snippet="S")


REUTERS = source("https://www.reuters.com/world/story")
AP = source("https://apnews.com/article/1")
UNRATED = source("https://unrated.example/page")


def test_a_rated_site_gets_its_rating():
    assert domain_quality("https://reuters.com/a") == 1


def test_www_and_other_subdomains_get_the_parent_rating():
    assert domain_quality("https://www.reuters.com/a") == 1
    assert domain_quality("https://uk.news.reuters.com/a") == 1


@pytest.mark.parametrize(
    "url",
    ["https://unrated.example/", "https://example.co.uk", "not a url", "http://[bad"],
)
def test_an_unrated_or_unreadable_url_is_neutral(url: str):
    assert domain_quality(url) == UNRATED_QUALITY


def test_no_sources_is_no_evidence():
    assert evidence_score([]) == 0


@pytest.mark.parametrize(
    ("count", "expected"), [(1, 100 / 3), (2, 200 / 3), (3, 100), (5, 100)]
)
def test_evidence_grows_with_sources_up_to_three(count: int, expected: float):
    assert evidence_score([REUTERS] * count) == pytest.approx(expected)


def test_evidence_averages_the_quality_of_the_sources():
    assert evidence_score([REUTERS, UNRATED, UNRATED]) == pytest.approx(200 / 3)


@pytest.mark.parametrize("verdict", [Verdict.TRUE, Verdict.FALSE, Verdict.MISLEADING])
def test_a_definite_verdict_blends_the_llm_and_the_evidence(verdict: Verdict):
    assert blend_confidence(90, verdict, [REUTERS, AP, UNRATED]) == 88


def test_a_definite_verdict_citing_nothing_only_gets_the_llm_share():
    assert blend_confidence(90, Verdict.TRUE, []) == 63


def test_better_sources_mean_higher_confidence():
    good = blend_confidence(80, Verdict.TRUE, [REUTERS, AP, REUTERS])
    unknown = blend_confidence(80, Verdict.TRUE, [UNRATED, UNRATED, UNRATED])

    assert good > unknown


def test_an_unverifiable_verdict_keeps_the_llm_number():
    assert blend_confidence(65, Verdict.UNVERIFIABLE, []) == 65
    assert blend_confidence(65, Verdict.UNVERIFIABLE, [UNRATED]) == 65


@pytest.mark.parametrize(("given", "limited"), [(-5, 0), (250, 100)])
def test_the_llm_number_is_limited_to_0_to_100(given: int, limited: int):
    assert blend_confidence(given, Verdict.UNVERIFIABLE, []) == limited
    assert 0 <= blend_confidence(given, Verdict.TRUE, [REUTERS] * 3) <= 100
