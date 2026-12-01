import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from truthline_backend.pipeline.models import (
    Claim,
    ClaimDetectedMessage,
    ClaimVerifiedMessage,
    ErrorMessage,
    Fallacy,
    FallacyFlag,
    PoliticalBias,
    PoliticalLean,
    Source,
    StageTimings,
    StopMessage,
    StreamMessage,
    TextMessage,
    TranscriptSegment,
    TranscriptSegmentMessage,
    Verdict,
    VerificationResult,
)

# One message of each kind, plus a second verdict with the optional parts filled
# in. The app's tests parse the same file, so a change to these models that
# isn't mirrored in the Dart models fails a test.
STREAM_FIXTURE = Path(__file__).parents[1] / "fixtures" / "stream_messages.json"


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
            {
                "url": "https://example.com",
                "title": "Example",
                "snippet": "...",
                "quality": None,
            }
        ],
        "confidence": None,
        "politicalBias": None,
        "fallacy": None,
    }


def test_political_bias_serializes_with_camel_case_keys():
    result = VerificationResult(
        claim_id="c1",
        verdict=Verdict.TRUE,
        explanation="Yes.",
        political_bias=PoliticalBias(
            topic="taxes", lean=PoliticalLean.LEFT, reason="Says the rich."
        ),
    )

    data = result.model_dump(by_alias=True, mode="json")

    assert data["politicalBias"] == {
        "topic": "taxes",
        "lean": "left",
        "reason": "Says the rich.",
    }


def test_fallacies_serialize_as_camel_case_names():
    flag = FallacyFlag(kind=Fallacy.SLIPPERY_SLOPE, reason="Leaps ahead.")

    assert flag.model_dump(by_alias=True, mode="json") == {
        "kind": "slipperySlope",
        "reason": "Leaps ahead.",
    }


def test_verification_result_parses_from_camel_case_json():
    result = VerificationResult.model_validate_json(
        '{"claimId": "c1", "verdict": "false", "explanation": "No."}'
    )

    assert result.claim_id == "c1"
    assert result.verdict is Verdict.FALSE
    assert result.sources == []
    assert result.confidence is None
    assert result.political_bias is None
    assert result.fallacy is None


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


def fixture_messages() -> list:
    segment = TranscriptSegment(
        id="s1",
        text="And it's about 500 metres tall.",
        start_time=datetime(2026, 10, 21, 12, 0, 0, tzinfo=UTC),
        end_time=datetime(2026, 10, 21, 12, 0, 3, 500000, tzinfo=UTC),
    )
    claim = Claim(
        id="c1", segment_id="s1", text="The Eiffel Tower is about 500 metres tall."
    )
    result = VerificationResult(
        claim_id="c1",
        verdict=Verdict.FALSE,
        explanation="The Eiffel Tower is 330 m tall, not 500 m.",
        sources=[
            Source(
                url="https://en.wikipedia.org/wiki/Eiffel_Tower",
                title="Eiffel Tower - Wikipedia",
                snippet="The tower is 330 metres (1,083 ft) tall.",
                quality=0.55,
            )
        ],
        confidence=72,
    )
    timings = StageTimings(
        transcription_ms=410.0,
        detection_ms=612.5,
        retrieval_ms=1480.0,
        verification_ms=903.2,
        total_ms=3420.7,
    )
    # A second verdict, for a politically charged claim, so the optional parts
    # of a result are covered too.
    political_result = VerificationResult(
        claim_id="c2",
        verdict=Verdict.MISLEADING,
        explanation="Crime fell overall, though some cities saw rises.",
        sources=[
            Source(
                url="https://www.fbi.gov/crime-statistics",
                title="Crime statistics - FBI",
                snippet="Violent crime decreased nationally.",
            )
        ],
        confidence=64,
        political_bias=PoliticalBias(
            topic="crime",
            lean=PoliticalLean.RIGHT,
            reason="Calls it a crime wave across every city.",
        ),
        fallacy=FallacyFlag(
            kind=Fallacy.HASTY_GENERALIZATION,
            reason="Goes from a few cities to every city.",
        ),
    )
    political_timings = StageTimings(
        detection_ms=540.0,
        retrieval_ms=1210.0,
        verification_ms=1105.5,
        total_ms=2855.5,
    )
    return [
        TranscriptSegmentMessage(segment=segment),
        ClaimDetectedMessage(claim=claim),
        ClaimVerifiedMessage(result=result, timings=timings),
        ErrorMessage(message="Couldn't find claims in part of the conversation."),
        ClaimVerifiedMessage(result=political_result, timings=political_timings),
    ]


def test_stream_messages_serialize_like_the_shared_fixture():
    data = [m.model_dump(by_alias=True, mode="json") for m in fixture_messages()]

    assert data == json.loads(STREAM_FIXTURE.read_text())


def test_stream_messages_parse_into_the_right_kind_by_type():
    parsed = TypeAdapter(list[StreamMessage]).validate_json(STREAM_FIXTURE.read_text())

    assert parsed == fixture_messages()


def test_claim_messages_say_their_status():
    detected, verified = fixture_messages()[1:3]

    assert detected.model_dump(mode="json")["status"] == "checking"
    assert verified.model_dump(mode="json")["status"] == "verified"


def test_unknown_message_types_are_rejected():
    with pytest.raises(ValidationError):
        TypeAdapter(StreamMessage).validate_json('{"type": "claimRetracted"}')


def test_stop_message_parses_from_the_apps_json():
    assert StopMessage.model_validate_json('{"type": "stop"}') == StopMessage()


def test_text_message_parses_from_the_apps_json():
    message = TextMessage.model_validate_json('{"type": "text", "text": "Hi."}')
    assert message.text == "Hi."


def test_the_uncalibrated_confidence_is_not_sent_to_the_app():
    result = VerificationResult(
        claim_id="c1",
        verdict=Verdict.TRUE,
        explanation="Right.",
        confidence=80,
        uncalibrated_confidence=95,
    )

    data = result.model_dump(by_alias=True, mode="json")

    assert data["confidence"] == 80
    assert "uncalibratedConfidence" not in data
