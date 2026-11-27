import asyncio
from types import SimpleNamespace

import groq
import httpx
import pytest

from truthline_backend.pipeline.groq_llm import GroqJsonLlm, _limiters_for
from truthline_backend.pipeline.llm import LlmError, LlmQuotaError
from truthline_backend.rate_limit import (
    QuotaUsedUp,
    RateLimitExceeded,
    RefundableRateLimiter,
)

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


def rate_limited(message: str, retry_after: str | None) -> groq.RateLimitError:
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat")
    headers = {"retry-after": retry_after} if retry_after else {}
    response = httpx.Response(429, headers=headers, request=request)
    return groq.RateLimitError(message, response=response, body=None)


# Worded like Groq's real answers, which were captured on 2026-11-05.
PER_MINUTE = "Rate limit reached on tokens per minute (TPM): Limit 8000, Used 7566."
PER_DAY = "Rate limit reached on tokens per day (TPD): Limit 200000, Used 196873."


class RecordingSleep:
    def __init__(self) -> None:
        self.waits: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


def test_a_short_limit_is_waited_out_for_as_long_as_groq_asks():
    client = fake_client(
        rate_limited(PER_MINUTE, "8"),
        rate_limited(PER_MINUTE, "3"),
        completion('{"ok": true}'),
    )
    sleep = RecordingSleep()

    assert complete(llm(client, sleep=sleep)) == '{"ok": true}'

    assert len(client.chat.completions.calls) == 3
    # What Groq asked for, plus up to a second to spread out retries.
    assert 8 <= sleep.waits[0] < 9
    assert 3 <= sleep.waits[1] < 4


def test_a_short_limit_with_no_wait_given_still_waits():
    client = fake_client(rate_limited(PER_MINUTE, None), completion('{"ok": true}'))
    sleep = RecordingSleep()

    complete(llm(client, sleep=sleep))

    assert sleep.waits[0] >= 5


def test_a_short_limit_gives_up_after_its_retries():
    client = fake_client(*[rate_limited(PER_MINUTE, "8") for _ in range(3)])
    sleep = RecordingSleep()

    with pytest.raises(LlmError) as raised:
        complete(llm(client, sleep=sleep, rate_limit_retries=2))

    assert not isinstance(raised.value, LlmQuotaError)
    assert len(sleep.waits) == 2


@pytest.mark.parametrize(
    ("message", "retry_after"),
    [
        (PER_DAY, "1283"),
        # The tail end of a daily limit asks for only a short wait.
        (PER_DAY, "5"),
        (PER_DAY, None),
        # Too long to wait for, whatever it's called.
        ("Rate limit reached.", "61"),
    ],
)
def test_a_used_up_quota_fails_straight_away(message: str, retry_after: str | None):
    client = fake_client(rate_limited(message, retry_after))
    sleep = RecordingSleep()

    with pytest.raises(LlmQuotaError):
        complete(llm(client, sleep=sleep))

    assert sleep.waits == []
    assert len(client.chat.completions.calls) == 1


def test_a_limiter_out_of_quota_is_a_quota_error():
    class UsedUp:
        async def acquire(self, cost: float = 1) -> None:
            raise QuotaUsedUp("Groq tokens: quota used up")

    with pytest.raises(LlmQuotaError):
        complete(llm(fake_client(), token_limiter=UsedUp()))


def test_a_call_too_big_for_the_limiter_is_not_a_quota_error():
    class TooBig:
        async def acquire(self, cost: float = 1) -> None:
            raise RateLimitExceeded("a call costing 9000 is over the limit")

    with pytest.raises(LlmError) as raised:
        complete(llm(fake_client(), token_limiter=TooBig()))

    assert not isinstance(raised.value, LlmQuotaError)


class RefundingLimiter(RecordingLimiter):
    """Also records what a call gives back."""

    def __init__(self) -> None:
        super().__init__()
        self.refunds: list[float] = []

    def refund(self, cost: float) -> None:
        self.refunds.append(cost)


def test_gives_back_tokens_groq_did_not_count():
    reply = completion('{"ok": true}')
    reply.usage = SimpleNamespace(
        prompt_tokens=300,
        completion_tokens=40,
        prompt_tokens_details=SimpleNamespace(cached_tokens=256),
    )
    tokens = RefundingLimiter()

    complete(llm(fake_client(reply), token_limiter=tokens), system="s" * 1000)

    # Groq counted the 44 uncached prompt tokens and the 40 in the reply.
    assert tokens.refunds == [tokens.costs[0] - (300 - 256 + 40)]


def test_without_cache_details_gives_back_only_the_overestimate():
    tokens = RefundingLimiter()

    complete(llm(fake_client(completion('{"ok": true}')), token_limiter=tokens))

    # The fake reply used 10 prompt and 5 completion tokens, none cached.
    assert tokens.refunds == [tokens.costs[0] - 15]


def test_the_shared_token_limiter_can_take_refunds():
    _, tokens = _limiters_for("some-model")

    assert isinstance(tokens, RefundableRateLimiter)
