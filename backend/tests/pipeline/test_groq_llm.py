import asyncio
from types import SimpleNamespace

import groq
import httpx
import pytest

from truthline_backend.pipeline.groq_llm import GroqJsonLlm, _limiters_for
from truthline_backend.pipeline.llm import LlmError
from truthline_backend.rate_limit import RateLimitExceeded

SCHEMA = {
    "title": "Answer",
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}


def completion(content: str | None, finish_reason: str = "stop") -> SimpleNamespace:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason=finish_reason, message=SimpleNamespace(content=content)
            )
        ],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
    )


class FakeCompletions:
    """Stands in for `AsyncGroq().chat.completions`. No network calls."""

    def __init__(self, *responses: SimpleNamespace | Exception) -> None:
        self._responses = list(responses)
        self.calls: list[dict] = []

    async def create(self, **kwargs) -> SimpleNamespace:
        self.calls.append(kwargs)
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def fake_client(*responses: SimpleNamespace | Exception) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions(*responses))
    )


class RecordingLimiter:
    """Records the cost of each `acquire`, or raises like a used-up quota."""

    def __init__(self, raises: bool = False) -> None:
        self.costs: list[float] = []
        self._raises = raises

    async def acquire(self, cost: float = 1) -> None:
        if self._raises:
            raise RateLimitExceeded("quota used up")
        self.costs.append(cost)


def llm(client: SimpleNamespace, **kwargs) -> GroqJsonLlm:
    # Limiters per test, so tests don't share the process-wide ones.
    kwargs.setdefault("request_limiter", RecordingLimiter())
    kwargs.setdefault("token_limiter", RecordingLimiter())
    return GroqJsonLlm(client=client, **kwargs)


def complete(model: GroqJsonLlm, system: str = "Be brief.", user: str = "Hi") -> str:
    return asyncio.run(model.complete_json(system, user, SCHEMA))


def test_sends_both_prompts_with_a_strict_json_schema_to_gpt_oss_120b():
    client = fake_client(completion('{"ok": true}'))

    complete(llm(client), system="Be brief.", user="Is water wet?")

    call = client.chat.completions.calls[0]
    assert call["model"] == "openai/gpt-oss-120b"
    assert call["messages"] == [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "Is water wet?"},
    ]
    assert call["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "Answer", "schema": SCHEMA, "strict": True},
    }
    assert call["reasoning_effort"] == "low"
    assert call["temperature"] == 0


def test_returns_the_reply_text_unparsed():
    client = fake_client(completion('{"ok": true}'))

    assert complete(llm(client)) == '{"ok": true}'


def test_omits_reasoning_effort_when_none():
    client = fake_client(completion('{"ok": true}'))

    complete(llm(client, reasoning_effort=None))

    assert "reasoning_effort" not in client.chat.completions.calls[0]


def test_takes_one_request_and_the_estimated_tokens_from_the_limiters():
    requests, tokens = RecordingLimiter(), RecordingLimiter()
    model = llm(
        fake_client(completion('{"ok": true}')),
        request_limiter=requests,
        token_limiter=tokens,
        expected_completion_tokens=100,
    )

    complete(model, system="s" * 400, user="u" * 400)

    assert requests.costs == [1]
    # 800 prompt characters plus the schema, at 4 per token, plus the reply.
    assert 300 < tokens.costs[0] < 400


def test_an_unfinished_reply_raises():
    client = fake_client(completion('{"ok": tr', finish_reason="length"))

    with pytest.raises(LlmError, match="length"):
        complete(llm(client))


def test_an_empty_reply_raises():
    with pytest.raises(LlmError):
        complete(llm(fake_client(completion(None))))


def test_groq_errors_become_llm_errors():
    error = groq.APIConnectionError(
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat")
    )

    with pytest.raises(LlmError, match="Groq request failed"):
        complete(llm(fake_client(error)))


def test_a_used_up_quota_raises_without_calling_groq():
    client = fake_client(completion('{"ok": true}'))

    with pytest.raises(LlmError, match="quota used up"):
        complete(llm(client, token_limiter=RecordingLimiter(raises=True)))
    assert client.chat.completions.calls == []


def test_calls_to_the_same_model_share_limiters():
    assert _limiters_for("model-a") is _limiters_for("model-a")
    assert _limiters_for("model-a") is not _limiters_for("model-b")
