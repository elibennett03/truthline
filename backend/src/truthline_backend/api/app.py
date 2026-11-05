"""FastAPI entry point."""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from functools import cache
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, WebSocket

from truthline_backend.api.fact_check_socket import run_fact_check_session
from truthline_backend.pipeline.factory import create_pipeline
from truthline_backend.pipeline.models import LinkText, LinkTextRequest
from truthline_backend.pipeline.orchestrator import FactCheckPipeline
from truthline_backend.pipeline.tavily_link_reader import LinkError, TavilyLinkReader

PipelineFactory = Callable[[], FactCheckPipeline]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    _show_pipeline_logs()
    yield


app = FastAPI(title="Truthline backend", lifespan=lifespan)


def get_pipeline_factory() -> PipelineFactory:
    """How each session's pipeline is built. Tests override this with fakes."""
    return create_pipeline


@cache
def _link_reader() -> TavilyLinkReader:
    return TavilyLinkReader()


def get_link_reader_factory() -> Callable[[], TavilyLinkReader]:
    """How the link reader is built. Tests override this with a fake."""
    return _link_reader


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


@app.post("/link-text")
async def link_text(
    request: LinkTextRequest,
    reader_factory: Annotated[
        Callable[[], TavilyLinkReader], Depends(get_link_reader_factory)
    ],
) -> LinkText:
    """The text behind a web page or YouTube link, for the app to check.

    The app then sends it through the usual text path, so a link is only one
    more way of getting text (AGENTS.md 4.2). 502 if it can't be read, with
    the reason for the user in `detail`.
    """
    try:
        return await reader_factory().read(str(request.url))
    except LinkError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


def _show_pipeline_logs() -> None:
    """Print the backend's INFO logs (such as stage timings) next to uvicorn's."""
    logger = logging.getLogger("truthline_backend")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
