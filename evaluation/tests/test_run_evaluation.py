import asyncio
from collections.abc import AsyncIterator

import pytest
from ground_truth import GroundTruthDataset
from run_evaluation import (
    FAILURE_EXPLANATIONS,
    RETRY_COOLDOWN_SECONDS,
    paced_segments,
    run_all,
    run_conversation,
    spoken_seconds,
)
from run_results import ConversationResult, RunStatus, raw_path, write_model
from truthline_backend.pipeline.models import (
    Claim,
    ClaimDetectedMessage,
    ClaimVerifiedMessage,
    ErrorMessage,
    StageTimings,
    StreamMessage,
    TranscriptSegment,
    TranscriptSegmentMessage,
    Verdict,
    VerificationResult,
)

TIMINGS = StageTimings(detection_ms=1, retrieval_ms=2, verification_ms=3, total_ms=6)


def dataset(*segments: str) -> GroundTruthDataset:
    return GroundTruthDataset.model_validate(
        {
            "title": "T",
            "description": "D",
            "origin": "chatbot",
            "segments": list(segments),
            "expectedClaims": [
                {
                    "id": "c1",
                    "text": "C",
                    "verdict": "true",
                    "evidence": "E",
                    "sourceUrl": "https://example.com",
                    "segments": list(range(len(segments))),
                }
            ],
        }
    )


class FakePipeline:
    """Finds one claim per segment, then sends the given verdict and messages."""

    def __init__(
        self,
        explanation: str = "Because.",
        verdict: Verdict = Verdict.TRUE,
        extra: tuple[StreamMessage, ...] = (),
        answer: bool = True,
        fail: Exception | None = None,
    ) -> None:
        self._explanation = explanation
        self._verdict = verdict
        self._extra = extra
        self._answer = answer
        self._fail = fail

    async def run(
        self, segments: AsyncIterator[TranscriptSegment]
    ) -> AsyncIterator[StreamMessage]:
        async for segment in segments:
            yield TranscriptSegmentMessage(segment=segment)
            claim = Claim(id=segment.id, segment_id=segment.id, text=segment.text)
            yield ClaimDetectedMessage(claim=claim)
            if self._answer:
                yield ClaimVerifiedMessage(
                    result=VerificationResult(
                        claim_id=claim.id,
                        verdict=self._verdict,
                        explanation=self._explanation,
                        confidence=77,
                        uncalibrated_confidence=90,
                    ),
                    timings=TIMINGS,
                )
        for message in self._extra:
            yield message
        if self._fail:
            raise self._fail


async def no_sleep(_: float) -> None:
    return None


def run(pipeline: FakePipeline, data: GroundTruthDataset) -> ConversationResult:
    return asyncio.run(run_conversation(pipeline, "chat", data, sleep=no_sleep))


def test_complete_conversation_records_everything() -> None:
    result = run(FakePipeline(), dataset("One two.", "Three."))

    assert result.status is RunStatus.COMPLETE
    assert [segment.text for segment in result.segments] == ["One two.", "Three."]
    assert [claim.verdict for claim in result.claims] == [Verdict.TRUE] * 2
    assert result.claims[0].timings == TIMINGS
    assert result.claims[0].confidence == 77
    assert result.claims[0].uncalibrated_confidence == 90
    assert result.segments_hash == dataset("One two.", "Three.").segments_hash


@pytest.mark.parametrize("explanation", sorted(FAILURE_EXPLANATIONS))
def test_failed_check_is_not_scored_as_a_real_unverifiable(explanation: str) -> None:
    result = run(
        FakePipeline(explanation=explanation, verdict=Verdict.UNVERIFIABLE),
        dataset("One."),
    )

    assert result.status is RunStatus.INCOMPLETE
    assert "Check failed" in result.problems[0]


def test_genuine_unverifiable_counts_as_complete() -> None:
    result = run(
        FakePipeline(
            explanation="The sources don't settle it.", verdict=Verdict.UNVERIFIABLE
        ),
        dataset("One."),
    )

    assert result.status is RunStatus.COMPLETE


def test_error_message_makes_it_incomplete() -> None:
    result = run(
        FakePipeline(extra=(ErrorMessage(message="Couldn't detect."),)),
        dataset("One."),
    )

    assert result.status is RunStatus.INCOMPLETE
    assert result.problems == ["Couldn't detect."]


def test_claim_with_no_verdict_makes_it_incomplete() -> None:
    result = run(FakePipeline(answer=False), dataset("One."))

    assert result.status is RunStatus.INCOMPLETE


def test_pipeline_crash_makes_it_incomplete() -> None:
    result = run(FakePipeline(fail=RuntimeError("boom")), dataset("One."))

    assert result.status is RunStatus.INCOMPLETE
    assert "boom" in result.problems[0]


def test_segments_are_paced_by_the_previous_ones_spoken_length() -> None:
    waits: list[float] = []

    async def record(seconds: float) -> None:
        waits.append(seconds)

    async def collect() -> list[str]:
        texts = ["one two three four five", "six"]
        return [s.text async for s in paced_segments(texts, sleep=record)]

    assert asyncio.run(collect()) == ["one two three four five", "six"]
    assert waits == [spoken_seconds("one two three four five")]
    assert waits == [2.0]


def test_fixed_delay_overrides_spoken_pace() -> None:
    waits: list[float] = []

    async def record(seconds: float) -> None:
        waits.append(seconds)

    async def collect() -> None:
        async for _ in paced_segments(["a b c", "d"], delay=0.5, sleep=record):
            pass

    asyncio.run(collect())

    assert waits == [0.5]


def failing() -> FakePipeline:
    return FakePipeline(extra=(ErrorMessage(message="Quota."),))


def test_run_stops_after_a_failed_retry_and_resume_skips_what_finished(
    tmp_path,
) -> None:
    datasets = {
        "a": dataset("A."),
        "b": dataset("B."),
        "c": dataset("C."),
    }
    pipelines = iter([FakePipeline(), failing(), failing()])

    finished = asyncio.run(
        run_all(tmp_path, datasets, lambda: next(pipelines), sleep=no_sleep)
    )

    assert not finished
    assert raw_path(tmp_path, "a").exists()
    assert raw_path(tmp_path, "b").exists()
    assert not raw_path(tmp_path, "c").exists()

    made = []

    def new_pipeline() -> FakePipeline:
        made.append(True)
        return FakePipeline()

    assert asyncio.run(run_all(tmp_path, datasets, new_pipeline, sleep=no_sleep))
    # Only b (which failed) and c (which never ran) are redone.
    assert len(made) == 2


def test_one_failure_is_retried_after_a_cooldown(tmp_path) -> None:
    waits: list[float] = []

    async def record(seconds: float) -> None:
        waits.append(seconds)

    pipelines = iter([failing(), FakePipeline()])

    finished = asyncio.run(
        run_all(tmp_path, {"a": dataset("A.")}, lambda: next(pipelines), sleep=record)
    )

    assert finished
    assert waits == [RETRY_COOLDOWN_SECONDS]
    saved = ConversationResult.model_validate_json(raw_path(tmp_path, "a").read_text())
    assert saved.status is RunStatus.COMPLETE
    assert saved.problems == []


def test_saved_transcripts_replace_the_datasets_words(tmp_path) -> None:
    transcripts = {"a": ["Heard this.", "And this."]}

    asyncio.run(
        run_all(
            tmp_path,
            {"a": dataset("Said that.")},
            FakePipeline,
            sleep=no_sleep,
            transcripts=transcripts,
        )
    )

    saved = ConversationResult.model_validate_json(raw_path(tmp_path, "a").read_text())
    assert [segment.text for segment in saved.segments] == ["Heard this.", "And this."]
    # Still the same conversation, so scoring can compare it with a text run.
    assert saved.segments_hash == dataset("Said that.").segments_hash


def test_changed_words_are_redone_on_resume(tmp_path) -> None:
    old = ConversationResult(
        dataset="a", segments_hash="old", status=RunStatus.COMPLETE
    )
    write_model(raw_path(tmp_path, "a"), old)
    made = []

    def new_pipeline() -> FakePipeline:
        made.append(True)
        return FakePipeline()

    asyncio.run(run_all(tmp_path, {"a": dataset("A.")}, new_pipeline, sleep=no_sleep))

    assert len(made) == 1
