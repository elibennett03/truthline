"""Speech-to-text priority 1: the Groq Whisper API (AGENTS.md section 2.1)."""

import logging
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from groq import AsyncGroq

from truthline_backend.config import get_settings
from truthline_backend.pipeline.models import TranscriptSegment
from truthline_backend.pipeline.stages import Transcriber
from truthline_backend.rate_limit import RateLimit, SlidingWindowRateLimiter

logger = logging.getLogger(__name__)

# Groq free-tier limits for whisper-large-v3 (console.groq.com/settings/limits):
# 20 requests/min, 2,000 requests/day, 7,200 audio seconds/hour. Each request
# is billed as at least 10 s of audio, so with chunks of 10 s or less the
# hourly audio cap works out to 720 requests/hour. Raise these if the team
# moves to a paid tier.
GROQ_WHISPER_LIMITS = (
    RateLimit(max_calls=20, period=60),
    RateLimit(max_calls=720, period=60 * 60),
    RateLimit(max_calls=2_000, period=24 * 60 * 60),
)

# Groq counts every request on the key together, so all transcribers share it.
_shared_limiter = SlidingWindowRateLimiter("Groq Whisper", GROQ_WHISPER_LIMITS)


class GroqWhisperTranscriber(Transcriber):
    """Transcribes audio chunks with Groq's hosted Whisper.

    Each `bytes` item from the audio stream must be one complete, short audio
    file (for example a few seconds of WAV), not a raw slice of a byte stream.
    Groq transcribes whole files, so whoever chunks the audio (the app, or a
    script) has to cut it into self-contained files. Keep chunks at 10 s or
    less, or the hourly audio limit in `GROQ_WHISPER_LIMITS` undercounts.

    Requests are throttled to stay under Groq's limits. If a quota is used up
    for longer than the limiter will wait, `RateLimitExceeded` is raised, and
    a 429 that still happens after the SDK's retries raises
    `groq.RateLimitError`. Either way the stream stops loudly instead of
    silently dropping audio.

    Chunks are assumed to be back to back, so a segment's `start_time` is the
    previous chunk's arrival time and its `end_time` is its own arrival time.
    """

    def __init__(
        self,
        client: AsyncGroq | None = None,
        model: str = "whisper-large-v3",
        language: str | None = "en",
        filename: str = "chunk.wav",
        rate_limiter: SlidingWindowRateLimiter | None = None,
    ) -> None:
        if client is None:
            api_key = get_settings().groq_api_key
            if api_key is None:
                raise RuntimeError("GROQ_API_KEY is not set (see backend/.env).")
            client = AsyncGroq(api_key=api_key.get_secret_value())
        self._client = client
        self._model = model
        self._language = language
        # Groq works out the audio format from the file extension.
        self._filename = filename
        self._rate_limiter = rate_limiter or _shared_limiter

    async def transcribe(
        self, audio: AsyncIterator[bytes]
    ) -> AsyncIterator[TranscriptSegment]:
        """Yield one segment per chunk that contains speech."""
        previous_end = datetime.now(UTC)
        async for chunk in audio:
            received_at = datetime.now(UTC)
            await self._rate_limiter.acquire()
            started = time.perf_counter()
            kwargs = {"language": self._language} if self._language else {}
            response = await self._client.audio.transcriptions.create(
                file=(self._filename, chunk), model=self._model, **kwargs
            )
            logger.info(
                "Transcribed %d-byte chunk in %.0f ms",
                len(chunk),
                (time.perf_counter() - started) * 1000,
            )

            start_time, previous_end = previous_end, received_at
            text = response.text.strip()
            if not text:
                continue
            yield TranscriptSegment(
                id=str(uuid.uuid4()),
                text=text,
                start_time=start_time,
                end_time=received_at,
            )
