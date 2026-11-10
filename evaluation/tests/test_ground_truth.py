import copy
from collections import Counter
from pathlib import Path

import pytest
from ground_truth import (
    GROUND_TRUTH_DIR,
    GroundTruthDataset,
    load_dataset,
    load_split,
)
from pydantic import ValidationError
from truthline_backend.pipeline.models import Verdict

VALID = {
    "title": "A chat",
    "description": "For tests.",
    "origin": "chatbot",
    "segments": ["Hello there.", "The tower is tall, and I love it."],
    "expectedClaims": [
        {
            "id": "c1",
            "text": "The tower is tall.",
            "verdict": "true",
            "evidence": "It is tall.",
            "sourceUrl": "https://example.com/tower",
            "segments": [1],
        }
    ],
    "nonClaims": [
        {"text": "Hello there", "segments": [0], "kind": "smallTalk"},
        {"text": "I love it", "segments": [1], "kind": "opinion"},
    ],
    "reviewedBy": [],
    "disputes": [],
}


def changed(**fields: object) -> dict:
    return copy.deepcopy(VALID) | fields


def test_valid_dataset_loads() -> None:
    dataset = GroundTruthDataset.model_validate(VALID)

    assert dataset.expected_claims[0].id == "c1"
    assert not dataset.is_reviewed


def test_two_different_reviewers_count_as_reviewed() -> None:
    dataset = GroundTruthDataset.model_validate(
        changed(
            reviewedBy=[
                {"name": "A Person", "date": "2026-11-05"},
                {"name": "B Person", "date": "2026-11-05"},
            ]
        )
    )

    assert dataset.is_reviewed


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param(
            {"expectedClaims": [VALID["expectedClaims"][0] | {"verdict": "maybe"}]},
            id="unknown verdict",
        ),
        pytest.param(
            {"expectedClaims": [VALID["expectedClaims"][0] | {"segments": [2]}]},
            id="segment out of range",
        ),
        pytest.param(
            {"expectedClaims": [VALID["expectedClaims"][0] | {"sourceUrl": "nope"}]},
            id="bad source URL",
        ),
        pytest.param(
            {"expectedClaims": [VALID["expectedClaims"][0]] * 2},
            id="repeated claim id",
        ),
        pytest.param(
            {"nonClaims": [VALID["nonClaims"][1]]},
            id="segment with no label",
        ),
        pytest.param(
            {"nonClaims": [VALID["nonClaims"][0] | {"text": "Goodbye"}]},
            id="non-claim not in its segment",
        ),
        pytest.param(
            {
                "reviewedBy": [
                    {"name": "A Person", "date": "2026-11-05"},
                    {"name": "a person", "date": "2026-11-06"},
                ]
            },
            id="same reviewer twice",
        ),
        pytest.param(
            {"disputes": [{"item": "c9", "note": "Why?", "outcome": "Kept."}]},
            id="dispute about an unknown claim",
        ),
        pytest.param({"surprise": True}, id="unknown field"),
    ],
)
def test_invalid_datasets_are_rejected(fields: dict) -> None:
    with pytest.raises(ValidationError):
        GroundTruthDataset.model_validate(changed(**fields))


def committed_datasets() -> list[Path]:
    return sorted(GROUND_TRUTH_DIR.glob("*.json"))


def test_there_are_committed_datasets() -> None:
    assert committed_datasets()


@pytest.mark.parametrize("path", committed_datasets(), ids=lambda path: path.stem)
def test_committed_dataset_is_valid(path: Path) -> None:
    load_dataset(path)


def test_split_puts_every_conversation_in_exactly_one_half() -> None:
    tune, held_out = load_split("tune"), load_split("held-out")

    assert not set(tune) & set(held_out)
    assert sorted(tune + held_out) == sorted(
        path.stem for path in GROUND_TRUTH_DIR.glob("*.json")
    )


def test_split_halves_have_about_the_same_claims_of_each_verdict() -> None:
    def counts(half: str) -> Counter:
        return Counter(
            claim.verdict
            for name in load_split(half)
            for claim in load_dataset(GROUND_TRUTH_DIR / f"{name}.json").expected_claims
        )

    tune, held_out = counts("tune"), counts("held-out")

    assert all(abs(tune[verdict] - held_out[verdict]) <= 1 for verdict in Verdict)
