import pytest

from truthline_backend.pipeline.models import Source, Verdict
from truthline_backend.pipeline.source_quality import (
    SINGLE_SOURCE_FACTOR,
    UNRATED_QUALITY,
    blend_confidence,
    domain_quality,
    evidence_strength,
)


def source(url: str) -> Source:
    return Source(url=url, title="T", snippet="S")


REUTERS = source("https://www.reuters.com/world/story")
AP = source("https://apnews.com/article/1")
WIKIPEDIA = source("https://en.wikipedia.org/wiki/Moon")
UNRATED = source("https://unrated.example/page")
LOW_RATED = source("https://naturalnews.com/page")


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
    assert evidence_strength([]) == 0


def test_a_trusted_site_is_full_strength_from_two_sources():
    assert evidence_strength([REUTERS, AP]) == 1
    assert evidence_strength([WIKIPEDIA, UNRATED]) == 1


def test_one_source_is_a_little_weaker_than_two():
    assert evidence_strength([REUTERS]) == pytest.approx(SINGLE_SOURCE_FACTOR)


def test_strength_goes_by_the_best_source():
    assert evidence_strength([UNRATED, REUTERS]) == evidence_strength([REUTERS, AP])


def test_a_site_rated_above_trusted_counts_no_more_than_one_at_it():
    assert evidence_strength([REUTERS, AP]) == evidence_strength([WIKIPEDIA, AP])


@pytest.mark.parametrize("verdict", [Verdict.TRUE, Verdict.FALSE, Verdict.MISLEADING])
def test_good_sources_leave_a_definite_verdict_at_the_llm_number(verdict: Verdict):
    assert blend_confidence(99, verdict, [WIKIPEDIA, UNRATED]) == 99
    assert blend_confidence(100, verdict, [REUTERS, AP, REUTERS]) == 100


def test_one_good_source_lowers_it_only_slightly():
    assert blend_confidence(100, Verdict.FALSE, [WIKIPEDIA]) == 97


def test_only_unrated_sources_lower_it_more():
    assert blend_confidence(100, Verdict.TRUE, [UNRATED, UNRATED]) == 89


def test_a_definite_verdict_citing_nothing_is_lowered_most():
    assert blend_confidence(90, Verdict.TRUE, []) == 63


def test_a_low_rated_source_lowers_it_more_than_an_unrated_one():
    low = blend_confidence(90, Verdict.TRUE, [LOW_RATED, LOW_RATED])
    unrated = blend_confidence(90, Verdict.TRUE, [UNRATED, UNRATED])

    assert low < unrated


def test_an_unverifiable_verdict_keeps_the_llm_number():
    assert blend_confidence(65, Verdict.UNVERIFIABLE, []) == 65
    assert blend_confidence(65, Verdict.UNVERIFIABLE, [UNRATED]) == 65


@pytest.mark.parametrize(("given", "limited"), [(-5, 0), (250, 100)])
def test_the_llm_number_is_limited_to_0_to_100(given: int, limited: int):
    assert blend_confidence(given, Verdict.UNVERIFIABLE, []) == limited
    assert 0 <= blend_confidence(given, Verdict.TRUE, [REUTERS] * 3) <= 100
