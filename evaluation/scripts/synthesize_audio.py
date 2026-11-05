"""Turn ground-truth conversations into speech, for measuring transcription errors.

Uses Windows' built-in voices through powershell.exe, so it runs on Windows or
WSL. Any 16 kHz mono 16-bit WAV can go in the same folder instead, such as a
teammate's recording: `evaluation/audio/<dataset>/recorded.wav`.

Writes `tts.wav` and, with seeded background noise, `tts_noisy.wav`.

    uv run --project backend python evaluation/scripts/synthesize_audio.py
"""

import argparse
import array
import json
import logging
import math
import random
import shutil
import subprocess
import sys
import tempfile
import wave
import zlib
from collections.abc import Sequence
from pathlib import Path

from ground_truth import GROUND_TRUTH_DIR, load_dataset
from truthline_backend.pipeline.pause_chunker import (
    CHANNELS,
    SAMPLE_RATE,
    SAMPLE_WIDTH,
)

logger = logging.getLogger("synthesize_audio")

AUDIO_DIR = Path(__file__).resolve().parents[1] / "audio"
VOICES = ("Microsoft David Desktop", "Microsoft Zira Desktop")
# Longer than the 500 ms pause that ends a chunk, so chunks can end between turns.
GAP_MS = 800
NOISE_SNR_DB = 10.0
INT16_MAX = 32767

_SPEAK_SCRIPT = r"""
param([string]$JobPath)
Add-Type -AssemblyName System.Speech
$jobs = Get-Content -Raw -Encoding UTF8 -LiteralPath $JobPath | ConvertFrom-Json
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
  16000,
  [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
  [System.Speech.AudioFormat.AudioChannel]::Mono
)
foreach ($job in $jobs) {
  $speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
  $speaker.SelectVoice($job.voice)
  $speaker.SetOutputToWaveFile($job.path, $format)
  $speaker.Speak($job.text)
  $speaker.Dispose()
}
"""


def join_with_gaps(parts: Sequence[bytes], gap_ms: int = GAP_MS) -> bytes:
    """Raw PCM parts, one after the other, with silence between them."""
    gap = bytes(SAMPLE_RATE * gap_ms // 1000 * SAMPLE_WIDTH)
    return gap.join(parts)


def add_noise(pcm: bytes, snr_db: float, seed: int) -> bytes:
    """Mix in white noise at `snr_db` below the speech, repeatably."""
    samples = array.array("h")
    samples.frombytes(pcm)
    if sys.byteorder == "big":
        samples.byteswap()
    spoken = [sample for sample in samples if sample]
    if not spoken:
        return pcm
    speech_power = sum(sample * sample for sample in spoken) / len(spoken)
    noise_std = math.sqrt(speech_power / 10 ** (snr_db / 10))
    generator = random.Random(seed)
    mixed = array.array(
        "h",
        (
            max(
                -INT16_MAX - 1,
                min(INT16_MAX, round(sample + generator.gauss(0, noise_std))),
            )
            for sample in samples
        ),
    )
    if sys.byteorder == "big":
        mixed.byteswap()
    return mixed.tobytes()


def write_wav(path: Path, pcm: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as file:
        file.setnchannels(CHANNELS)
        file.setsampwidth(SAMPLE_WIDTH)
        file.setframerate(SAMPLE_RATE)
        file.writeframes(pcm)


def read_pcm(path: Path) -> bytes:
    with wave.open(str(path), "rb") as file:
        return file.readframes(file.getnframes())


def _windows_path(path: Path) -> str:
    if not shutil.which("wslpath"):
        return str(path)
    result = subprocess.run(
        ["wslpath", "-w", str(path)], capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def speak(segments: Sequence[str], work_dir: Path) -> list[bytes]:
    """Each segment as raw PCM, with speakers taking turns."""
    paths = [work_dir / f"{index}.wav" for index in range(len(segments))]
    jobs = [
        {
            "voice": VOICES[index % len(VOICES)],
            "path": _windows_path(path),
            "text": text,
        }
        for index, (path, text) in enumerate(zip(paths, segments, strict=True))
    ]
    job_path = work_dir / "jobs.json"
    job_path.write_text(json.dumps(jobs), encoding="utf-8")
    script_path = work_dir / "speak.ps1"
    script_path.write_text(_SPEAK_SCRIPT, encoding="utf-8")
    subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            _windows_path(script_path),
            _windows_path(job_path),
        ],
        check=True,
    )
    return [read_pcm(path) for path in paths]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="+", help="only these dataset names")
    parser.add_argument("--dir", type=Path, default=GROUND_TRUTH_DIR)
    parser.add_argument("--audio-dir", type=Path, default=AUDIO_DIR)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    for path in sorted(args.dir.glob("*.json")):
        if args.only and path.stem not in args.only:
            continue
        dataset = load_dataset(path)
        args.audio_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.audio_dir) as work_dir:
            pcm = join_with_gaps(speak(dataset.segments, Path(work_dir)))
        folder = args.audio_dir / path.stem
        write_wav(folder / "tts.wav", pcm)
        seed = zlib.crc32(path.stem.encode())
        write_wav(folder / "tts_noisy.wav", add_noise(pcm, NOISE_SNR_DB, seed))
        seconds = len(pcm) / (SAMPLE_RATE * SAMPLE_WIDTH)
        logger.info("%s: %.0f s of audio in %s", path.stem, seconds, folder)


if __name__ == "__main__":
    main()
