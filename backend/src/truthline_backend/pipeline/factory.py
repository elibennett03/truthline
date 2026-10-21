"""Builds the pipeline from each stage's priority-1 option (AGENTS.md 2.1)."""

from functools import lru_cache

import httpx
from groq import AsyncGroq
from pydantic import SecretStr

from truthline_backend.config import Settings, get_settings
from truthline_backend.pipeline.groq_llm import GroqJsonLlm
from truthline_backend.pipeline.groq_whisper_transcriber import (
    GroqWhisperTranscriber,
)
from truthline_backend.pipeline.llm_claim_detector import LlmClaimDetector
from truthline_backend.pipeline.llm_claim_verifier import LlmClaimVerifier
from truthline_backend.pipeline.orchestrator import FactCheckPipeline
from truthline_backend.pipeline.tavily_evidence_retriever import (
    TavilyEvidenceRetriever,
)


def create_pipeline(settings: Settings | None = None) -> FactCheckPipeline:
    """A new pipeline for one conversation, with every stage's priority 1.

    The API clients (and so their connection pools) are shared by all the
    pipelines, like the rate limiters. Raises `RuntimeError` if an API key
    is missing.
    """
    if settings is None:
        settings = get_settings()
    groq_client = _groq_client(_required(settings.groq_api_key, "GROQ_API_KEY"))
    tavily_key = _required(settings.tavily_api_key, "TAVILY_API_KEY")
    llm = GroqJsonLlm(client=groq_client)
    return FactCheckPipeline(
        transcriber=GroqWhisperTranscriber(client=groq_client),
        detector=LlmClaimDetector(llm),
        retriever=TavilyEvidenceRetriever(client=_http_client(), api_key=tavily_key),
        verifier=LlmClaimVerifier(llm),
    )


def _required(secret: SecretStr | None, name: str) -> str:
    if secret is None:
        raise RuntimeError(f"{name} is not set (see backend/.env).")
    return secret.get_secret_value()


@lru_cache
def _groq_client(api_key: str) -> AsyncGroq:
    return AsyncGroq(api_key=api_key)


@lru_cache
def _http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient()
