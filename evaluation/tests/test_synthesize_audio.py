import array
import math

from synthesize_audio import add_noise, join_with_gaps, read_pcm, write_wav
from truthline_backend.pipeline.pause_chunker import SAMPLE_RATE, SAMPLE_WIDTH


def tone(samples: int = 16_000) -> bytes:
    return array.array(
        "h", (round(8000 * math.sin(i / 10)) for i in range(samples))
    ).tobytes()


def power(pcm: bytes) -> float:
    samples = array.array("h")
    samples.frombytes(pcm)
    return sum(s * s for s in samples) / len(samples)


def test_gaps_are_silent_and_the_right_length() -> None:
    joined = join_with_gaps([b"\x01\x00", b"\x02\x00"], gap_ms=100)

    gap_bytes = SAMPLE_RATE // 10 * SAMPLE_WIDTH
    assert len(joined) == 4 + gap_bytes
    assert joined[2:-2] == bytes(gap_bytes)


def test_noise_is_at_the_requested_level() -> None:
    clean = tone()
    noisy = add_noise(clean, snr_db=10, seed=1)

    clean_samples = array.array("h")
    clean_samples.frombytes(clean)
    noisy_samples = array.array("h")
    noisy_samples.frombytes(noisy)
    noise_power = sum(
        (n - c) ** 2 for n, c in zip(noisy_samples, clean_samples, strict=True)
    ) / len(clean_samples)

    measured = 10 * math.log10(power(clean) / noise_power)
    assert abs(measured - 10) < 0.5


def test_noise_is_repeatable_for_a_seed() -> None:
    clean = tone(1000)

    assert add_noise(clean, 10, 7) == add_noise(clean, 10, 7)
    assert add_noise(clean, 10, 7) != add_noise(clean, 10, 8)


def test_noise_keeps_loud_samples_in_range() -> None:
    loud = array.array("h", [32767, -32768] * 100).tobytes()

    assert len(add_noise(loud, 0, 1)) == len(loud)


def test_silence_stays_silent() -> None:
    assert add_noise(bytes(100), 10, 1) == bytes(100)


def test_wav_round_trip(tmp_path) -> None:
    path = tmp_path / "folder" / "a.wav"

    write_wav(path, tone(100))

    assert read_pcm(path) == tone(100)
