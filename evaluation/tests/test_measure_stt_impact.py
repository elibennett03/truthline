from ground_truth import GroundTruthDataset
from measure_stt_impact import ClaimChange, compare_claims, impact, render_report
from run_results import ConversationResult, RawClaim, RunStatus
from truthline_backend.pipeline.models import Verdict


def dataset() -> GroundTruthDataset:
    return GroundTruthDataset.model_validate(
        {
            "title": "T",
            "description": "D",
            "origin": "chatbot",
            "segments": ["Mars has two moons.", "Sydney is the capital of Australia."],
            "expectedClaims": [
                {
                    "id": "c1",
                    "text": "Mars has two moons.",
                    "verdict": "true",
                    "evidence": "E",
                    "sourceUrl": "https://example.com",
                    "segments": [0],
                },
                {
                    "id": "c2",
                    "text": "Sydney is the capital of Australia.",
                    "verdict": "false",
                    "evidence": "E",
                    "sourceUrl": "https://example.com",
                    "segments": [1],
                },
            ],
        }
    )


def result(*claims: tuple[str, Verdict]) -> ConversationResult:
    return ConversationResult(
        dataset="chat",
        segments_hash="x",
        status=RunStatus.COMPLETE,
        claims=[
            RawClaim(id=text, segment_id="s", text=text, verdict=verdict)
            for text, verdict in claims
        ],
    )


def change(
    first: str = "true",
    second: str = "true",
    expected: str = "true",
    misheard: int = 0,
) -> ClaimChange:
    return ClaimChange(
        dataset="chat",
        expected_id="c",
        text="T",
        expected=expected,
        first_found=bool(first),
        first_verdict=first,
        second_found=bool(second),
        second_verdict=second,
        misheard_words=misheard,
    )


def test_compare_traces_misheard_words_to_each_planted_claim() -> None:
    text = result(
        ("Mars has two moons.", Verdict.TRUE),
        ("Sydney is the capital of Australia.", Verdict.FALSE),
    )
    audio = result(
        ("Mars has two moons.", Verdict.TRUE),
        ("Sydney is the capital of Austria.", Verdict.TRUE),
    )

    first, second = compare_claims(
        "chat",
        dataset(),
        text,
        audio,
        {},
        heard=["Mars has 2 moons.", "Sydney is the capital of Austria."],
    )

    assert first.misheard_words == 0
    assert first.first_right and first.second_right
    assert second.misheard_words == 1
    assert second.first_right and not second.second_right
    assert second.verdict_changed


def test_impact_hand_worked() -> None:
    changes = [
        change(),  # Right in both.
        change(second="false"),  # Verdict changed, right to wrong.
        change(second=""),  # Lost, right to wrong.
        change(first="", second="true"),  # Gained, wrong to right.
        change(first="false", second="true"),  # Changed, wrong to right.
    ]

    value = impact(changes)

    assert value.claims == 5
    assert value.lost == 1
    assert value.gained == 1
    assert value.both_found == 3
    assert value.verdict_changed == 2
    assert (value.right_to_wrong.count, value.right_to_wrong.total) == (2, 3)
    assert value.wrong_to_right == 2


def report(noise=None, condition="tts", pending=0) -> str:
    return render_report(
        condition,
        (5, 100),
        (2, 50),
        [change(misheard=1), change()],
        noise,
        {"text": (1, 0), "audio": (3, pending)},
        2,
    )


def test_report_shows_the_noise_floor_next_to_the_effect() -> None:
    text = report(noise=[change()])

    assert "5.0%" in text
    assert "**Noise floor:**" in text
    assert "Own words misheard" in text
    assert "No repeat text run" not in text


def test_report_warns_without_a_noise_floor() -> None:
    assert "**No repeat text run was given,**" in report()


def test_report_labels_synthetic_audio() -> None:
    assert "synthetic" in report(condition="tts_noisy")
    assert "synthetic" not in report(condition="recorded")


def test_report_is_provisional_while_claims_wait_for_a_person() -> None:
    assert "**Provisional.** 4" in report(pending=4)
