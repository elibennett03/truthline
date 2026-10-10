"""Transcribe a local WAV file with the backend transcriber, chunk by chunk.

Simulates live audio: the file is cut into short self-contained WAV chunks,
the same way the app will send them. Calls the real Groq API, so it needs
GROQ_API_KEY in backend/.env.

    uv run --project backend python evaluation/scripts/transcribe_file.py talk.wav
"""

import argparse
import asyncio
import io
import logging
import wave
from collections.abc import AsyncIterator
from pathlib import Path

from truthline_backend.pipeline.groq_whisper_transcriber import (
    GroqWhisperTranscriber,
)

logger = logging.getLogger("transcribe_file")


async def wav_chunks(path: Path, seconds: float) -> AsyncIterator[bytes]:
    """Yield the file as consecutive WAV files of `seconds` each."""
    with wave.open(str(path), "rb") as source:
        params = source.getparams()
        frames_per_chunk = int(params.framerate * seconds)
        while frames := source.readframes(frames_per_chunk):
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as chunk:
                chunk.setparams(params)
                chunk.writeframes(frames)
            yield buffer.getvalue()


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("wav", type=Path, help="path to a .wav file")
    parser.add_argument(
        "--chunk-seconds", type=float, default=5.0, help="chunk length (default 5)"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # The Groq SDK's HTTP client logs every request at INFO; keep only problems.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    transcriber = GroqWhisperTranscriber()
    async for segment in transcriber.transcribe(
        wav_chunks(args.wav, args.chunk_seconds)
    ):
        logger.info("> %s", segment.text)


if __name__ == "__main__":
    asyncio.run(main())
