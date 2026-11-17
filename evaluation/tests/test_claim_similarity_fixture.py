"""The app's copy of the claim matching must agree with the report's.

`test/features/fact_check/domain/claim_similarity_test.dart` reads the same file.
"""

import json
from pathlib import Path

import pytest
import scoring

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "claim_similarity.json").read_text("utf-8")
)


def test_the_thresholds_match_the_fixture():
    assert FIXTURE["autoMatch"] == scoring.AUTO_MATCH
    assert FIXTURE["clearMargin"] == scoring.CLEAR_MARGIN


@pytest.mark.parametrize("pair", FIXTURE["pairs"], ids=lambda pair: pair["a"][:30])
def test_similarity_matches_the_fixture(pair):
    assert scoring.similarity(pair["a"], pair["b"]) == pytest.approx(pair["similarity"])
