"""Abstract interfaces for the pipeline stages.

Each stage option (AGENTS.md section 4.3) is one subclass in its own module,
so options can be swapped for experiments without touching the other stages.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from truthline_backend.pipeline.models import (
    Claim,
    Source,
    TranscriptSegment,
    VerificationResult,
)


class Transcriber(ABC):
    """Turns raw audio into transcript segments."""

    @abstractmethod
    def transcribe(
        self, audio: AsyncIterator[bytes]
    ) -> AsyncIterator[TranscriptSegment]:
        """Yield segments as soon as they are recognised."""


class ClaimDetector(ABC):
    """Finds checkable factual claims, skipping opinions and small talk."""

    @abstractmethod
    async def detect(self, segment: TranscriptSegment) -> list[Claim]:
        """Return the claims in a segment (possibly none)."""


class EvidenceRetriever(ABC):
    """Fetches web sources relevant to a claim."""

    @abstractmethod
    async def retrieve(self, claim: Claim) -> list[Source]:
        """Return sources that could support or refute the claim."""


class ClaimVerifier(ABC):
    """Decides a verdict for a claim from its evidence."""

    @abstractmethod
    async def verify(self, claim: Claim, sources: list[Source]) -> VerificationResult:
        """Return the verdict, a short explanation and the sources used."""
