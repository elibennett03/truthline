import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta
from types import SimpleNamespace

import pytest

from truthline_backend.pipeline import groq_whisper_transcriber
from truthline_backend.pipeline.groq_whisper_transcriber import (
    GroqWhisperTranscriber,
)
from truthline_backend.pipeline.models import TranscriptSegment
from truthline_backend.pipeline.pause_chunker import SpeechChunk
from truthline_backend.rate_limit import RateLimitExceeded, TokenBucketRateLimiter


class FakeTranscriptions:
    """Stands in for `AsyncGroq().audio.transcriptions`. No network calls."""

    def __init__(self, texts: list[str]) -> None:
        self._texts = iter(texts)
        self.calls: list[dict] = []

    async def create(self, **kwargs) -> SimpleNamespace:
        self.calls.append(kwargs)
        return SimpleNamespace(text=next(self._texts))


def fake_client(texts: list[str]) -> SimpleNamespace:
    return SimpleNamespace(
        audio=SimpleNamespace(transcriptions=FakeTranscriptions(texts))
    )


class RecordingLimiter:
    """Counts `acquire` calls, or raises like a used-up quota would."""

    def __init__(self, raise_on_call: int | None = None) -> None:
        self.acquired = 0
        self._raise_on_call = raise_on_call

    async def acquire(self) -> None:
        self.acquired += 1
        if self.acquired == self._raise_on_call:
            raise RateLimitExceeded("quota used up")


class FakeChunker:
    """Turns each piece of audio into one chunk, one second long, back to back."""

    async def chunks(self, audio: AsyncIterator[bytes]) -> AsyncIterator[SpeechChunk]:
        index = 0
        async for data in audio:
            yield SpeechChunk(pcm=data, start_seconds=index, end_seconds=index + 1)
            index += 1


def transcriber(client: SimpleNamespace, **kwargs) -> GroqWhisperTranscriber:
    # A limiter per test, so tests don't share the process-wide one.
    kwargs.setdefault("rate_limiter", RecordingLimiter())
    kwargs.setdefault("chunker_factory", FakeChunker)
    return GroqWhisperTranscriber(client=client, **kwargs)


async def pieces(*items: bytes) -> AsyncIterator[bytes]:
    for item in items:
        yield item


def transcribe_all(
    transcriber: GroqWhisperTranscriber, *items: bytes
) -> list[TranscriptSegment]:
    async def collect() -> list[TranscriptSegment]:
        return [s async for s in transcriber.transcribe(pieces(*items))]

    return asyncio.run(collect())


def test_yields_one_segment_per_chunk_in_order():
    client = fake_client(["The Eiffel Tower is in Paris.", "It opened in 1889."])

    segments = transcribe_all(transcriber(client), b"a", b"b")

    assert [s.text for s in segments] == [
        "The Eiffel Tower is in Paris.",
        "It opened in 1889.",
    ]
    assert len({s.id for s in segments}) == 2


def test_skips_chunks_with_no_speech():
    client = fake_client(["  ", "Hello there."])

    segments = transcribe_all(transcriber(client), b"a", b"b")

    assert [s.text for s in segments] == ["Hello there."]


def test_sends_each_chunk_as_a_wav_file_to_whisper_large_v3():
    client = fake_client(["One.", "Two."])

    transcribe_all(transcriber(client), b"first", b"second")

    calls = client.audio.transcriptions.calls
    assert [c["file"] for c in calls] == [
        ("chunk.wav", SpeechChunk(b"first", 0, 1).to_wav()),
        ("chunk.wav", SpeechChunk(b"second", 1, 2).to_wav()),
    ]
    assert all(c["model"] == "whisper-large-v3" for c in calls)
    assert all(c["language"] == "en" for c in calls)


def test_omits_language_when_none_so_whisper_auto_detects():
    client = fake_client(["Hola."])

    transcribe_all(transcriber(client, language=None), b"a")

    assert "language" not in client.audio.transcriptions.calls[0]


def test_segment_times_follow_the_chunks_position_in_the_audio():
    client = fake_client(["One.", "Two."])

    first, second = transcribe_all(transcriber(client), b"a", b"b")

    assert first.start_time.utcoffset() == timedelta(0)
    assert first.end_time - first.start_time == timedelta(seconds=1)
    assert second.start_time == first.end_time


def test_the_shared_limiter_refills_continuously_like_groq():
    assert isinstance(groq_whisper_transcriber._shared_limiter, TokenBucketRateLimiter)


def test_acquires_the_rate_limiter_before_every_request():
    client = fake_client(["One.", "", "Three."])
    limiter = RecordingLimiter()

    transcribe_all(transcriber(client, rate_limiter=limiter), b"a", b"b", b"c")

    assert limiter.acquired == 3
    assert len(client.audio.transcriptions.calls) == 3


def test_used_up_quota_stops_the_stream_instead_of_dropping_audio():
    client = fake_client(["One.", "Two."])
    limiter = RecordingLimiter(raise_on_call=2)

    with pytest.raises(RateLimitExceeded):
        transcribe_all(transcriber(client, rate_limiter=limiter), b"a", b"b")
    assert len(client.audio.transcriptions.calls) == 1


def test_sends_the_previous_transcript_as_the_whisper_prompt():
    client = fake_client(
        ["The Eiffel Tower is in Berlin.", "It opened in 1889.", "No."]
    )

    transcribe_all(transcriber(client), b"a", b"b", b"c")

    calls = client.audio.transcriptions.calls
    assert "prompt" not in calls[0]
    assert calls[1]["prompt"] == "The Eiffel Tower is in Berlin."
    assert calls[2]["prompt"] == "The Eiffel Tower is in Berlin. It opened in 1889."


def test_chunks_with_no_speech_do_not_change_the_prompt():
    client = fake_client(["Hello there.", "", "Again."])

    transcribe_all(transcriber(client), b"a", b"b", b"c")

    assert client.audio.transcriptions.calls[2]["prompt"] == "Hello there."


def test_prompt_keeps_only_the_last_whole_words_within_the_limit():
    client = fake_client(["The Eiffel Tower is in Berlin.", "Next."])

    transcribe_all(transcriber(client, context_chars=12), b"a", b"b")

    assert client.audio.transcriptions.calls[1]["prompt"] == "in Berlin."


def test_context_chars_zero_turns_the_prompt_off():
    client = fake_client(["The Eiffel Tower is in Berlin.", "Two."])

    transcribe_all(transcriber(client, context_chars=0), b"a", b"b")

    assert all("prompt" not in c for c in client.audio.transcriptions.calls)


def test_transcription_time_includes_waiting_for_the_rate_limiter():
    class SlowLimiter(RecordingLimiter):
        async def acquire(self) -> None:
            await asyncio.sleep(0.05)

    client = fake_client(["Hello there."])

    [segment] = transcribe_all(transcriber(client, rate_limiter=SlowLimiter()), b"a")

    assert segment.transcription_ms >= 50
