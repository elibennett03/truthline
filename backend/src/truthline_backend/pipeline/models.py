"""Data passed between pipeline stages and sent to the app.

These models are the source of truth for the app <-> backend contract.
JSON uses camelCase keys; timestamps are UTC ISO-8601.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field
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
    """A piece of transcript text, whatever input mode produced it."""

    id: str
    text: str
    start_time: datetime
    end_time: datetime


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


class VerificationResult(CamelModel):
    """The final verdict for a claim, as shown on its claim card."""

    claim_id: str
    verdict: Verdict
    explanation: str
    sources: list[Source] = Field(default_factory=list)
