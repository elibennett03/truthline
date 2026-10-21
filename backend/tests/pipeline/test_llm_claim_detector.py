import asyncio
import json
from datetime import UTC, datetime

import pytest

from tests.fakes import FakeLlm, assert_strict_schema
from truthline_backend.pipeline.llm import LlmError
from truthline_backend.pipeline.llm_claim_detector import (
    DETECTOR_SCHEMA,
    SYSTEM_PROMPT,
    LlmClaimDetector,
    parse_detector_output,
)
from truthline_backend.pipeline.models import Claim, TranscriptSegment


def segment(text: str, id: str = "s1") -> TranscriptSegment:
    now = datetime(2026, 10, 21, 12, 0, tzinfo=UTC)
    return TranscriptSegment(id=id, text=text, start_time=now, end_time=now)


def reply(*claims: str) -> str:
    return json.dumps({"claims": [{"text": text} for text in claims]})


def detect(detector: LlmClaimDetector, *texts: str) -> list[list[Claim]]:
    async def run() -> list[list[Claim]]:
        return [
            await detector.detect(segment(text, id=f"s{i}"))
            for i, text in enumerate(texts, 1)
        ]

    return asyncio.run(run())


def test_turns_each_claim_in_the_reply_into_a_claim_of_the_segment():
    llm = FakeLlm(reply("The Eiffel Tower is in Berlin.", "It opened in 1889."))

    [claims] = detect(LlmClaimDetector(llm), "The Eiffel Tower is in Berlin...")

    assert [c.text for c in claims] == [
        "The Eiffel Tower is in Berlin.",
        "It opened in 1889.",
    ]
    assert all(c.segment_id == "s1" for c in claims)
    assert len({c.id for c in claims}) == 2


def test_a_reply_with_no_claims_gives_none():
    [claims] = detect(LlmClaimDetector(FakeLlm(reply())), "Hey, how are you?")

    assert claims == []


def test_sends_the_system_prompt_and_a_strict_schema():
    llm = FakeLlm(reply())

    detect(LlmClaimDetector(llm), "Hello.")

    assert llm.calls[0].system == SYSTEM_PROMPT
    assert llm.calls[0].schema == DETECTOR_SCHEMA
    assert_strict_schema(DETECTOR_SCHEMA)


def test_prompt_has_the_new_text_and_the_last_segments_as_context():
    llm = FakeLlm(reply(), reply(), reply(), reply())

    detect(LlmClaimDetector(llm, context_segments=2), "One.", "Two.", "Three.", "Four.")

    first, last = llm.calls[0].user, llm.calls[-1].user
    assert "start of the conversation" in first
    assert last.endswith("NEW TEXT:\nFour.")
    assert "CONTEXT:\nTwo. Three." in last
    assert "One." not in last


def test_prompt_lists_the_claims_already_found():
    llm = FakeLlm(reply("The Eiffel Tower is in Berlin."), reply())

    detect(LlmClaimDetector(llm), "The Eiffel Tower is in Berlin.", "Yes, Berlin.")

    assert "(none yet)" in llm.calls[0].user
    assert "- The Eiffel Tower is in Berlin." in llm.calls[1].user


def test_prompt_lists_only_the_most_recent_claims_found():
    llm = FakeLlm(reply("A is 1."), reply("B is 2."), reply())

    detect(LlmClaimDetector(llm, known_claims_in_prompt=1), "a", "b", "c")

    assert "B is 2." in llm.calls[2].user
    assert "A is 1." not in llm.calls[2].user


def test_drops_a_repeat_of_an_earlier_claim_ignoring_case_and_punctuation():
    llm = FakeLlm(
        reply("The Eiffel Tower is in Berlin."),
        reply("the eiffel tower is in berlin", "It opened in 1889."),
    )

    first, second = detect(LlmClaimDetector(llm), "a", "b")

    assert [c.text for c in first] == ["The Eiffel Tower is in Berlin."]
    assert [c.text for c in second] == ["It opened in 1889."]


def test_drops_repeats_within_one_reply_and_blank_claims():
    llm = FakeLlm(reply("Water boils at 100 C.", "  ", "Water  boils at 100 C!"))

    [claims] = detect(LlmClaimDetector(llm), "a")

    assert [c.text for c in claims] == ["Water boils at 100 C."]


@pytest.mark.parametrize(
    "bad_reply",
    ["not json", '{"claims": "none"}', '{"claims": [{"txt": "x"}]}', '{"other": []}'],
)
def test_an_unparseable_reply_raises(bad_reply: str):
    with pytest.raises(LlmError):
        detect(LlmClaimDetector(FakeLlm(bad_reply)), "a")


def test_a_failed_call_raises_but_its_segment_is_still_context_for_the_next():
    llm = FakeLlm(LlmError("Groq is down"), reply())
    detector = LlmClaimDetector(llm)

    with pytest.raises(LlmError):
        detect(detector, "The Eiffel Tower")
    detect(detector, "is in Berlin.")

    assert "CONTEXT:\nThe Eiffel Tower" in llm.calls[1].user


def test_parse_collapses_whitespace_in_claims():
    assert parse_detector_output(reply(" Mars has\ntwo moons. ")) == [
        "Mars has two moons."
    ]
