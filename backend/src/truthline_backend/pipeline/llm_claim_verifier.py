"""Verification priority 1: an LLM judging web evidence (AGENTS.md section 2.1)."""

import logging
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, ValidationError

from truthline_backend.pipeline.calibration import calibrate
from truthline_backend.pipeline.llm import JsonLlm, LlmError, LlmQuotaError
from truthline_backend.pipeline.models import (
    Claim,
    Fallacy,
    FallacyFlag,
    PoliticalBias,
    PoliticalLean,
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
- "false": the sources contradict the claim, and no real part of it holds.
- "misleading": the claim has some truth but distorts it: exaggerated, \
cherry-picked, missing context that changes its meaning, out of date, or a mix \
of true and false parts.
- "unverifiable": the sources don't settle it: they don't cover the claim, \
reliable sources conflict, the question is still open, or the claim is too \
vague to check.

Choosing between verdicts (check in this order):
1. First, check if it is "unverifiable": if the sources treat the claim as an \
unsolved mystery, an unproven hypothesis, one theory among several, an \
unconfirmed legend or origin story with no contemporary proof, or something \
experts still dispute, the verdict is "unverifiable" — even if the speaker \
states it as fact, or if historians are skeptical and no proof was ever found. \
Do NOT call an unproven theory or legend "misleading" just because the speaker \
omitted that it is unproven, and do NOT call it "false" just because it lacks \
proof or someone denied it: "There is a ninth planet beyond Neptune" and \
"Stonehenge was built as a calendar" are both unverifiable. Use "false" only \
when the sources say the claim has been conclusively disproved or ruled out.
2. Next, choose between "false" and "misleading": if a real factual part of \
the claim itself holds — such as an event that happened for a different \
reason, a property that is partial rather than "completely" or "basically" \
total, or credit shared with earlier work — the verdict is "misleading". For \
example, "The Sahara is the largest desert in the world" is misleading (it is \
the largest hot desert, but Antarctica is larger). However, if the claimed \
effect or mechanism itself does not happen at all, use "false" even when a \
loosely related fact or visual illusion explains why people believe the myth: \
"Goldfish have a three-second memory" is false.

Rules:
- Judge the claim only by what the sources say. Use general knowledge only to \
understand them. If they don't cover the claim, the verdict is "unverifiable".
- Specifics matter: a wrong number, date, name or place makes the claim false, \
or misleading if it is close and the gist holds.
- explanation: at most two short sentences (under 40 words) that someone can \
take in at a glance. When the claim is false or misleading, say what is \
actually true.
- sources: the numbers of the search results the verdict relies on, most \
important first. Leave it empty only when the sources don't cover the claim.
- confidence: a whole number from 0 to 100 for how likely this verdict is to be \
correct, given how directly and consistently the sources address the claim. Use \
90 or more only when the sources settle it directly, and lower numbers when they \
are indirect, thin or partly in conflict.

Political bias (separate from the verdict, and never a reason to change it):
- political: fill it in only when the claim is politically charged: it is about \
elections, parties, politicians, government policy, or a public issue people \
argue over along political lines, such as immigration, taxes, guns, abortion, \
healthcare, crime or climate policy. Otherwise null. A historical, scientific \
or everyday fact with no live political argument behind it ("World War II \
ended in 1945", "Water boils at 100 degrees") is not politically charged.
- topic: the issue in two or three words, for example "immigration".
- lean: how the claim is worded, not whether it is true. "left" or "right" if \
it uses the loaded words, framing or talking points of the political left or \
right, "neutral" if people on either side could state it the same way. Most \
plainly worded claims, even on political topics, are "neutral".
- reason: one short sentence (under 20 words) naming the words or framing behind \
the lean, or why it reads as neutral.

Logical fallacy (also separate from the verdict):
- fallacy: fill it in only when the claim's own reasoning clearly has one of \
these flaws. Otherwise null, which is the case for most claims, including \
plain statements of fact, true or false.
  - "cherryPicking": picks the facts or period that suit it and leaves out the \
rest.
  - "falseCause": says one thing caused another because they happened together \
or one after the other.
  - "hastyGeneralization": draws a broad rule from a few cases or one anecdote.
  - "appealToAuthority": treats a person's say-so as proof, outside their field \
or against the evidence.
  - "falseDilemma": presents two options as the only ones when there are more.
  - "slipperySlope": says one step will inevitably lead to an extreme outcome.
- kind: one of the names above.
- reason: one short sentence (under 20 words) pointing to the flaw in this claim.\
"""

NO_SOURCES_EXPLANATION = (
    "No web sources were found for this claim, so it wasn't checked."
)
FAILED_EXPLANATION = "The fact check failed, so this claim wasn't checked."
NO_EXPLANATION = "The fact checker gave no explanation."

# Keeps the prompt (and the token budget) bounded whatever the retriever returns.
MAX_SNIPPET_CHARS_IN_PROMPT = 1_000


class PoliticalOutput(BaseModel):
    """The LLM's political bias rating, for a politically charged claim."""

    model_config = ConfigDict(extra="forbid")

    topic: str
    lean: PoliticalLean
    reason: str


class FallacyOutput(BaseModel):
    """The LLM's fallacy flag, for a claim whose reasoning has a clear flaw."""

    model_config = ConfigDict(extra="forbid")

    kind: Fallacy
    reason: str


class VerifierOutput(BaseModel):
    """The JSON the LLM must return. `sources` are search result numbers.

    `confidence` has no bounds here because strict structured outputs may not
    accept them. `blend_confidence` limits it to 0-100. `political` is null
    for claims that aren't politically charged, and `fallacy` for claims whose
    reasoning has no clear flaw.
    """

    model_config = ConfigDict(extra="forbid")

    verdict: Verdict
    explanation: str
    sources: list[int]
    confidence: int
    political: PoliticalOutput | None
    fallacy: FallacyOutput | None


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
        blended = blend_confidence(output.confidence, output.verdict, used)
        return VerificationResult(
            claim_id=claim.id,
            verdict=output.verdict,
            explanation=explanation or NO_EXPLANATION,
            sources=used,
            confidence=calibrate(blended, output.verdict),
            uncalibrated_confidence=blended,
            political_bias=_political_bias(output.political),
            fallacy=_fallacy(output.fallacy),
        )


def _political_bias(output: PoliticalOutput | None) -> PoliticalBias | None:
    """The rating to show, or None if there's none or it has no topic."""
    if output is None:
        return None
    topic = " ".join(output.topic.split())
    if not topic:
        return None
    return PoliticalBias(
        topic=topic, lean=output.lean, reason=" ".join(output.reason.split())
    )


def _fallacy(output: FallacyOutput | None) -> FallacyFlag | None:
    if output is None:
        return None
    return FallacyFlag(kind=output.kind, reason=" ".join(output.reason.split()))


def _unverifiable(claim: Claim, explanation: str) -> VerificationResult:
    return VerificationResult(
        claim_id=claim.id, verdict=Verdict.UNVERIFIABLE, explanation=explanation
    )
