"""Cuts a live audio stream into speech chunks at natural pauses.

Fixed-length chunks split words and claims in half. Cutting where the speaker
pauses keeps sentences whole, and silence is never sent for transcription.
"""

import io
import wave
from collections import deque
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass

import webrtcvad

# The audio format the app streams to the backend: raw PCM, 16 kHz, mono,
# 16-bit signed little-endian. Whisper works at 16 kHz anyway.
SAMPLE_RATE = 16_000
SAMPLE_WIDTH = 2
CHANNELS = 1

# webrtcvad classifies 10, 20 or 30 ms frames.
FRAME_MS = 30
FRAME_BYTES = SAMPLE_RATE * FRAME_MS // 1000 * SAMPLE_WIDTH


@dataclass(frozen=True)
class SpeechChunk:
    """A stretch of speech, with its position in the stream in seconds."""

    pcm: bytes
    start_seconds: float
    end_seconds: float

    def to_wav(self) -> bytes:
        """Wrap the PCM in a WAV header, as a self-contained audio file."""
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(CHANNELS)
            wav.setsampwidth(SAMPLE_WIDTH)
            wav.setframerate(SAMPLE_RATE)
            wav.writeframes(self.pcm)
        return buffer.getvalue()


class PauseChunker:
    """Groups audio frames into chunks that end where the speaker pauses.

    A chunk starts once most of the last `pre_roll_ms` is speech (that audio
    is kept, so the first word isn't clipped). It ends after `min_pause_ms`
    of silence, or at `max_chunk_ms` if nobody pauses, in which case the next
    chunk carries straight on. Chunks with less than `min_speech_ms` of
    speech (coughs, clicks) are dropped.

    `aggressiveness` is webrtcvad's 0-3 strictness about what counts as
    speech. 3 is the default because on a real recording lower settings
    missed the short gaps between sentences and fell back to 10 s cuts.

    One instance per audio stream, because it keeps state between calls.
    """

    def __init__(
        self,
        min_pause_ms: int = 500,
        max_chunk_ms: int = 10_000,
        pre_roll_ms: int = 300,
        min_speech_ms: int = 250,
        start_ratio: float = 0.6,
        aggressiveness: int = 3,
        is_speech: Callable[[bytes], bool] | None = None,
    ) -> None:
        if is_speech is None:
            vad = webrtcvad.Vad(aggressiveness)

            def is_speech(frame: bytes) -> bool:
                return vad.is_speech(frame, SAMPLE_RATE)

        self._is_speech = is_speech
        self._pause_frames = min_pause_ms // FRAME_MS
        self._max_frames = max_chunk_ms // FRAME_MS
        self._min_speech_frames = min_speech_ms // FRAME_MS
        self._ring: deque[tuple[bytes, bool]] = deque(maxlen=pre_roll_ms // FRAME_MS)
        self._start_voiced = start_ratio * self._ring.maxlen

        self._buffer = bytearray()
        self._frame_index = 0
        self._in_speech = False
        self._frames: list[bytes] = []
        self._start_frame = 0
        self._voiced = 0
        self._silent_run = 0

    async def chunks(self, audio: AsyncIterator[bytes]) -> AsyncIterator[SpeechChunk]:
        """Yield speech chunks from a stream of raw PCM pieces of any size."""
        async for data in audio:
            for chunk in self.feed(data):
                yield chunk
        for chunk in self.flush():
            yield chunk

    def feed(self, data: bytes) -> list[SpeechChunk]:
        """Add raw PCM and return any chunks that finished."""
        self._buffer.extend(data)
        finished = []
        while len(self._buffer) >= FRAME_BYTES:
            frame = bytes(self._buffer[:FRAME_BYTES])
            del self._buffer[:FRAME_BYTES]
            chunk = self._process(frame)
            if chunk is not None:
                finished.append(chunk)
        return finished

    def flush(self) -> list[SpeechChunk]:
        """End the stream, returning the chunk in progress if it has speech."""
        chunk = self._finish() if self._in_speech else None
        return [chunk] if chunk is not None else []

    def _process(self, frame: bytes) -> SpeechChunk | None:
        voiced = self._is_speech(frame)
        index = self._frame_index
        self._frame_index += 1

        if not self._in_speech:
            self._ring.append((frame, voiced))
            if sum(v for _, v in self._ring) >= self._start_voiced:
                self._begin(index - len(self._ring) + 1)
                self._frames = [f for f, _ in self._ring]
                self._voiced = sum(v for _, v in self._ring)
                self._ring.clear()
            return None

        self._frames.append(frame)
        self._voiced += voiced
        self._silent_run = 0 if voiced else self._silent_run + 1
        if self._silent_run >= self._pause_frames:
            return self._finish()
        if len(self._frames) >= self._max_frames:
            chunk = self._finish()
            # No pause yet, so the speaker is mid-sentence: carry straight on.
            self._begin(index + 1)
            return chunk
        return None

    def _begin(self, start_frame: int) -> None:
        self._in_speech = True
        self._frames = []
        self._start_frame = start_frame
        self._voiced = 0
        self._silent_run = 0

    def _finish(self) -> SpeechChunk | None:
        self._in_speech = False
        if self._voiced < self._min_speech_frames:
            return None
        return SpeechChunk(
            pcm=b"".join(self._frames),
            start_seconds=self._start_frame * FRAME_MS / 1000,
            end_seconds=(self._start_frame + len(self._frames)) * FRAME_MS / 1000,
        )
