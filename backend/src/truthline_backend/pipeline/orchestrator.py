"""Runs the four pipeline stages together over one conversation.

Claim detection takes one segment at a time, in order, because each call
builds on the ones before it (context and claims already found). Each claim
found is then retrieved and verified in its own task, so a slow check doesn't
hold up later claims. Everything is streamed as `StreamMessage`s as it
happens, and per-stage timings go out with each verdict (AGENTS.md 4.2).

There's no HTTP here, so the evaluation scripts can run it headless.
"""

import asyncio
import logging
import time
from collections import deque
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass

from truthline_backend.pipeline.llm import LlmQuotaError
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
from truthline_backend.pipeline.stages import (
    ClaimDetector,
    ClaimVerifier,
    EvidenceRetriever,
    Transcriber,
)

logger = logging.getLogger(__name__)

RETRIEVAL_FAILED_EXPLANATION = "The web search failed, so this claim wasn't checked."
CHECK_FAILED_EXPLANATION = "The fact check failed, so this claim wasn't checked."
DETECTION_FAILED_MESSAGE = "Couldn't look for claims in part of the conversation."
QUOTA_USED_UP_MESSAGE = (
    "The AI service's usage limit has been reached, so claims can't be checked "
    "right now. Try again later, or use a different API key."
)

# The most text detected together, unless one segment is longer. A long pasted
# transcript arrives all at once, and without this it would become one prompt
# too big for the LLM's token limit, losing every claim in it.
MAX_BATCH_CHARS = 2_000

Emit = Callable[[StreamMessage], None]


@dataclass(frozen=True)
class _Waiting:
    """A segment waiting for claim detection, and when it arrived."""

    segment: TranscriptSegment
    arrived: float


class FactCheckPipeline:
    """The fact-checking pipeline for one conversation.

    Use a new instance (with new stages) per conversation, since the claim
    detector keeps state between segments.
    """

    def __init__(
        self,
        transcriber: Transcriber,
        detector: ClaimDetector,
        retriever: EvidenceRetriever,
        verifier: ClaimVerifier,
    ) -> None:
        self._transcriber = transcriber
        self._detector = detector
        self._retriever = retriever
        self._verifier = verifier
        self._quota_used_up = False

    def run_audio(
        self,
        audio: AsyncIterator[bytes],
        typed: AsyncIterator[TranscriptSegment] | None = None,
    ) -> AsyncIterator[StreamMessage]:
        """Fact-check live audio, in the format the transcriber expects.

        Segments from `typed` (sentences the user typed) are checked alongside
        the transcribed ones, as they arrive. Both streams must end.
        """
        segments = self._transcriber.transcribe(audio)
        return self.run(segments if typed is None else _merge(segments, typed))

    async def run(
        self, segments: AsyncIterator[TranscriptSegment]
    ) -> AsyncIterator[StreamMessage]:
        """Fact-check a stream of transcript segments, yielding messages.

        Ends once the segments run out and every claim found has a verdict.
        Closing the generator early, or cancelling the task iterating it,
        cancels all the work still in flight.
        """
        messages: asyncio.Queue[StreamMessage | None] = asyncio.Queue()
        worker = asyncio.create_task(self._run(segments, messages.put_nowait))
        worker.add_done_callback(lambda _: messages.put_nowait(None))
        try:
            while (message := await messages.get()) is not None:
                yield message
            await worker  # Re-raises anything unexpected.
        finally:
            worker.cancel()
            await asyncio.wait([worker])

    async def _run(
        self, segments: AsyncIterator[TranscriptSegment], emit: Emit
    ) -> None:
        waiting: asyncio.Queue[_Waiting | None] = asyncio.Queue()
        async with asyncio.TaskGroup() as checks:
            checks.create_task(self._detect_claims(waiting, emit, checks))
            try:
                async for segment in segments:
                    emit(TranscriptSegmentMessage(segment=segment))
                    waiting.put_nowait(_Waiting(segment, time.perf_counter()))
            except Exception as error:
                # For example a used-up speech-to-text quota. Stop listening,
                # but still check the claims already heard.
                logger.exception("Transcription failed")
                emit(
                    ErrorMessage(
                        message=f"Speech-to-text stopped working: {error}", fatal=True
                    )
                )
            finally:
                waiting.put_nowait(None)

    async def _detect_claims(
        self,
        waiting: asyncio.Queue[_Waiting | None],
        emit: Emit,
        checks: asyncio.TaskGroup,
    ) -> None:
        """Detect claims in each segment in turn, starting a check per claim."""
        held: deque[_Waiting | None] = deque()
        while True:
            item = held.popleft() if held else await waiting.get()
            if item is None:
                return
            batch = [item]
            size = len(item.segment.text)
            # Segments that queued up while the last call ran (say, held up by
            # rate limits) are detected together, so we don't fall behind.
            while not waiting.empty():
                item = waiting.get_nowait()
                if item is None or size + len(item.segment.text) > MAX_BATCH_CHARS:
                    held.append(item)
                    break
                batch.append(item)
                size += len(item.segment.text)
            await self._detect(batch, emit, checks)

    async def _detect(
        self, ready: Sequence[_Waiting], emit: Emit, checks: asyncio.TaskGroup
    ) -> None:
        if self._quota_used_up:
            return
        segment = _join([item.segment for item in ready])
        started = time.perf_counter()
        try:
            claims = await self._detector.detect(segment)
        except LlmQuotaError:
            self._report_quota_used_up(emit)
            return
        except Exception:
            logger.exception("Claim detection failed")
            emit(ErrorMessage(message=DETECTION_FAILED_MESSAGE))
            return
        detection_ms = (time.perf_counter() - started) * 1000
        for claim in claims:
            emit(ClaimDetectedMessage(claim=claim))
            checks.create_task(
                self._check(
                    claim,
                    ready[0].arrived,
                    segment.transcription_ms,
                    detection_ms,
                    emit,
                )
            )

    async def _check(
        self,
        claim: Claim,
        arrived: float,
        transcription_ms: float,
        detection_ms: float,
        emit: Emit,
    ) -> None:
        """Retrieve evidence for one claim and verify it. Always sends a verdict."""
        started = time.perf_counter()
        retrieved = started
        # The explanation stays the usual one for a failed check, and the reason
        # goes out once, as an error message.
        result = _unverifiable(claim, CHECK_FAILED_EXPLANATION)
        # Don't spend search credits on a claim that can't be verified anyway.
        if not self._quota_used_up:
            try:
                sources = await self._retriever.retrieve(claim)
            except Exception:
                logger.exception("Evidence retrieval failed for claim %s", claim.id)
                retrieved = time.perf_counter()
                result = _unverifiable(claim, RETRIEVAL_FAILED_EXPLANATION)
            else:
                retrieved = time.perf_counter()
                try:
                    result = await self._verifier.verify(claim, sources)
                except LlmQuotaError:
                    self._report_quota_used_up(emit)
                except Exception:
                    logger.exception("Verification failed for claim %s", claim.id)
        verified = time.perf_counter()

        timings = StageTimings(
            transcription_ms=round(transcription_ms, 1),
            detection_ms=round(detection_ms, 1),
            retrieval_ms=round((retrieved - started) * 1000, 1),
            verification_ms=round((verified - retrieved) * 1000, 1),
            total_ms=round(transcription_ms + (verified - arrived) * 1000, 1),
        )
        logger.info(
            "%s in %.0f ms (transcribe %.0f, detect %.0f, retrieve %.0f, verify %.0f)"
            ": %s",
            result.verdict,
            timings.total_ms,
            timings.transcription_ms,
            timings.detection_ms,
            timings.retrieval_ms,
            timings.verification_ms,
            claim.text,
        )
        emit(ClaimVerifiedMessage(result=result, timings=timings))

    def _report_quota_used_up(self, emit: Emit) -> None:
        """Tell the user once. From now on, no more calls are worth making."""
        if not self._quota_used_up:
            logger.error("The LLM quota is used up")
            emit(ErrorMessage(message=QUOTA_USED_UP_MESSAGE))
        self._quota_used_up = True


async def _merge(
    *streams: AsyncIterator[TranscriptSegment],
) -> AsyncIterator[TranscriptSegment]:
    """The segments of all `streams`, as they arrive. Ends when they all end.

    An error in any stream is raised straight away.
    """
    queue: asyncio.Queue[TranscriptSegment | Exception | None] = asyncio.Queue()

    async def pump(stream: AsyncIterator[TranscriptSegment]) -> None:
        try:
            async for segment in stream:
                queue.put_nowait(segment)
        except Exception as error:
            queue.put_nowait(error)
        finally:
            queue.put_nowait(None)

    pumps = [asyncio.create_task(pump(stream)) for stream in streams]
    try:
        remaining = len(pumps)
        while remaining:
            item = await queue.get()
            if item is None:
                remaining -= 1
            elif isinstance(item, Exception):
                raise item
            else:
                yield item
    finally:
        for task in pumps:
            task.cancel()
        await asyncio.wait(pumps)


def _join(segments: Sequence[TranscriptSegment]) -> TranscriptSegment:
    """One segment covering all of `segments`, named after the last one.

    It keeps the first one's transcription time, because `total_ms` is counted
    from when the first one arrived.
    """
    if len(segments) == 1:
        return segments[0]
    return TranscriptSegment(
        id=segments[-1].id,
        text=" ".join(segment.text for segment in segments),
        start_time=segments[0].start_time,
        end_time=segments[-1].end_time,
        transcription_ms=segments[0].transcription_ms,
    )


def _unverifiable(claim: Claim, explanation: str) -> VerificationResult:
    return VerificationResult(
        claim_id=claim.id, verdict=Verdict.UNVERIFIABLE, explanation=explanation
    )
