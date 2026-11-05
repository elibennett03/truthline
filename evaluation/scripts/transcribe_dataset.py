"""Transcribe each conversation's audio once and save what speech-to-text heard.

Saving means an LLM or search failure later never repeats the Whisper calls, and
the same words can be replayed with `run_evaluation.py --transcripts <condition>`.
Calls the real Groq API, so it needs GROQ_API_KEY in backend/.env.

    uv run --project backend python evaluation/scripts/transcribe_dataset.py tts
"""

import argparse
import asyncio
import hashlib
import logging
from pathlib import Path

from run_results import (
    RESULTS_DIR,
    SavedTranscript,
    load_transcript,
    transcript_path,
    write_model,
)
from synthesize_audio import AUDIO_DIR
from transcribe_file import check_format, pcm_pieces
from truthline_backend.pipeline.groq_whisper_transcriber import (
    GroqWhisperTranscriber,
)

logger = logging.getLogger("transcribe_dataset")


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


async def transcribe(wav: Path) -> list[str]:
    segments = GroqWhisperTranscriber().transcribe(pcm_pieces(wav))
    return [segment.text async for segment in segments]


async def run(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    output = args.results_dir / "stt" / args.condition
    for wav in sorted(args.audio_dir.glob(f"*/{args.condition}.wav")):
        name = wav.parent.name
        if args.only and name not in args.only:
            continue
        check_format(parser, wav)
        audio_hash = file_hash(wav)
        path = transcript_path(output, name)
        if path.exists() and load_transcript(output, name).audio_sha256 == audio_hash:
            logger.info("%s: already done", name)
            continue
        segments = await transcribe(wav)
        write_model(
            path,
            SavedTranscript(
                dataset=name,
                condition=args.condition,
                audio_sha256=audio_hash,
                segments=segments,
            ),
        )
        logger.info("%s: %d segments", name, len(segments))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("condition", help="tts, tts_noisy, recorded or your own")
    parser.add_argument("--only", nargs="+", help="only these dataset names")
    parser.add_argument("--audio-dir", type=Path, default=AUDIO_DIR)
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logger.setLevel(logging.INFO)
    asyncio.run(run(args, parser))


if __name__ == "__main__":
    main()
