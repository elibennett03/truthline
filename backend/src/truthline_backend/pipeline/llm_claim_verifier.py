"""Verification priority 1: an LLM judging web evidence (AGENTS.md section 2.1)."""

import logging
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, ValidationError

from truthline_backend.pipeline.llm import JsonLlm, LlmError, LlmQuotaError
from truthline_backend.pipeline.models import (
    Claim,
    Source,
    Verdict,
    VerificationResult,
)
from truthline_backend.pipeline.source_quality import blend_confidence
from truthline_backend.pipeline.stages import ClaimVerifier

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are the fact checker in Truthline, an app that fact-checks a live \
conversation. Decide whether a claim is true using the numbered search results.

Verdicts:
- "true": the sources support the claim.
- "false": the sources contradict the claim.
- "misleading": the claim has some truth but distorts it: exaggerated, \
cherry-picked, missing context that changes its meaning, out of date, or a mix \
of true and false parts.
- "unverifiable": the sources don't settle it: they don't cover the claim, \
reliable sources conflict, or the claim is too vague to check.

Rules:
- Judge the claim only by what the sources say. Use general knowledge only to \
understand them. If they don't cover the claim, the verdict is "unverifiable".
- Specifics matter: a wrong number, date, name or place makes the claim false, \
or misleading if it is close and the gist holds.
- explanation: at most two short sentences (under 40 words) that someone can \
take in at a glance. When the claim is false or misleading, say what is \
actually true.
- sources: the numbers of the search results the verdict relies on, most \
important first. Leave it empty only when the verdict is "unverifiable".
- confidence: a whole number from 0 to 100 for how likely this verdict is to be \
correct, given how directly and consistently the sources address the claim. Use \
90 or more only when the sources settle it directly, and lower numbers when they \
are indirect, thin or partly in conflict.\
"""

NO_SOURCES_EXPLANATION = (
    "No web sources were found for this claim, so it wasn't checked."
)
FAILED_EXPLANATION = "The fact check failed, so this claim wasn't checked."
NO_EXPLANATION = "The fact checker gave no explanation."

# Keeps the prompt (and the token budget) bounded whatever the retriever returns.
MAX_SNIPPET_CHARS_IN_PROMPT = 1_000


class VerifierOutput(BaseModel):
    """The JSON the LLM must return. `sources` are search result numbers.

    `confidence` has no bounds here because strict structured outputs may not
    accept them. `blend_confidence` limits it to 0-100.
    """

    model_config = ConfigDict(extra="forbid")

    verdict: Verdict
    explanation: str
    sources: list[int]
    confidence: int


VERIFIER_SCHEMA = VerifierOutput.model_json_schema()


def parse_verifier_output(raw: str) -> VerifierOutput:
    """The LLM's JSON answer. Raises `LlmError` if it isn't the expected JSON."""
    try:
        return VerifierOutput.model_validate_json(raw)
    except ValidationError as error:
        raise LlmError(
            f"Claim verifier reply isn't the expected JSON: {error}"
        ) from error


def build_user_prompt(claim: Claim, sources: Sequence[Source]) -> str:
    """The claim and its numbered search results (sources number from 1)."""
    results = "\n\n".join(
        f"[{number}] {source.title}\n{source.url}\n"
        f"{source.snippet[:MAX_SNIPPET_CHARS_IN_PROMPT]}"
        for number, source in enumerate(sources, 1)
    )
    return f"CLAIM:\n{claim.text}\n\nSEARCH RESULTS:\n{results}"


class LlmClaimVerifier(ClaimVerifier):
    """Asks an LLM for a verdict on a claim, given the retrieved sources.

    The result keeps only the sources the model says it relied on. With no
    sources, or if the LLM call fails or its answer can't be parsed, the verdict
    is `unverifiable` with an explanation saying why. It only raises
    `LlmQuotaError`, because a used-up quota affects the whole session.
    """

    def __init__(self, llm: JsonLlm) -> None:
        self._llm = llm

    async def verify(self, claim: Claim, sources: list[Source]) -> VerificationResult:
        """Return the verdict, a short explanation and the sources used."""
        if not sources:
            return _unverifiable(claim, NO_SOURCES_EXPLANATION)
        try:
            reply = await self._llm.complete_json(
                SYSTEM_PROMPT, build_user_prompt(claim, sources), VERIFIER_SCHEMA
            )
            output = parse_verifier_output(reply)
        except LlmQuotaError:
            raise
        except LlmError:
            logger.warning("Couldn't verify claim %s", claim.id, exc_info=True)
            return _unverifiable(claim, FAILED_EXPLANATION)

        # Source numbers start at 1. Ignore repeats and numbers that don't exist.
        used = [
            sources[number - 1]
            for number in dict.fromkeys(output.sources)
            if 1 <= number <= len(sources)
        ]
        explanation = " ".join(output.explanation.split())
        return VerificationResult(
            claim_id=claim.id,
            verdict=output.verdict,
            explanation=explanation or NO_EXPLANATION,
            sources=used,
            confidence=blend_confidence(output.confidence, output.verdict, used),
        )


def _unverifiable(claim: Claim, explanation: str) -> VerificationResult:
    return VerificationResult(
        claim_id=claim.id, verdict=Verdict.UNVERIFIABLE, explanation=explanation
    )
