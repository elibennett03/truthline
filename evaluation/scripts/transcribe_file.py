"""Transcribe a local WAV file with the backend transcriber, as if it were live.

The file's raw audio is streamed in small pieces, the way the app will send
it, and the backend cuts it into chunks at the speaker's pauses. Calls the
real Groq API, so it needs GROQ_API_KEY in backend/.env. The WAV must be
16 kHz, mono, 16-bit (convert others with `ffmpeg -i in -ar 16000 -ac 1 out.wav`).

    uv run --project backend python evaluation/scripts/transcribe_file.py talk.wav
"""

import argparse
import asyncio
import logging
import wave
from collections.abc import AsyncIterator
from functools import partial
from pathlib import Path

from truthline_backend.pipeline.groq_whisper_transcriber import (
    GroqWhisperTranscriber,
)
from truthline_backend.pipeline.pause_chunker import (
    CHANNELS,
    SAMPLE_RATE,
    SAMPLE_WIDTH,
    PauseChunker,
)

logger = logging.getLogger("transcribe_file")

# Stream the file in 100 ms pieces, like a phone sending mic audio.
PIECE_FRAMES = SAMPLE_RATE // 10


async def pcm_pieces(path: Path) -> AsyncIterator[bytes]:
    """Yield the file's raw PCM in small pieces."""
    with wave.open(str(path), "rb") as source:
        while frames := source.readframes(PIECE_FRAMES):
            yield frames


def check_format(parser: argparse.ArgumentParser, path: Path) -> None:
    with wave.open(str(path), "rb") as source:
        found = (source.getframerate(), source.getnchannels(), source.getsampwidth())
    if found != (SAMPLE_RATE, CHANNELS, SAMPLE_WIDTH):
        parser.error(
            f"{path} is {found[0]} Hz, {found[1]} channel(s), {found[2] * 8}-bit; "
            "need 16000 Hz mono 16-bit. Convert it with: "
            f"ffmpeg -i {path} -ar 16000 -ac 1 out.wav"
        )


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("wav", type=Path, help="path to a 16 kHz mono .wav file")
    parser.add_argument(
        "--min-pause-ms",
        type=int,
        default=500,
        help="silence that ends a chunk (default 500)",
    )
    parser.add_argument(
        "--aggressiveness",
        type=int,
        choices=range(4),
        default=3,
        help="how strict the speech detector is, 0-3 (default 3)",
    )
    args = parser.parse_args()
    check_format(parser, args.wav)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # The Groq SDK's HTTP client logs every request at INFO; keep only problems.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    transcriber = GroqWhisperTranscriber(
        chunker_factory=partial(
            PauseChunker,
            min_pause_ms=args.min_pause_ms,
            aggressiveness=args.aggressiveness,
        )
    )
    async for segment in transcriber.transcribe(pcm_pieces(args.wav)):
        logger.info("> %s", segment.text)


if __name__ == "__main__":
    asyncio.run(main())
