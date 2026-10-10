import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace

from truthline_backend.pipeline.groq_whisper_transcriber import (
    GroqWhisperTranscriber,
)
from truthline_backend.pipeline.models import TranscriptSegment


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


async def chunks(*items: bytes) -> AsyncIterator[bytes]:
    for item in items:
        yield item


def transcribe_all(
    transcriber: GroqWhisperTranscriber, *items: bytes
) -> list[TranscriptSegment]:
    async def collect() -> list[TranscriptSegment]:
        return [s async for s in transcriber.transcribe(chunks(*items))]

    return asyncio.run(collect())


def test_yields_one_segment_per_chunk_in_order():
    client = fake_client(["The Eiffel Tower is in Paris.", "It opened in 1889."])

    segments = transcribe_all(GroqWhisperTranscriber(client=client), b"a", b"b")

    assert [s.text for s in segments] == [
        "The Eiffel Tower is in Paris.",
        "It opened in 1889.",
    ]
    assert len({s.id for s in segments}) == 2


def test_skips_chunks_with_no_speech():
    client = fake_client(["  ", "Hello there."])

    segments = transcribe_all(GroqWhisperTranscriber(client=client), b"a", b"b")

    assert [s.text for s in segments] == ["Hello there."]


def test_sends_each_chunk_as_a_file_to_whisper_large_v3():
    client = fake_client(["One.", "Two."])

    transcribe_all(GroqWhisperTranscriber(client=client), b"first", b"second")

    calls = client.audio.transcriptions.calls
    assert [c["file"] for c in calls] == [
        ("chunk.wav", b"first"),
        ("chunk.wav", b"second"),
    ]
    assert all(c["model"] == "whisper-large-v3" for c in calls)
    assert all(c["language"] == "en" for c in calls)


def test_omits_language_when_none_so_whisper_auto_detects():
    client = fake_client(["Hola."])

    transcribe_all(GroqWhisperTranscriber(client=client, language=None), b"a")

    assert "language" not in client.audio.transcriptions.calls[0]


def test_segments_are_contiguous_utc_time_ranges():
    client = fake_client(["One.", "Two."])

    first, second = transcribe_all(GroqWhisperTranscriber(client=client), b"a", b"b")

    assert first.start_time.utcoffset().total_seconds() == 0
    assert first.start_time <= first.end_time
    assert second.start_time == first.end_time
    assert second.start_time <= second.end_time
