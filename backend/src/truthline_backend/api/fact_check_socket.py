"""The fact-checking WebSocket session: live audio in, claim updates out.

Protocol (AGENTS.md section 2.1):
- The app sends the mic audio as binary frames: raw PCM, 16 kHz, mono,
  16-bit little-endian, in pieces of any size.
- The app may also send the text frame `{"type": "text", "text": "..."}`
  with a sentence the user typed. It is checked like a transcribed segment.
- When the user stops listening, the app sends the text frame
  `{"type": "stop"}`. The backend finishes transcribing and checking what it
  already has.
- The backend sends each `StreamMessage` as a JSON text frame, then closes
  the connection with code 1000 once every claim found has its verdict.
- If the app disconnects first, all the work still in flight is cancelled.
"""

import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime

from fastapi import WebSocket
from pydantic import ValidationError

from truthline_backend.pipeline.models import (
    ErrorMessage,
    StopMessage,
    StreamMessage,
    TextMessage,
    TranscriptSegment,
)
from truthline_backend.pipeline.orchestrator import FactCheckPipeline

logger = logging.getLogger(__name__)

NORMAL_CLOSURE = 1000
INTERNAL_ERROR = 1011


async def run_fact_check_session(
    websocket: WebSocket, pipeline_factory: Callable[[], FactCheckPipeline]
) -> None:
    """Run one fact-checking session over `websocket`, as described above."""
    await websocket.accept()
    try:
        pipeline = pipeline_factory()
    except Exception as error:  # For example a missing API key.
        logger.exception("Couldn't build the pipeline")
        await _send(
            websocket,
            ErrorMessage(message=f"The backend couldn't start: {error}", fatal=True),
        )
        await _close(websocket, INTERNAL_ERROR)
        return

    audio: asyncio.Queue[bytes | None] = asyncio.Queue()
    typed: asyncio.Queue[TranscriptSegment | None] = asyncio.Queue()
    receiver = asyncio.create_task(_receive_audio(websocket, audio, typed))
    sender = asyncio.create_task(_send_messages(websocket, pipeline, audio, typed))
    try:
        await asyncio.wait({receiver, sender}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        # The receiver only finishes when the app disconnects, so this cancels
        # the pipeline if the session isn't over yet.
        receiver.cancel()
        sender.cancel()
        await asyncio.wait({receiver, sender})

    if not receiver.cancelled() and (error := receiver.exception()):
        logger.warning("Receiving from the app failed", exc_info=error)
    if sender.cancelled():
        logger.info("The app disconnected before the session finished")
        return
    if error := sender.exception():
        logger.error("The fact-checking session failed", exc_info=error)
        with contextlib.suppress(Exception):
            await _send(
                websocket,
                ErrorMessage(
                    message="The backend hit an unexpected error.", fatal=True
                ),
            )
        await _close(websocket, INTERNAL_ERROR)
        return
    await _close(websocket, NORMAL_CLOSURE)


async def _receive_audio(
    websocket: WebSocket,
    audio: asyncio.Queue[bytes | None],
    typed: asyncio.Queue[TranscriptSegment | None],
) -> None:
    """Queue the app's audio and typed sentences until it disconnects.

    A stop message ends both.
    """
    stopped = False
    while True:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            return
        if (data := message.get("bytes")) is not None:
            if not stopped:
                audio.put_nowait(data)
        elif (text := message.get("text")) is not None:
            if _is_stop(text):
                if not stopped:
                    audio.put_nowait(None)
                    typed.put_nowait(None)
                stopped = True
            elif (segment := _typed_segment(text)) is not None:
                if not stopped:
                    typed.put_nowait(segment)
            else:
                logger.warning("Ignored an unexpected text frame: %.100s", text)


def _is_stop(text: str) -> bool:
    try:
        StopMessage.model_validate_json(text)
    except ValidationError:
        return False
    return True


def _typed_segment(text: str) -> TranscriptSegment | None:
    """The segment for a typed-text message, or None if `text` isn't one."""
    try:
        message = TextMessage.model_validate_json(text)
    except ValidationError:
        return None
    if not message.text.strip():
        return None
    now = datetime.now(UTC)
    return TranscriptSegment(
        id=str(uuid.uuid4()), text=message.text.strip(), start_time=now, end_time=now
    )


async def _queue_stream[T](queue: asyncio.Queue[T | None]) -> AsyncIterator[T]:
    while (item := await queue.get()) is not None:
        yield item


async def _send_messages(
    websocket: WebSocket,
    pipeline: FactCheckPipeline,
    audio: asyncio.Queue[bytes | None],
    typed: asyncio.Queue[TranscriptSegment | None],
) -> None:
    messages = pipeline.run_audio(_queue_stream(audio), _queue_stream(typed))
    # aclosing, so cancelling this task also cancels the pipeline's work.
    async with contextlib.aclosing(messages) as stream:
        async for message in stream:
            await _send(websocket, message)


async def _send(websocket: WebSocket, message: StreamMessage) -> None:
    await websocket.send_text(message.model_dump_json(by_alias=True))


async def _close(websocket: WebSocket, code: int) -> None:
    # The app may already have gone, in which case there's nothing to close.
    with contextlib.suppress(Exception):
        await websocket.close(code=code)
