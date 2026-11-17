import asyncio
from collections.abc import AsyncIterator

from tests.fakes import (
    FakeDetector,
    FakeRetriever,
    FakeTranscriber,
    FakeVerifier,
    segment,
)
from truthline_backend.pipeline.llm import LlmQuotaError
from truthline_backend.pipeline.models import (
    Claim,
    ClaimDetectedMessage,
    ClaimVerifiedMessage,
    ErrorMessage,
    StreamMessage,
    TranscriptSegment,
    TranscriptSegmentMessage,
    Verdict,
)
from truthline_backend.pipeline.orchestrator import (
    CHECK_FAILED_EXPLANATION,
    DETECTION_FAILED_MESSAGE,
    MAX_BATCH_CHARS,
    QUOTA_USED_UP_MESSAGE,
    RETRIEVAL_FAILED_EXPLANATION,
    FactCheckPipeline,
)


def pipeline(**stages) -> FactCheckPipeline:
    return FactCheckPipeline(
        transcriber=stages.get("transcriber", FakeTranscriber()),
        detector=stages.get("detector", FakeDetector()),
        retriever=stages.get("retriever", FakeRetriever()),
        verifier=stages.get("verifier", FakeVerifier()),
    )


async def paced(
    detector: FakeDetector, *texts: str
) -> AsyncIterator[TranscriptSegment]:
    """Yields each segment once detection has started on the one before.

    Like live speech, where segments arrive seconds apart, so each one is
    detected on its own.
    """
    for index, text in enumerate(texts):
        while len(detector.seen) < index:
            await asyncio.sleep(0)
        yield segment(text, id=f"s{index + 1}")


def run(*texts: str, **stages) -> list[StreamMessage]:
    async def collect() -> list[StreamMessage]:
        stages.setdefault("detector", FakeDetector())
        source = paced(stages["detector"], *texts)
        async with asyncio.timeout(5):
            return [m async for m in pipeline(**stages).run(source)]

    return asyncio.run(collect())


def verdicts(messages: list[StreamMessage]) -> dict[str, ClaimVerifiedMessage]:
    return {
        m.result.claim_id: m for m in messages if isinstance(m, ClaimVerifiedMessage)
    }


def position(messages: list[StreamMessage], kind: type, id: str) -> int:
    """Where the message of `kind` about segment or claim `id` is."""
    for index, message in enumerate(messages):
        if isinstance(message, kind) and id in (
            getattr(getattr(message, "segment", None), "id", None),
            getattr(getattr(message, "claim", None), "id", None),
            getattr(getattr(message, "result", None), "claim_id", None),
        ):
            return index
    raise AssertionError(f"no {kind.__name__} for {id}")


def test_streams_the_transcript_then_each_claim_then_its_verdict():
    messages = run(
        "The Eiffel Tower is in Berlin.", "How are you?", "Mars has two moons."
    )

    transcript = [
        m.segment.text for m in messages if isinstance(m, TranscriptSegmentMessage)
    ]
    assert transcript == [
        "The Eiffel Tower is in Berlin.",
        "How are you?",
        "Mars has two moons.",
    ]
    claims = [m.claim.id for m in messages if isinstance(m, ClaimDetectedMessage)]
    assert claims == ["c-s1", "c-s3"]
    assert {id: m.result.verdict for id, m in verdicts(messages).items()} == {
        "c-s1": Verdict.FALSE,
        "c-s3": Verdict.TRUE,
    }
    for segment_id, claim_id in [("s1", "c-s1"), ("s3", "c-s3")]:
        heard = position(messages, TranscriptSegmentMessage, segment_id)
        detected = position(messages, ClaimDetectedMessage, claim_id)
        verified = position(messages, ClaimVerifiedMessage, claim_id)
        assert heard < detected < verified


def test_each_verdict_comes_with_its_stage_timings():
    [verified] = verdicts(run("Mars has two moons.")).values()

    timings = verified.timings
    assert min(timings.detection_ms, timings.retrieval_ms, timings.verification_ms) >= 0
    assert timings.total_ms >= timings.retrieval_ms + timings.verification_ms


def test_total_time_includes_the_time_speech_to_text_took():
    async def transcribed() -> AsyncIterator[TranscriptSegment]:
        yield segment("Mars has two moons.").model_copy(
            update={"transcription_ms": 60_000.0}
        )

    async def collect() -> list[StreamMessage]:
        return [message async for message in pipeline().run(transcribed())]

    [verified] = verdicts(asyncio.run(collect())).values()

    assert verified.timings.transcription_ms == 60_000.0
    assert verified.timings.total_ms >= 60_000.0


def test_text_that_skipped_speech_to_text_has_no_transcription_time():
    [verified] = verdicts(run("Mars has two moons.")).values()

    assert verified.timings.transcription_ms == 0


def test_segments_detected_together_count_from_the_first_ones_transcription():
    async def scenario() -> list[StreamMessage]:
        gate = asyncio.Event()
        detector = FakeDetector(gate=gate)

        async def transcribed() -> AsyncIterator[TranscriptSegment]:
            for text, ms in [("One.", 100.0), ("Two.", 200.0), ("Three.", 300.0)]:
                yield segment(text, id=text).model_copy(update={"transcription_ms": ms})
                await asyncio.sleep(0)
            gate.set()

        return [
            message async for message in pipeline(detector=detector).run(transcribed())
        ]

    verified = verdicts(asyncio.run(scenario())).values()

    # One. goes to detection alone. Two. and Three. queue behind it.
    assert sorted(v.timings.transcription_ms for v in verified) == [100.0, 200.0]


def test_a_slow_check_does_not_hold_up_later_claims():
    async def scenario() -> list[str]:
        gate = asyncio.Event()
        detector = FakeDetector()
        checker = pipeline(
            detector=detector, retriever=FakeRetriever(gates={"Slow claim.": gate})
        )
        order = []
        async with asyncio.timeout(5):
            source = paced(detector, "Slow claim.", "Fast claim.")
            async for message in checker.run(source):
                if isinstance(message, ClaimVerifiedMessage):
                    order.append(message.result.claim_id)
                    gate.set()
        return order

    assert asyncio.run(scenario()) == ["c-s2", "c-s1"]


def test_segments_that_queue_up_during_a_slow_detection_are_detected_together():
    async def scenario() -> tuple[list[str], list[StreamMessage]]:
        gate = asyncio.Event()
        detector = FakeDetector(gate=gate)

        async def source() -> AsyncIterator[TranscriptSegment]:
            yield segment("One.", id="s1")
            while not detector.seen:
                await asyncio.sleep(0)
            # The first call is still running, so these two have to wait.
            yield segment("Two.", id="s2")
            yield segment("Three.", id="s3")
            gate.set()

        async with asyncio.timeout(5):
            messages = [m async for m in pipeline(detector=detector).run(source())]
        return detector.seen, messages

    seen, messages = asyncio.run(scenario())

    assert seen == ["One.", "Two. Three."]
    claims = [m.claim for m in messages if isinstance(m, ClaimDetectedMessage)]
    assert [(c.text, c.segment_id) for c in claims] == [
        ("One.", "s1"),
        ("Two. Three.", "s3"),
    ]


def test_a_failed_detection_sends_an_error_and_carries_on():
    messages = run("Broken.", "Mars has two moons.", detector=FakeDetector({"Broken."}))

    errors = [m for m in messages if isinstance(m, ErrorMessage)]
    assert [(e.message, e.fatal) for e in errors] == [(DETECTION_FAILED_MESSAGE, False)]
    assert list(verdicts(messages)) == ["c-s2"]


def test_a_failed_search_makes_the_claim_unverifiable():
    retriever = FakeRetriever(fail_on={"Mars has two moons."})

    [verified] = verdicts(run("Mars has two moons.", retriever=retriever)).values()

    assert verified.result.verdict is Verdict.UNVERIFIABLE
    assert verified.result.explanation == RETRIEVAL_FAILED_EXPLANATION


def test_a_crashing_verifier_makes_the_claim_unverifiable():
    verifier = FakeVerifier(fail_on={"Mars has two moons."})

    [verified] = verdicts(run("Mars has two moons.", verifier=verifier)).values()

    assert verified.result.verdict is Verdict.UNVERIFIABLE
    assert verified.result.explanation == CHECK_FAILED_EXPLANATION


def test_a_transcription_failure_is_fatal_but_claims_already_heard_get_verdicts():
    async def broken_transcript() -> AsyncIterator[TranscriptSegment]:
        yield segment("Mars has two moons.")
        raise RuntimeError("quota used up")

    async def collect() -> list[StreamMessage]:
        async with asyncio.timeout(5):
            return [m async for m in pipeline().run(broken_transcript())]

    messages = asyncio.run(collect())

    [error] = [m for m in messages if isinstance(m, ErrorMessage)]
    assert error.fatal
    assert "quota used up" in error.message
    assert list(verdicts(messages)) == ["c-s1"]


def test_closing_the_stream_early_cancels_checks_in_flight():
    async def scenario() -> list[str]:
        retriever = FakeRetriever(gates={"Mars has two moons.": asyncio.Event()})
        detector = FakeDetector()
        stream = pipeline(detector=detector, retriever=retriever).run(
            paced(detector, "Mars has two moons.")
        )
        async with asyncio.timeout(5):
            async for message in stream:
                if isinstance(message, ClaimDetectedMessage):
                    break
            await stream.aclose()
        return retriever.cancelled

    assert asyncio.run(scenario()) == ["Mars has two moons."]


def test_run_audio_transcribes_the_audio_first():
    async def audio() -> AsyncIterator[bytes]:
        yield b"Mars has two moons."

    async def collect() -> list[StreamMessage]:
        async with asyncio.timeout(5):
            return [m async for m in pipeline().run_audio(audio())]

    messages = asyncio.run(collect())

    assert isinstance(messages[0], TranscriptSegmentMessage)
    assert messages[0].segment.text == "Mars has two moons."
    assert list(verdicts(messages)) == ["c-s1"]


def test_queued_segments_are_detected_in_batches_of_limited_size():
    long = "x" * (MAX_BATCH_CHARS // 2 - 1)

    async def scenario() -> list[str]:
        gate = asyncio.Event()
        detector = FakeDetector(gate=gate)

        async def source() -> AsyncIterator[TranscriptSegment]:
            for index in range(5):
                yield segment(f"{long}{index}", id=f"s{index}")
            await asyncio.sleep(0)
            gate.set()

        [_ async for _ in pipeline(detector=detector).run(source())]
        return detector.seen

    seen = asyncio.run(scenario())

    # All the text, in order, and no batch over the limit.
    assert " ".join(seen) == " ".join(f"{long}{index}" for index in range(5))
    assert len(seen) > 1
    assert all(len(text) <= MAX_BATCH_CHARS + 1 for text in seen)


def test_a_segment_over_the_batch_limit_is_still_detected():
    text = "x" * (MAX_BATCH_CHARS + 500)

    [verified] = verdicts(run(text)).values()

    assert verified.result.claim_id == "c-s1"


class QuotaUsedUpDetector(FakeDetector):
    """Runs out of quota once it reaches the segment `used_up_at` (from 1)."""

    def __init__(self, used_up_at: int) -> None:
        super().__init__()
        self._used_up_at = used_up_at

    async def detect(self, segment: TranscriptSegment) -> list[Claim]:
        if len(self.seen) + 1 >= self._used_up_at:
            self.seen.append(segment.text)
            raise LlmQuotaError("used up")
        return await super().detect(segment)


class QuotaUsedUpVerifier(FakeVerifier):
    async def verify(self, claim: Claim, sources: list) -> None:
        raise LlmQuotaError("used up")


class CountingRetriever(FakeRetriever):
    def __init__(self) -> None:
        super().__init__()
        self.searched: list[str] = []

    async def retrieve(self, claim: Claim) -> list:
        self.searched.append(claim.text)
        return await super().retrieve(claim)


def errors(messages: list[StreamMessage]) -> list[str]:
    return [m.message for m in messages if isinstance(m, ErrorMessage)]


def test_a_used_up_quota_in_verification_is_reported_once_and_every_claim_answered():
    # Not `run`: its segments wait for detection, which stops with the quota.
    async def source() -> AsyncIterator[TranscriptSegment]:
        for index, text in enumerate(["One.", "Two.", "Three."], start=1):
            yield segment(text, id=f"s{index}")
            await asyncio.sleep(0)

    async def collect() -> list[StreamMessage]:
        checker = pipeline(verifier=QuotaUsedUpVerifier())
        async with asyncio.timeout(5):
            return [m async for m in checker.run(source())]

    messages = asyncio.run(collect())

    assert errors(messages) == [QUOTA_USED_UP_MESSAGE]
    found = [m for m in messages if isinstance(m, ClaimDetectedMessage)]
    answered = verdicts(messages)
    assert {m.claim.id for m in found} == set(answered)
    assert found
    for verified in answered.values():
        assert verified.result.verdict is Verdict.UNVERIFIABLE
        assert verified.result.explanation == CHECK_FAILED_EXPLANATION


def test_a_used_up_quota_in_detection_stops_further_calls():
    detector = QuotaUsedUpDetector(used_up_at=2)

    messages = run("One.", "Two.", "Three.", detector=detector)

    assert errors(messages) == [QUOTA_USED_UP_MESSAGE]
    assert detector.seen == ["One.", "Two."]
    # The claim found before the quota ran out still gets its verdict.
    assert list(verdicts(messages)) == ["c-s1"]
    # The transcript carries on.
    assert sum(isinstance(m, TranscriptSegmentMessage) for m in messages) == 3


def test_no_search_credits_are_spent_after_the_quota_is_used_up():
    async def scenario() -> tuple[list[str], list[StreamMessage]]:
        detector = FakeDetector()
        retriever = CountingRetriever()
        checker = pipeline(
            detector=detector, retriever=retriever, verifier=QuotaUsedUpVerifier()
        )

        async def source() -> AsyncIterator[TranscriptSegment]:
            yield segment("One.", id="s1")
            while not retriever.searched:
                await asyncio.sleep(0)
            # Let that check fail on the quota before the next claim arrives.
            for _ in range(5):
                await asyncio.sleep(0)
            yield segment("Two.", id="s2")

        async with asyncio.timeout(5):
            return retriever.searched, [m async for m in checker.run(source())]

    searched, messages = asyncio.run(scenario())

    assert searched == ["One."]
    assert errors(messages) == [QUOTA_USED_UP_MESSAGE]
