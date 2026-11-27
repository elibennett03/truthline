"""Data passed between pipeline stages and sent to the app.

These models are the source of truth for the app <-> backend contract.
JSON uses camelCase keys; timestamps are UTC ISO-8601.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Base model that serializes field names as camelCase."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Verdict(StrEnum):
    """The four verdicts. Do not add, remove or rename any."""

    TRUE = "true"
    FALSE = "false"
    MISLEADING = "misleading"
    UNVERIFIABLE = "unverifiable"


class TranscriptSegment(CamelModel):
    """A piece of transcript text, whatever input mode produced it.

    `transcription_ms` is how long speech-to-text took to produce it, 0 if it
    didn't come from audio. It only feeds `StageTimings`, so it isn't sent to
    the app.
    """

    id: str
    text: str
    start_time: datetime
    end_time: datetime
    transcription_ms: float = Field(default=0.0, exclude=True)


class Claim(CamelModel):
    """A checkable factual claim found in a transcript segment."""

    id: str
    segment_id: str
    text: str


class Source(CamelModel):
    """A piece of web evidence for or against a claim."""

    url: str
    title: str
    snippet: str


class PoliticalLean(StrEnum):
    """Which way a politically charged claim's wording leans."""

    LEFT = "left"
    NEUTRAL = "neutral"
    RIGHT = "right"


class PoliticalBias(CamelModel):
    """How a politically charged claim is framed, next to its verdict.

    `lean` is about the wording, not whether the claim is true. It's the LLM's
    estimate, not a judgement of the speaker. It's a separate output from the
    verdict, so the four verdicts don't change.
    """

    topic: str
    lean: PoliticalLean
    reason: str


class Fallacy(StrEnum):
    """The logical fallacies a claim can be flagged for. A short fixed list."""

    CHERRY_PICKING = "cherryPicking"
    FALSE_CAUSE = "falseCause"
    HASTY_GENERALIZATION = "hastyGeneralization"
    APPEAL_TO_AUTHORITY = "appealToAuthority"
    FALSE_DILEMMA = "falseDilemma"
    SLIPPERY_SLOPE = "slipperySlope"


class FallacyFlag(CamelModel):
    """A likely flaw in a claim's reasoning, shown next to its verdict.

    It's a separate output from the verdict, so the four verdicts don't change.
    """

    kind: Fallacy
    reason: str


class VerificationResult(CamelModel):
    """The final verdict for a claim, as shown on its claim card.

    `confidence` is an estimate from 0 to 100 (`pipeline/source_quality.py`), not
    a measured accuracy. It's None if the claim couldn't be checked.
    `political_bias` is only set for politically charged claims, and `fallacy`
    only when the claim's reasoning has a clear flaw.
    """

    claim_id: str
    verdict: Verdict
    explanation: str
    sources: list[Source] = Field(default_factory=list)
    confidence: int | None = None
    political_bias: PoliticalBias | None = None
    fallacy: FallacyFlag | None = None


class ClaimStatus(StrEnum):
    """Where a claim card is: still being checked, or verified."""

    CHECKING = "checking"
    VERIFIED = "verified"


class StageTimings(CamelModel):
    """How long each stage took for one claim, in milliseconds.

    `transcription_ms` runs from the end of the claim's audio chunk (the pause
    the backend cut it at) to its transcript, and is 0 for text that skipped
    speech-to-text. `total_ms` runs from that same point to the verdict. Both
    include waiting (for example on rate limits), so `total_ms` can be more
    than the stages added up. The time spent speaking the chunk isn't counted.
    """

    transcription_ms: float = 0.0
    detection_ms: float
    retrieval_ms: float
    verification_ms: float
    total_ms: float


class LinkTextRequest(CamelModel):
    """A link whose text the app wants to check."""

    url: HttpUrl


class LinkText(CamelModel):
    """The readable text of a web page or a video's transcript.

    `text` is cut to what's worth checking in one go, and `total_chars` is how
    much there was before that, so the app can say when it's only part of it.
    """

    title: str
    text: str
    total_chars: int


# Messages the backend streams to the app, one per WebSocket text frame. The
# `type` field says which kind each one is.


class TranscriptSegmentMessage(CamelModel):
    """A new piece of the live transcript."""

    type: Literal["transcriptSegment"] = "transcriptSegment"
    segment: TranscriptSegment


class ClaimDetectedMessage(CamelModel):
    """A claim was found and is now being checked."""

    type: Literal["claimDetected"] = "claimDetected"
    claim: Claim
    status: Literal[ClaimStatus.CHECKING] = ClaimStatus.CHECKING


class ClaimVerifiedMessage(CamelModel):
    """A claim's check finished. Its card updates in place to the verdict."""

    type: Literal["claimVerified"] = "claimVerified"
    result: VerificationResult
    status: Literal[ClaimStatus.VERIFIED] = ClaimStatus.VERIFIED
    timings: StageTimings


class ErrorMessage(CamelModel):
    """Something went wrong. If `fatal`, the session is over."""

    type: Literal["error"] = "error"
    message: str
    fatal: bool = False


StreamMessage = Annotated[
    TranscriptSegmentMessage
    | ClaimDetectedMessage
    | ClaimVerifiedMessage
    | ErrorMessage,
    Field(discriminator="type"),
]


class StopMessage(CamelModel):
    """Sent by the app as a text frame when the user stops listening.

    The backend finishes transcribing and checking what it already has, then
    closes the connection.
    """

    type: Literal["stop"] = "stop"


class TextMessage(CamelModel):
    """Sent by the app as a text frame with a sentence the user typed.

    The backend checks it like a transcribed segment, skipping speech-to-text,
    so the pipeline can be tried without a working microphone.
    """

    type: Literal["text"] = "text"
    text: str
