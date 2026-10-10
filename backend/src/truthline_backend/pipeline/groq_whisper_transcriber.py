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

logger = logging.getLogger(__name__)


class GroqWhisperTranscriber(Transcriber):
    """Transcribes audio chunks with Groq's hosted Whisper.

    Each `bytes` item from the audio stream must be one complete, short audio
    file (for example a few seconds of WAV), not a raw slice of a byte stream.
    Groq transcribes whole files, so whoever chunks the audio (the app, or a
    script) has to cut it into self-contained files.

    Chunks are assumed to be back to back, so a segment's `start_time` is the
    previous chunk's arrival time and its `end_time` is its own arrival time.
    """

    def __init__(
        self,
        client: AsyncGroq | None = None,
        model: str = "whisper-large-v3",
        language: str | None = "en",
        filename: str = "chunk.wav",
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

    async def transcribe(
        self, audio: AsyncIterator[bytes]
    ) -> AsyncIterator[TranscriptSegment]:
        """Yield one segment per chunk that contains speech."""
        previous_end = datetime.now(UTC)
        async for chunk in audio:
            received_at = datetime.now(UTC)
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
