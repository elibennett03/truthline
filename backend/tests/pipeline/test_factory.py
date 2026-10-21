import pytest

from truthline_backend.config import Settings
from truthline_backend.pipeline.factory import create_pipeline
from truthline_backend.pipeline.groq_whisper_transcriber import (
    GroqWhisperTranscriber,
)
from truthline_backend.pipeline.llm_claim_detector import LlmClaimDetector
from truthline_backend.pipeline.llm_claim_verifier import LlmClaimVerifier
from truthline_backend.pipeline.tavily_evidence_retriever import (
    TavilyEvidenceRetriever,
)


def settings(**keys: str | None) -> Settings:
    keys = {"groq_api_key": "gsk-test", "tavily_api_key": "tvly-test", **keys}
    return Settings(_env_file=None, **keys)


def test_builds_the_priority_1_option_for_every_stage():
    pipeline = create_pipeline(settings())

    # Reaches into the pipeline, since checking the wiring is the point here.
    assert isinstance(pipeline._transcriber, GroqWhisperTranscriber)
    assert isinstance(pipeline._detector, LlmClaimDetector)
    assert isinstance(pipeline._retriever, TavilyEvidenceRetriever)
    assert isinstance(pipeline._verifier, LlmClaimVerifier)


def test_each_pipeline_gets_its_own_claim_detector():
    first, second = create_pipeline(settings()), create_pipeline(settings())

    assert first._detector is not second._detector


@pytest.mark.parametrize(
    ("missing", "name"),
    [("groq_api_key", "GROQ_API_KEY"), ("tavily_api_key", "TAVILY_API_KEY")],
)
def test_a_missing_api_key_raises_and_names_it(missing: str, name: str):
    with pytest.raises(RuntimeError, match=name):
        create_pipeline(settings(**{missing: None}))
