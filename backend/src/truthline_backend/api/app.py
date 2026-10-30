"""FastAPI entry point."""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, WebSocket

from truthline_backend.api.fact_check_socket import run_fact_check_session
from truthline_backend.pipeline.factory import create_pipeline
from truthline_backend.pipeline.orchestrator import FactCheckPipeline

PipelineFactory = Callable[[], FactCheckPipeline]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    _show_pipeline_logs()
    yield


app = FastAPI(title="Truthline backend", lifespan=lifespan)


def get_pipeline_factory() -> PipelineFactory:
    """How each session's pipeline is built. Tests override this with fakes."""
    return create_pipeline


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness check for the app and for deployment."""
    return {"status": "ok"}


@app.websocket("/ws/fact-check")
async def fact_check(
    websocket: WebSocket,
    pipeline_factory: Annotated[PipelineFactory, Depends(get_pipeline_factory)],
) -> None:
    """Fact-check live audio (protocol in `api/fact_check_socket.py`)."""
    await run_fact_check_session(websocket, pipeline_factory)


def _show_pipeline_logs() -> None:
    """Print the backend's INFO logs (such as stage timings) next to uvicorn's."""
    logger = logging.getLogger("truthline_backend")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
