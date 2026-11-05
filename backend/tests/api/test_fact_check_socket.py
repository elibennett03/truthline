import asyncio
import time
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tests.fakes import FakeDetector, FakeRetriever, FakeTranscriber, FakeVerifier
from truthline_backend.api.app import app, get_pipeline_factory
from truthline_backend.pipeline.orchestrator import FactCheckPipeline

STOP = '{"type": "stop"}'


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def use_pipelines(factory: Callable[[], FactCheckPipeline]) -> None:
    app.dependency_overrides[get_pipeline_factory] = lambda: factory


def fake_pipelines(
    retriever: FakeRetriever | None = None,
) -> Callable[[], FactCheckPipeline]:
    """Pipelines whose transcriber turns each audio frame into a segment of its text."""

    def factory() -> FactCheckPipeline:
        return FactCheckPipeline(
            transcriber=FakeTranscriber(),
            detector=FakeDetector(),
            retriever=retriever or FakeRetriever(),
            verifier=FakeVerifier(),
        )

    return factory


def receive_until_closed(websocket) -> tuple[list[dict], int]:
    messages = []
    while True:
        try:
            messages.append(websocket.receive_json())
        except WebSocketDisconnect as closed:
            return messages, closed.code


def test_streams_the_transcript_claims_and_verdicts_then_closes(client: TestClient):
    use_pipelines(fake_pipelines())

    with client.websocket_connect("/ws/fact-check") as websocket:
        websocket.send_bytes(b"The Eiffel Tower is in Berlin.")
        websocket.send_text(STOP)
        messages, code = receive_until_closed(websocket)

    assert [m["type"] for m in messages] == [
        "transcriptSegment",
        "claimDetected",
        "claimVerified",
    ]
    segment, detected, verified = messages
    assert segment["segment"]["text"] == "The Eiffel Tower is in Berlin."
    assert detected["status"] == "checking"
    assert verified["status"] == "verified"
    assert verified["result"]["claimId"] == detected["claim"]["id"]
    assert verified["result"]["verdict"] == "false"
    assert set(verified["timings"]) == {
        "transcriptionMs",
        "detectionMs",
        "retrievalMs",
        "verificationMs",
        "totalMs",
    }
    assert code == 1000


def test_audio_frames_reach_the_transcriber_in_order(client: TestClient):
    use_pipelines(fake_pipelines())

    with client.websocket_connect("/ws/fact-check") as websocket:
        websocket.send_bytes(b"How are you?")
        websocket.send_bytes(b"Good, you?")
        websocket.send_text(STOP)
        messages, code = receive_until_closed(websocket)

    assert [m["segment"]["text"] for m in messages] == ["How are you?", "Good, you?"]
    assert code == 1000


def test_ignores_unexpected_text_frames_and_audio_after_stop(client: TestClient):
    use_pipelines(fake_pipelines())

    with client.websocket_connect("/ws/fact-check") as websocket:
        websocket.send_text('{"type": "hello"}')
        websocket.send_text("not json")
        websocket.send_bytes(b"How are you?")
        websocket.send_text(STOP)
        websocket.send_bytes(b"Too late?")
        messages, code = receive_until_closed(websocket)

    assert [m["segment"]["text"] for m in messages] == ["How are you?"]
    assert code == 1000


def test_typed_text_is_checked_like_a_transcribed_sentence(client: TestClient):
    use_pipelines(fake_pipelines())

    with client.websocket_connect("/ws/fact-check") as websocket:
        websocket.send_text('{"type": "text", "text": " Mars has two moons. "}')
        websocket.send_text(STOP)
        messages, code = receive_until_closed(websocket)

    assert [m["type"] for m in messages] == [
        "transcriptSegment",
        "claimDetected",
        "claimVerified",
    ]
    assert messages[0]["segment"]["text"] == "Mars has two moons."
    assert messages[1]["claim"]["text"] == "Mars has two moons."
    assert code == 1000


def test_ignores_blank_typed_text_and_typed_text_after_stop(client: TestClient):
    use_pipelines(fake_pipelines())

    with client.websocket_connect("/ws/fact-check") as websocket:
        websocket.send_text('{"type": "text", "text": "   "}')
        websocket.send_bytes(b"How are you?")
        websocket.send_text(STOP)
        websocket.send_text('{"type": "text", "text": "Too late."}')
        messages, code = receive_until_closed(websocket)

    assert [m["segment"]["text"] for m in messages] == ["How are you?"]
    assert code == 1000


def test_a_pipeline_that_cannot_start_sends_a_fatal_error_and_closes(
    client: TestClient,
):
    def broken() -> FactCheckPipeline:
        raise RuntimeError("TAVILY_API_KEY is not set (see backend/.env).")

    use_pipelines(broken)

    with client.websocket_connect("/ws/fact-check") as websocket:
        messages, code = receive_until_closed(websocket)

    assert messages == [
        {
            "type": "error",
            "message": "The backend couldn't start: "
            "TAVILY_API_KEY is not set (see backend/.env).",
            "fatal": True,
        }
    ]
    assert code == 1011


def test_disconnecting_cancels_checks_in_flight(client: TestClient):
    retriever = FakeRetriever(gates={"Mars has two moons.": asyncio.Event()})
    use_pipelines(fake_pipelines(retriever))

    with client.websocket_connect("/ws/fact-check") as websocket:
        websocket.send_bytes(b"Mars has two moons.")
        assert websocket.receive_json()["type"] == "transcriptSegment"
        assert websocket.receive_json()["type"] == "claimDetected"
    # Leaving the block disconnects. The app runs in another thread, so give
    # the cancellation a moment to get through.
    deadline = time.monotonic() + 5
    while not retriever.cancelled and time.monotonic() < deadline:
        time.sleep(0.01)

    assert retriever.cancelled == ["Mars has two moons."]
