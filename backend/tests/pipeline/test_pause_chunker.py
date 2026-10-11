import asyncio
import io
import wave
from collections.abc import AsyncIterator

import pytest

from truthline_backend.pipeline.pause_chunker import (
    FRAME_BYTES,
    FRAME_MS,
    PauseChunker,
    SpeechChunk,
)


def speech(ms: int) -> bytes:
    return b"\x01" * (FRAME_BYTES * ms // FRAME_MS)


def silence(ms: int) -> bytes:
    return b"\x00" * (FRAME_BYTES * ms // FRAME_MS)


def fake_chunker(**kwargs) -> PauseChunker:
    # Any non-zero byte counts as speech, so tests don't depend on the real VAD.
    return PauseChunker(is_speech=lambda frame: frame[0] != 0, **kwargs)


def chunk_all(chunker: PauseChunker, audio: bytes) -> list[SpeechChunk]:
    return chunker.feed(audio) + chunker.flush()


def test_silence_produces_no_chunks():
    assert chunk_all(fake_chunker(), silence(3000)) == []


def test_one_utterance_followed_by_a_pause_is_one_chunk():
    chunker = fake_chunker()

    chunks = chunker.feed(speech(900) + silence(600))

    assert len(chunks) == 1
    assert chunks[0].start_seconds == 0
    # Ends once 500 ms of silence is seen, which rounds down to 16 frames.
    assert chunks[0].end_seconds == pytest.approx(0.9 + 16 * FRAME_MS / 1000)


def test_a_pause_splits_utterances_but_a_short_gap_does_not():
    split = chunk_all(fake_chunker(), speech(900) + silence(600) + speech(900))
    joined = chunk_all(fake_chunker(), speech(900) + silence(210) + speech(900))

    assert len(split) == 2
    assert len(joined) == 1


def test_keeps_some_audio_from_before_speech_so_the_first_word_is_not_clipped():
    chunks = chunk_all(fake_chunker(), silence(990) + speech(600))

    assert 0.99 - 0.3 <= chunks[0].start_seconds < 0.99


def test_long_speech_is_cut_at_the_max_length_and_carries_on():
    chunks = chunk_all(fake_chunker(), speech(12_000))

    assert [c.end_seconds - c.start_seconds for c in chunks] == pytest.approx(
        [9.99, 2.01]
    )
    assert chunks[1].start_seconds == chunks[0].end_seconds


def test_drops_short_noises():
    assert chunk_all(fake_chunker(), silence(300) + speech(210) + silence(900)) == []


def test_stream_ending_mid_speech_still_returns_the_chunk():
    chunker = fake_chunker()

    assert chunker.feed(speech(900)) == []
    assert len(chunker.flush()) == 1


def test_any_piece_size_gives_the_same_chunks():
    audio = speech(900) + silence(600) + speech(900)
    whole = chunk_all(fake_chunker(), audio)

    chunker = fake_chunker()
    pieces = []
    for i in range(0, len(audio), 777):
        pieces += chunker.feed(audio[i : i + 777])
    pieces += chunker.flush()

    assert pieces == whole


def test_async_stream_matches_feeding_directly():
    audio = speech(900) + silence(600) + speech(900)

    async def stream() -> AsyncIterator[bytes]:
        for i in range(0, len(audio), 3200):
            yield audio[i : i + 3200]

    async def collect() -> list[SpeechChunk]:
        return [c async for c in fake_chunker().chunks(stream())]

    assert asyncio.run(collect()) == chunk_all(fake_chunker(), audio)


def test_chunk_converts_to_a_16_khz_mono_wav_file():
    chunk = SpeechChunk(pcm=speech(300), start_seconds=0, end_seconds=0.3)

    with wave.open(io.BytesIO(chunk.to_wav())) as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (
            16_000,
            1,
            2,
        )
        assert wav.readframes(wav.getnframes()) == chunk.pcm


def test_real_vad_finds_no_speech_in_silence():
    assert chunk_all(PauseChunker(), silence(3000)) == []
