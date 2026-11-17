"""Speech-to-text priority 1: the Groq Whisper API (AGENTS.md section 2.1)."""

import logging
import time
import uuid
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta

from groq import AsyncGroq

from truthline_backend.config import get_settings
from truthline_backend.pipeline.models import TranscriptSegment
from truthline_backend.pipeline.pause_chunker import PauseChunker
from truthline_backend.pipeline.stages import Transcriber
from truthline_backend.rate_limit import RateLimit, RateLimiter, TokenBucketRateLimiter

logger = logging.getLogger(__name__)

# Groq free-tier limits for whisper-large-v3 (console.groq.com/settings/limits):
# 20 requests/min, 2,000 requests/day, 7,200 audio seconds/hour. Each request
# is billed as at least 10 s of audio, and chunks are at most 10 s, so the
# hourly audio cap works out to 720 requests/hour. Raise these if the team
# moves to a paid tier.
#
# The request limits refill continuously: measured 2026-11-05, the 21st call of
# a burst got a 429 with `retry-after: 3`, and calls 3.1 s apart then all
# passed. Each call also moved `x-ratelimit-reset-requests` on by 43.2 s, which
# is 24 h / 2,000. Groq reports nothing on the audio limit, so treating it the
# same way is an assumption.
GROQ_WHISPER_LIMITS = (
    RateLimit(max_calls=20, period=60),
    RateLimit(max_calls=720, period=60 * 60),
    RateLimit(max_calls=2_000, period=24 * 60 * 60),
)

# Groq counts every request on the key together, so all transcribers share it.
_shared_limiter = TokenBucketRateLimiter("Groq Whisper", GROQ_WHISPER_LIMITS)


class GroqWhisperTranscriber(Transcriber):
    """Transcribes a live audio stream with Groq's hosted Whisper.

    The audio stream is raw PCM in the format in `pause_chunker` (16 kHz, mono,
    16-bit), in pieces of any size. It is cut into chunks at the speaker's
    pauses (at most 10 s each, which the hourly limit in `GROQ_WHISPER_LIMITS`
    relies on), and each chunk is sent to Groq as a WAV file.

    Requests are throttled to stay under Groq's limits. If a quota is used up
    for longer than the limiter will wait, `RateLimitExceeded` is raised, and
    a 429 that still happens after the SDK's retries raises
    `groq.RateLimitError`. Either way the stream stops loudly instead of
    silently dropping audio.

    The end of the previous transcript (up to `context_chars` characters) is
    sent as Whisper's `prompt`, so wording and spelling stay consistent from
    one chunk to the next. Set `context_chars=0` to turn this off.

    Segment times are the chunk's position in the audio, counted from when
    `transcribe` started reading the stream.
    """

    def __init__(
        self,
        client: AsyncGroq | None = None,
        model: str = "whisper-large-v3",
        language: str | None = "en",
        rate_limiter: RateLimiter | None = None,
        chunker_factory: Callable[[], PauseChunker] = PauseChunker,
        context_chars: int = 200,
    ) -> None:
        if client is None:
            api_key = get_settings().groq_api_key
            if api_key is None:
                raise RuntimeError("GROQ_API_KEY is not set (see backend/.env).")
            client = AsyncGroq(api_key=api_key.get_secret_value())
        self._client = client
        self._model = model
        self._language = language
        self._rate_limiter = rate_limiter or _shared_limiter
        self._chunker_factory = chunker_factory
        self._context_chars = context_chars

    async def transcribe(
        self, audio: AsyncIterator[bytes]
    ) -> AsyncIterator[TranscriptSegment]:
        """Yield one segment per spoken chunk, as soon as it is transcribed."""
        stream_start = datetime.now(UTC)
        context = ""
        async for chunk in self._chunker_factory().chunks(audio):
            started = time.perf_counter()
            await self._rate_limiter.acquire()
            kwargs = {"language": self._language} if self._language else {}
            if context:
                kwargs["prompt"] = context
            response = await self._client.audio.transcriptions.create(
                file=("chunk.wav", chunk.to_wav()), model=self._model, **kwargs
            )
            transcription_ms = (time.perf_counter() - started) * 1000
            logger.info(
                "Transcribed %.1f-%.1f s in %.0f ms",
                chunk.start_seconds,
                chunk.end_seconds,
                transcription_ms,
            )

            text = response.text.strip()
            if not text:
                continue
            context = _tail(f"{context} {text}", self._context_chars)
            yield TranscriptSegment(
                id=str(uuid.uuid4()),
                text=text,
                start_time=stream_start + timedelta(seconds=chunk.start_seconds),
                end_time=stream_start + timedelta(seconds=chunk.end_seconds),
                transcription_ms=transcription_ms,
            )


def _tail(text: str, max_chars: int) -> str:
    """The last `max_chars` of `text`, starting at a whole word."""
    text = text.strip()
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text
    tail = text[-max_chars:]
    # Drop the partial word the cut landed in, unless it landed on a space.
    if text[-max_chars - 1] != " ":
        tail = tail.partition(" ")[2]
    return tail.strip()
