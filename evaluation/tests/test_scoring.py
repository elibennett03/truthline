import math
from collections.abc import Sequence

import pytest
from ground_truth import GroundTruthDataset
from run_results import ConversationResult, RawClaim, RunStatus
from scoring import (
    Category,
    Decision,
    Rate,
    classify,
    confidence_band,
    load_decisions,
    match_claims,
    normalise,
    percentile,
    save_decisions,
    score,
)
from truthline_backend.pipeline.models import StageTimings, Verdict

CLAIMS = {
    "c1": ("The Eiffel Tower is in Paris.", "true"),
    "c2": ("Sydney is the capital of Australia.", "false"),
    "c3": ("Olympic gold medals are basically solid gold.", "misleading"),
    "c4": ("Jack the Ripper was Aaron Kosminski.", "unverifiable"),
}


def dataset() -> GroundTruthDataset:
    return GroundTruthDataset.model_validate(
        {
            "title": "T",
            "description": "D",
            "origin": "chatbot",
            "segments": ["One.", "I love this city so much."],
            "expectedClaims": [
                {
                    "id": id,
                    "text": text,
                    "verdict": verdict,
                    "evidence": "E",
                    "sourceUrl": "https://example.com",
                    "segments": [0],
                }
                for id, (text, verdict) in CLAIMS.items()
            ],
            "nonClaims": [
                {
                    "text": "I love this city so much",
                    "segments": [1],
                    "kind": "opinion",
                }
            ],
        }
    )


def found(text: str, verdict: Verdict = Verdict.TRUE, total: float = 1000) -> RawClaim:
    return RawClaim(
        id=text,
        segment_id="s",
        text=text,
        verdict=verdict,
        timings=StageTimings(
            detection_ms=100, retrieval_ms=200, verification_ms=300, total_ms=total
        ),
    )


def categories(claims: Sequence[RawClaim], decisions=None) -> list[Category]:
    return [o.category for o in classify(dataset(), claims, decisions)]


def conversation(claims: list[RawClaim]) -> dict:
    return {
        "chat": (
            dataset(),
            ConversationResult(
                dataset="chat",
                segments_hash=dataset().segments_hash,
                status=RunStatus.COMPLETE,
                claims=claims,
            ),
        )
    }


def test_close_wording_matches_automatically() -> None:
    [outcome] = classify(dataset(), [found("The Eiffel Tower is in Paris")])

    assert outcome.category is Category.MATCHED
    assert outcome.expected_id == "c1"
    assert outcome.decided_by == "auto"


def test_second_mention_of_a_claim_is_a_duplicate() -> None:
    assert categories(
        [found("The Eiffel Tower is in Paris."), found("Eiffel Tower is in Paris.")]
    ) == [Category.MATCHED, Category.DUPLICATE]


def test_the_closest_wording_gets_the_match_whatever_the_order() -> None:
    claims = [
        found("Eiffel Tower is in Paris."),
        found("The Eiffel Tower is in Paris."),
    ]

    assert categories(claims) == [Category.DUPLICATE, Category.MATCHED]


def test_labelled_non_claim_is_recognised() -> None:
    [outcome] = classify(dataset(), [found("I love this city so much.")])

    assert outcome.category is Category.NON_CLAIM
    assert outcome.non_claim_kind == "opinion"


def test_unclear_wording_waits_for_a_person_with_suggestions() -> None:
    [outcome] = classify(dataset(), [found("Canberra isn't the Australian capital.")])

    assert outcome.category is Category.PENDING
    assert outcome.candidates


def test_near_tie_between_planted_claims_waits_for_a_person() -> None:
    twins = dataset().model_copy(deep=True)
    twins.expected_claims[1].text = "The Eiffel Tower is in Paris!!"
    twins.expected_claims[2].text = "The Eiffel Tower is in Paris, France."

    [outcome] = classify(twins, [found("The Eiffel Tower is in Paris.")])

    assert outcome.category is Category.PENDING


def test_a_persons_decision_wins() -> None:
    text = "Canberra isn't the Australian capital."
    decisions = {normalise(text): Decision(Category.MATCHED, expected_id="c2")}

    [outcome] = classify(dataset(), [found(text)], decisions)

    assert outcome.category is Category.MATCHED
    assert outcome.expected_id == "c2"
    assert outcome.decided_by == "person"


def test_person_matching_two_found_claims_to_one_planted_claim() -> None:
    decisions = {
        normalise("Claim A"): Decision(Category.MATCHED, expected_id="c2"),
        normalise("Claim B"): Decision(Category.MATCHED, expected_id="c2"),
    }

    assert categories([found("Claim A"), found("Claim B")], decisions) == [
        Category.MATCHED,
        Category.DUPLICATE,
    ]


def test_score_hand_worked_example() -> None:
    # c1 right, c2 wrong (called misleading), c3 right, c4 missed.
    # Plus: one duplicate, one non-claim, one false detection and one unlabelled.
    text = "Mars has two moons."
    claims = [
        found(CLAIMS["c1"][0], Verdict.TRUE),
        found(CLAIMS["c2"][0], Verdict.MISLEADING),
        found(CLAIMS["c3"][0], Verdict.MISLEADING),
        found("The Eiffel Tower is in Paris"),
        found("I love this city so much"),
        found("My cat is called Bob."),
        found(text),
    ]
    decisions = {
        "chat": {
            normalise("My cat is called Bob."): Decision(Category.FALSE_DETECTION),
            normalise(text): Decision(Category.UNLABELLED),
        }
    }

    result = score(conversation(claims), decisions)

    assert (result.correct_overall.count, result.correct_overall.total) == (2, 4)
    assert (result.verdict_accuracy.count, result.verdict_accuracy.total) == (2, 3)
    assert (result.recall.count, result.recall.total) == (3, 4)
    # Seven found, minus the unlabelled one that isn't counted.
    assert (result.precision.count, result.precision.total) == (3, 6)
    assert result.confusion["false"]["misleading"] == 1
    assert result.confusion["true"]["true"] == 1
    assert result.confusion["misleading"]["misleading"] == 1
    assert sum(sum(row.values()) for row in result.confusion.values()) == 3
    assert result.per_verdict["unverifiable"]["recall"].count == 0
    assert result.per_verdict["false"]["verdictAccuracy"].percent == 0
    assert result.categories["duplicate"] == 1
    assert result.non_claim_kinds == {"opinion": 1}
    assert result.unlabelled == [("chat", text)]
    assert not result.pending
    missed = [row for row in result.rows if row["category"] == "missed"]
    assert [row["expectedId"] for row in missed] == ["c4"]


def test_pending_claims_count_against_precision() -> None:
    result = score(
        conversation(
            [found(CLAIMS["c1"][0]), found("Canberra isn't the Australian capital.")]
        )
    )

    assert (result.precision.count, result.precision.total) == (1, 2)
    assert len(result.pending) == 1


def test_latency_percentiles_over_found_claims() -> None:
    claims = [
        found(CLAIMS["c1"][0], total=1000),
        found(CLAIMS["c2"][0], total=2000),
        found(CLAIMS["c3"][0], total=3000),
    ]

    latency = score(conversation(claims)).latency_ms

    assert latency["total"]["median"] == 2000
    assert latency["total"]["p90"] == pytest.approx(2800)
    assert latency["detection"]["median"] == 100


def test_wrong_claims_count_as_flagged_whatever_the_exact_label() -> None:
    # The false claim is called misleading and the misleading one false: both
    # labels are wrong, but both claims were flagged.
    claims = [
        found(CLAIMS["c1"][0], Verdict.TRUE),
        found(CLAIMS["c2"][0], Verdict.MISLEADING),
        found(CLAIMS["c3"][0], Verdict.FALSE),
    ]

    result = score(conversation(claims))

    assert (result.correct_overall.count, result.correct_overall.total) == (1, 4)
    flagged = result.wrong_claims_flagged
    assert (flagged.count, flagged.total) == (2, 2)
    assert (result.false_called_true.count, result.false_called_true.total) == (0, 1)
    assert result.true_claims_flagged.count == 0


def test_a_wrong_claim_called_true_or_missed_is_not_flagged() -> None:
    claims = [
        found(CLAIMS["c1"][0], Verdict.FALSE),
        found(CLAIMS["c2"][0], Verdict.TRUE),
    ]

    result = score(conversation(claims))

    # c2 was called true and c3 was never found.
    flagged = result.wrong_claims_flagged
    assert (flagged.count, flagged.total) == (0, 2)
    assert (result.false_called_true.count, result.false_called_true.total) == (1, 1)
    assert (result.true_claims_flagged.count, result.true_claims_flagged.total) == (
        1,
        1,
    )


def test_verdict_accuracy_is_reported_by_confidence_band() -> None:
    def checked(text: str, verdict: Verdict, confidence: int | None) -> RawClaim:
        return found(text, verdict).model_copy(update={"confidence": confidence})

    claims = [
        checked("The Eiffel Tower is in Paris.", Verdict.TRUE, 95),
        checked("Sydney is the capital of Australia.", Verdict.TRUE, 90),
        checked("Olympic gold medals are basically solid gold.", Verdict.FALSE, 55),
        checked("Jack the Ripper was Aaron Kosminski.", Verdict.UNVERIFIABLE, None),
    ]

    bands = score(conversation(claims)).by_confidence

    assert (bands["90-100"].count, bands["90-100"].total) == (1, 2)
    assert (bands["50-69"].count, bands["50-69"].total) == (0, 1)
    assert (bands["70-89"].total, bands["0-49"].total) == (0, 0)


def test_runs_without_confidence_have_no_bands() -> None:
    claims = [found("The Eiffel Tower is in Paris.")]

    assert score(conversation(claims)).by_confidence == {}


@pytest.mark.parametrize(
    ("confidence", "band"),
    [(100, "90-100"), (90, "90-100"), (89, "70-89"), (50, "50-69"), (0, "0-49")],
)
def test_confidence_band_edges(confidence: int, band: str) -> None:
    assert confidence_band(confidence) == band


def test_percentile_handles_edges() -> None:
    assert percentile([], 0.5) is None
    assert percentile([5], 0.9) == 5
    assert percentile([1, 2, 3, 4, 5], 0.5) == 3


def test_wilson_interval_known_value() -> None:
    low, high = Rate(8, 10).interval

    # The standard published Wilson interval for 8 of 10.
    assert low == pytest.approx(49.0, abs=0.1)
    assert high == pytest.approx(94.3, abs=0.1)


def test_wilson_interval_stays_in_range_at_the_extremes() -> None:
    assert Rate(0, 5).interval[0] == 0
    assert math.isclose(Rate(5, 5).interval[1], 100)
    assert Rate(0, 0).percent is None
    assert str(Rate(0, 0)) == "n/a"


def test_decisions_survive_a_round_trip(tmp_path) -> None:
    path = tmp_path / "decisions.json"
    decisions = {
        "chat": {
            "a": Decision(Category.MATCHED, expected_id="c1"),
            "b": Decision(Category.NON_CLAIM, non_claim_kind="opinion"),
            "c": Decision(Category.FALSE_DETECTION),
            "d": Decision(Category.UNLABELLED, decided_by="claude"),
        }
    }

    save_decisions(decisions, path)

    assert load_decisions(path) == decisions
    assert load_decisions(tmp_path / "missing.json") == {}


def test_rough_matching_still_pairs_for_the_smoke_test() -> None:
    expected = ["The Eiffel Tower is in Paris.", "Sydney is the capital."]
    found_texts = ["Sydney is the capital", "Something else entirely."]

    assert list(match_claims(expected, found_texts)) == [1]
