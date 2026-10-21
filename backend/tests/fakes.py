"""Fake LLM and pipeline stages, so tests never call real APIs."""

import asyncio
from collections.abc import AsyncIterator, Collection
from datetime import UTC, datetime
from types import SimpleNamespace

from truthline_backend.pipeline.llm import JsonLlm, JsonSchema, LlmError
from truthline_backend.pipeline.models import (
    Claim,
    Source,
    TranscriptSegment,
    Verdict,
    VerificationResult,
)
from truthline_backend.pipeline.stages import (
    ClaimDetector,
    ClaimVerifier,
    EvidenceRetriever,
    Transcriber,
)


class FakeLlm(JsonLlm):
    """Returns canned replies in order, or raises them if they are exceptions."""

    def __init__(self, *replies: str | Exception) -> None:
        self._replies = list(replies)
        self.calls: list[SimpleNamespace] = []

    async def complete_json(self, system: str, user: str, schema: JsonSchema) -> str:
        self.calls.append(SimpleNamespace(system=system, user=user, schema=schema))
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def assert_strict_schema(schema: JsonSchema) -> None:
    """Fail unless `schema` follows the rules of Groq's strict mode.

    Every object must list all its properties as required and forbid extra
    ones, or Groq rejects the request.
    """

    def check(node: object) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node.get("additionalProperties") is False, node
                assert set(node.get("required", [])) == set(node["properties"]), node
            for value in node.values():
                check(value)
        elif isinstance(node, list):
            for value in node:
                check(value)

    check(schema)


def segment(text: str, id: str = "s1") -> TranscriptSegment:
    now = datetime.now(UTC)
    return TranscriptSegment(id=id, text=text, start_time=now, end_time=now)


class FakeTranscriber(Transcriber):
    """Turns each piece of audio into a segment whose text is the decoded bytes."""

    async def transcribe(
        self, audio: AsyncIterator[bytes]
    ) -> AsyncIterator[TranscriptSegment]:
        index = 0
        async for data in audio:
            index += 1
            yield segment(data.decode(), id=f"s{index}")


class FakeDetector(ClaimDetector):
    """Finds one claim per segment, its whole text, unless the text ends in "?".

    Records the text of every segment it's given in `seen` (as soon as the
    call starts). Waits for `gate`, if given, before answering, and raises for
    segments whose text is in `fail_on`.
    """

    def __init__(
        self, fail_on: Collection[str] = (), gate: asyncio.Event | None = None
    ) -> None:
        self.seen: list[str] = []
        self._fail_on = fail_on
        self._gate = gate

    async def detect(self, segment: TranscriptSegment) -> list[Claim]:
        self.seen.append(segment.text)
        if self._gate is not None:
            await self._gate.wait()
        if segment.text in self._fail_on:
            raise LlmError("the detector is down")
        if segment.text.endswith("?"):
            return []
        return [Claim(id=f"c-{segment.id}", segment_id=segment.id, text=segment.text)]


class FakeRetriever(EvidenceRetriever):
    """Returns one source per claim.

    Claims whose text is a key of `gates` wait for that event first, and
    their text goes in `cancelled` if they are cancelled while waiting.
    Raises for claims whose text is in `fail_on`.
    """

    def __init__(
        self,
        fail_on: Collection[str] = (),
        gates: dict[str, asyncio.Event] | None = None,
    ) -> None:
        self.cancelled: list[str] = []
        self._fail_on = fail_on
        self._gates = gates or {}

    async def retrieve(self, claim: Claim) -> list[Source]:
        gate = self._gates.get(claim.text)
        if gate is not None:
            try:
                await gate.wait()
            except asyncio.CancelledError:
                self.cancelled.append(claim.text)
                raise
        if claim.text in self._fail_on:
            raise RuntimeError("the search is down")
        return [
            Source(url=f"https://example.com/{claim.id}", title="Example", snippet="…")
        ]


class FakeVerifier(ClaimVerifier):
    """Says claims mentioning Berlin are false and the rest true.

    Raises (which a real verifier never should) for claims in `fail_on`.
    """

    def __init__(self, fail_on: Collection[str] = ()) -> None:
        self._fail_on = fail_on

    async def verify(self, claim: Claim, sources: list[Source]) -> VerificationResult:
        if claim.text in self._fail_on:
            raise RuntimeError("the verifier has a bug")
        verdict = Verdict.FALSE if "Berlin" in claim.text else Verdict.TRUE
        return VerificationResult(
            claim_id=claim.id,
            verdict=verdict,
            explanation=f"Checked against {len(sources)} source(s).",
            sources=sources,
        )
