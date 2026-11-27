import asyncio
import json

import pytest

from tests.fakes import FakeLlm, assert_strict_schema
from truthline_backend.pipeline.calibration import calibrate
from truthline_backend.pipeline.llm import LlmError, LlmQuotaError
from truthline_backend.pipeline.llm_claim_verifier import (
    FAILED_EXPLANATION,
    NO_EXPLANATION,
    NO_SOURCES_EXPLANATION,
    SYSTEM_PROMPT,
    VERIFIER_SCHEMA,
    LlmClaimVerifier,
)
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

CLAIM = Claim(id="c1", segment_id="s1", text="The Eiffel Tower is 500 metres tall.")
SOURCES = [
    Source(url="https://a.example", title="A", snippet="It is 330 m tall."),
    Source(url="https://b.example", title="B", snippet="330 metres."),
    Source(url="https://c.example", title="C", snippet="Unrelated."),
]


def reply(
    verdict: str = "false",
    explanation: str = "It's 330 m.",
    sources=(1,),
    confidence: int = 80,
    political: dict | None = None,
    fallacy: dict | None = None,
):
    return json.dumps(
        {
            "verdict": verdict,
            "explanation": explanation,
            "sources": list(sources),
            "confidence": confidence,
            "political": political,
            "fallacy": fallacy,
        }
    )


def verify(llm: FakeLlm, sources: list[Source] = SOURCES) -> VerificationResult:
    return asyncio.run(LlmClaimVerifier(llm).verify(CLAIM, sources))


def test_returns_the_verdict_and_explanation_from_the_reply():
    result = verify(FakeLlm(reply("false", "It is 330 m tall, not 500 m.", [1])))

    assert result == VerificationResult(
        claim_id="c1",
        verdict=Verdict.FALSE,
        explanation="It is 330 m tall, not 500 m.",
        sources=[SOURCES[0]],
        # 80 lowered for relying on one unrated source, then calibrated.
        confidence=calibrate(70, Verdict.FALSE),
        uncalibrated_confidence=70,
    )


def test_a_failed_check_or_no_sources_has_no_confidence():
    assert verify(FakeLlm(reply()), sources=[]).confidence is None
    assert verify(FakeLlm("not json")).confidence is None


def test_an_out_of_range_confidence_from_the_llm_is_limited():
    result = verify(FakeLlm(reply("unverifiable", sources=[], confidence=250)))

    assert result.confidence == 100


@pytest.mark.parametrize("verdict", list(Verdict))
def test_accepts_each_of_the_four_verdicts(verdict: Verdict):
    assert verify(FakeLlm(reply(verdict.value))).verdict is verdict


def test_keeps_only_the_sources_the_reply_relies_on_in_its_order():
    result = verify(FakeLlm(reply(sources=[2, 1])))

    assert result.sources == [SOURCES[1], SOURCES[0]]


def test_ignores_repeated_and_unknown_source_numbers():
    result = verify(FakeLlm(reply(sources=[3, 3, 9, 0, -1])))

    assert result.sources == [SOURCES[2]]


def test_no_sources_is_unverifiable_without_calling_the_llm():
    llm = FakeLlm()

    result = verify(llm, sources=[])

    assert result.verdict is Verdict.UNVERIFIABLE
    assert result.explanation == NO_SOURCES_EXPLANATION
    assert llm.calls == []


def test_a_failed_llm_call_is_unverifiable():
    result = verify(FakeLlm(LlmError("Groq is down")))

    assert result.verdict is Verdict.UNVERIFIABLE
    assert result.explanation == FAILED_EXPLANATION
    assert result.sources == []


@pytest.mark.parametrize(
    "bad_reply",
    [
        "not json",
        '{"verdict": "maybe", "explanation": "?", "sources": []}',
        '{"verdict": "true", "sources": [1]}',
        '{"verdict": "true", "explanation": "x", "sources": ["one"]}',
    ],
)
def test_an_unparseable_reply_is_unverifiable(bad_reply: str):
    result = verify(FakeLlm(bad_reply))

    assert result.verdict is Verdict.UNVERIFIABLE
    assert result.explanation == FAILED_EXPLANATION


def test_collapses_whitespace_in_the_explanation_and_fills_in_a_blank_one():
    assert verify(FakeLlm(reply(explanation=" It's\n330 m. "))).explanation == (
        "It's 330 m."
    )
    assert verify(FakeLlm(reply(explanation="  "))).explanation == NO_EXPLANATION


def test_sends_the_system_prompt_and_a_strict_schema():
    llm = FakeLlm(reply())

    verify(llm)

    assert llm.calls[0].system == SYSTEM_PROMPT
    assert llm.calls[0].schema == VERIFIER_SCHEMA
    assert_strict_schema(VERIFIER_SCHEMA)


def test_prompt_has_the_claim_and_the_sources_numbered_from_one():
    llm = FakeLlm(reply())

    verify(llm)

    prompt = llm.calls[0].user
    assert prompt.startswith("CLAIM:\nThe Eiffel Tower is 500 metres tall.")
    assert "[1] A\nhttps://a.example\nIt is 330 m tall." in prompt
    assert "[3] C\nhttps://c.example\nUnrelated." in prompt


def test_cuts_very_long_snippets_in_the_prompt():
    llm = FakeLlm(reply())
    long_source = Source(url="https://a.example", title="A", snippet="x" * 5_000)

    verify(llm, sources=[long_source])

    assert "x" * 1_000 in llm.calls[0].user
    assert "x" * 1_001 not in llm.calls[0].user


def test_a_used_up_quota_is_raised_for_the_pipeline_to_report():
    with pytest.raises(LlmQuotaError):
        verify(FakeLlm(LlmQuotaError("used up")))


def test_a_claim_that_isnt_political_has_no_political_bias():
    assert verify(FakeLlm(reply(political=None))).political_bias is None


def test_returns_the_political_bias_of_a_politically_charged_claim():
    political = {
        "topic": " immigration ",
        "lean": "right",
        "reason": "Calls  migrants an  invasion.",
    }

    result = verify(FakeLlm(reply(political=political)))

    assert result.political_bias == PoliticalBias(
        topic="immigration",
        lean=PoliticalLean.RIGHT,
        reason="Calls migrants an invasion.",
    )


def test_a_political_rating_without_a_topic_is_dropped():
    political = {"topic": "  ", "lean": "neutral", "reason": "Plainly worded."}

    assert verify(FakeLlm(reply(political=political))).political_bias is None


def test_an_unknown_political_lean_is_an_unparseable_reply():
    political = {"topic": "taxes", "lean": "centre", "reason": "?"}

    result = verify(FakeLlm(reply(political=political)))

    assert result.explanation == FAILED_EXPLANATION


def test_a_failed_check_has_no_political_bias():
    assert verify(FakeLlm("not json")).political_bias is None


def test_the_prompt_asks_for_the_political_bias_apart_from_the_verdict():
    assert "Political bias" in SYSTEM_PROMPT
    assert "political" in VERIFIER_SCHEMA["properties"]
    assert "political" in VERIFIER_SCHEMA["required"]


def test_a_claim_with_sound_reasoning_has_no_fallacy():
    assert verify(FakeLlm(reply(fallacy=None))).fallacy is None


def test_returns_the_fallacy_the_reply_flags():
    fallacy = {"kind": "falseCause", "reason": " Assumes  the timing proves it. "}

    result = verify(FakeLlm(reply(fallacy=fallacy)))

    assert result.fallacy == FallacyFlag(
        kind=Fallacy.FALSE_CAUSE, reason="Assumes the timing proves it."
    )


def test_an_unknown_fallacy_is_an_unparseable_reply():
    fallacy = {"kind": "adHominem", "reason": "?"}

    assert verify(FakeLlm(reply(fallacy=fallacy))).explanation == FAILED_EXPLANATION


def test_the_prompt_lists_every_fallacy_the_schema_allows():
    for fallacy in Fallacy:
        assert f'"{fallacy.value}"' in SYSTEM_PROMPT
    assert "fallacy" in VERIFIER_SCHEMA["required"]
