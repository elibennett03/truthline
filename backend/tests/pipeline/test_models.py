from datetime import UTC, datetime

from truthline_backend.pipeline.models import (
    Source,
    TranscriptSegment,
    Verdict,
    VerificationResult,
)


def test_verdicts_are_exactly_the_four_decided_ones():
    assert {v.value for v in Verdict} == {"true", "false", "misleading", "unverifiable"}


def test_verification_result_serializes_with_camel_case_keys():
    result = VerificationResult(
        claim_id="c1",
        verdict=Verdict.MISLEADING,
        explanation="Partly right.",
        sources=[Source(url="https://example.com", title="Example", snippet="...")],
    )

    data = result.model_dump(by_alias=True, mode="json")

    assert data == {
        "claimId": "c1",
        "verdict": "misleading",
        "explanation": "Partly right.",
        "sources": [
            {"url": "https://example.com", "title": "Example", "snippet": "..."}
        ],
    }


def test_verification_result_parses_from_camel_case_json():
    result = VerificationResult.model_validate_json(
        '{"claimId": "c1", "verdict": "false", "explanation": "No."}'
    )

    assert result.claim_id == "c1"
    assert result.verdict is Verdict.FALSE
    assert result.sources == []


def test_segment_timestamps_serialize_as_utc_iso_8601():
    segment = TranscriptSegment(
        id="s1",
        text="The Eiffel Tower is in Berlin.",
        start_time=datetime(2026, 10, 1, 12, 0, tzinfo=UTC),
        end_time=datetime(2026, 10, 1, 12, 0, 3, tzinfo=UTC),
    )

    data = segment.model_dump(by_alias=True, mode="json")

    assert data["startTime"] == "2026-10-01T12:00:00Z"
    assert data["endTime"] == "2026-10-01T12:00:03Z"
