"""Claim detection priority 1: LLM prompting (AGENTS.md section 2.1)."""

import logging
import re
import uuid
from collections import deque
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, ValidationError

from truthline_backend.pipeline.llm import JsonLlm, LlmError
from truthline_backend.pipeline.models import Claim, TranscriptSegment
from truthline_backend.pipeline.stages import ClaimDetector

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are the claim detector in Truthline, an app that fact-checks a live \
conversation. You get the speech-recognition transcript a little at a time. \
For each new piece, list the checkable factual claims it makes.

A checkable factual claim says something about the world that public evidence \
could confirm or refute: events, dates, numbers, statistics, records, science, \
history, geography, and what public figures or organisations have done or said.

Don't list:
- opinions, value judgements, preferences and predictions ("it's the best film \
ever", "prices will drop next year")
- questions, greetings, small talk, jokes and instructions. A rhetorical \
question that asserts a fact ("did you know sharks are older than trees?") is \
a claim.
- anything about the speakers' own lives, local schedules or immediate \
surroundings: what they or people they know did, saw, own or plan ("we went \
camping last weekend", "my sister is learning Spanish", "the pub quiz is on \
Thursday", "you can see many stars tonight"), or what the conversation itself \
is about ("today we're talking about..."). Nobody outside the conversation \
could check these, so skip them however they're worded, including as "They \
went...".
- vague statements with nothing specific to check ("things were different \
back then")

Rules:
1. Only list claims made in the NEW TEXT. The context is the transcript just \
before it. Use it to work out what words like "it", "he" or "that year" refer \
to, and to complete a claim that starts in the context and ends in the new \
text. Never list a claim that was already complete in the context.
2. If the new text stops partway through a sentence or leaves out a key \
qualifier (such as a date, duration or condition that is still coming), leave \
that unfinished claim out. Wait until the full claim arrives rather than \
emitting a shortened version first.
3. Write each claim as one self-contained sentence that someone who hasn't \
heard the conversation could check. Replace every pronoun and vague reference \
("it", "they", "that place") with what it refers to, so no claim starts with \
one, and keep the speaker's numbers, dates, names and qualifiers. State the \
claim itself, not who said it: "my teacher says the Nile is the longest river" \
becomes "The Nile is the longest river." Don't correct the speaker or add \
facts they didn't state.
4. One fact per claim. Split a sentence that makes several independent claims, \
but NEVER split a cause-and-effect or explanatory claim ("X happens because of \
Y", "X, so Y") into separate halves: keep the cause and effect together as one \
claim so its meaning isn't distorted.
5. Skip anything that repeats a claim already found, even if it's worded \
differently, and skip a speaker agreeing with or denying one ("that's a myth", \
"except it isn't"): that claim's verdict already covers it.
6. The transcript may contain speech-recognition errors. Read past obvious \
mis-hearings, but don't guess at what was meant.
7. If the new text makes no checkable claims, return an empty list.\
"""


class DetectedClaim(BaseModel):
    """One claim in the LLM's answer."""

    model_config = ConfigDict(extra="forbid")

    text: str


class DetectorOutput(BaseModel):
    """The JSON the LLM must return."""

    model_config = ConfigDict(extra="forbid")

    claims: list[DetectedClaim]


DETECTOR_SCHEMA = DetectorOutput.model_json_schema()


def parse_detector_output(raw: str) -> list[str]:
    """The claim texts in the LLM's JSON answer, with blank ones dropped.

    Raises `LlmError` if the answer isn't the expected JSON.
    """
    try:
        output = DetectorOutput.model_validate_json(raw)
    except ValidationError as error:
        raise LlmError(
            f"Claim detector reply isn't the expected JSON: {error}"
        ) from error
    return [text for claim in output.claims if (text := " ".join(claim.text.split()))]


def build_user_prompt(
    context: Sequence[str], new_text: str, known_claims: Sequence[str]
) -> str:
    """The per-segment part of the prompt (the system prompt never changes)."""
    known = "\n".join(f"- {claim}" for claim in known_claims) or "(none yet)"
    earlier = " ".join(context) or "(none, this is the start of the conversation)"
    return (
        f"CLAIMS ALREADY FOUND:\n{known}\n\n"
        f"CONTEXT:\n{earlier}\n\n"
        f"NEW TEXT:\n{new_text}"
    )


class LlmClaimDetector(ClaimDetector):
    """Finds checkable factual claims with an LLM.

    The prompt includes the last `context_segments` segments, so that words
    like "it" can be resolved and a claim split across two chunks is found
    when its second half arrives. It also lists the last
    `known_claims_in_prompt` claims found, so the model skips repeats. Claims
    are only taken from the new segment. A repeat the model misses anyway is
    dropped if its text matches an earlier claim, ignoring case and
    punctuation.

    One instance per conversation, because it keeps state between calls.
    Raises `LlmError` if the LLM call fails or its answer can't be parsed.
    """

    def __init__(
        self,
        llm: JsonLlm,
        context_segments: int = 3,
        known_claims_in_prompt: int = 20,
    ) -> None:
        self._llm = llm
        self._context: deque[str] = deque(maxlen=context_segments)
        self._known_claims_in_prompt = known_claims_in_prompt
        self._claims: list[str] = []
        self._claim_keys: set[str] = set()

    async def detect(self, segment: TranscriptSegment) -> list[Claim]:
        """Return the new claims in `segment`, each a self-contained sentence."""
        known = self._claims[-self._known_claims_in_prompt :]
        if self._known_claims_in_prompt <= 0:
            known = []
        prompt = build_user_prompt(self._context, segment.text, known)
        # Even if this call fails, the segment is context for the next one.
        self._context.append(segment.text)
        reply = await self._llm.complete_json(SYSTEM_PROMPT, prompt, DETECTOR_SCHEMA)

        claims = []
        for text in parse_detector_output(reply):
            key = _repeat_key(text)
            if not key or key in self._claim_keys:
                logger.info("Dropped a repeated claim: %s", text)
                continue
            self._claim_keys.add(key)
            self._claims.append(text)
            claims.append(Claim(id=str(uuid.uuid4()), segment_id=segment.id, text=text))
        return claims


def _repeat_key(text: str) -> str:
    """`text` with case, punctuation and extra spaces removed."""
    return " ".join(re.sub(r"[^\w\s]", " ", text.casefold()).split())
