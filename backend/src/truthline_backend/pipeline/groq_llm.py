"""LLM provider priority 1: Groq's hosted `openai/gpt-oss-120b` (AGENTS.md 2.1)."""

import asyncio
import json
import logging
import random
import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal

import groq
from groq import AsyncGroq

from truthline_backend.config import get_settings
from truthline_backend.pipeline.llm import (
    JsonLlm,
    JsonSchema,
    LlmError,
    LlmQuotaError,
)
from truthline_backend.rate_limit import (
    QuotaUsedUp,
    RateLimit,
    RateLimiter,
    RateLimitExceeded,
    RefundableRateLimiter,
    TokenBucketRateLimiter,
)

logger = logging.getLogger(__name__)

GROQ_LLM_MODEL = "openai/gpt-oss-120b"

# Groq free-tier limits for openai/gpt-oss-120b (console.groq.com/docs/rate-limits,
# checked 2026-10-21; Groq's other chat models currently have the same ones):
# 30 requests/min, 1,000 requests/day, 8,000 tokens/min, 200,000 tokens/day.
# Groq refills them continuously (its x-ratelimit-reset-* headers count down
# from the tokens used at 8,000/60 a second), so they are token buckets here
# too. Raise these if the team moves to a paid tier.
GROQ_LLM_REQUEST_LIMITS = (
    RateLimit(max_calls=30, period=60),
    RateLimit(max_calls=1_000, period=24 * 60 * 60),
)
GROQ_LLM_TOKEN_LIMITS = (
    RateLimit(max_calls=8_000, period=60),
    RateLimit(max_calls=200_000, period=24 * 60 * 60),
)

# Groq counts the tokens a call actually uses, not its max_completion_tokens,
# so a call's cost is estimated as its prompt (about 4 characters per token in
# English) plus a typical reply (detection and verification replies, reasoning
# included, measured 20-170 tokens). Groq also leaves cached prompt tokens out
# of its limits (the start of a prompt it has seen recently, such as the
# instructions), so once a call is answered the limiter gets back whatever
# the estimate charged beyond the uncached prompt and the reply.
CHARS_PER_TOKEN = 4

# A 429 asking for longer than this means a quota is used up, not a brief limit.
# The per-minute limits never need more than a minute to refill.
MAX_RATE_LIMIT_WAIT = 60.0
# If Groq doesn't say how long to wait.
DEFAULT_RATE_LIMIT_WAIT = 5.0

ReasoningEffort = Literal["low", "medium", "high"]

# Groq counts every request to a model on the key together, so all calls to
# the same model share one request limiter and one token limiter.
_shared_limiters: dict[str, tuple[TokenBucketRateLimiter, ...]] = {}


def _limiters_for(model: str) -> tuple[TokenBucketRateLimiter, ...]:
    if model not in _shared_limiters:
        _shared_limiters[model] = (
            TokenBucketRateLimiter(f"Groq {model} requests", GROQ_LLM_REQUEST_LIMITS),
            TokenBucketRateLimiter(f"Groq {model} tokens", GROQ_LLM_TOKEN_LIMITS),
        )
    return _shared_limiters[model]


def _retry_after(error: groq.RateLimitError) -> float | None:
    """How many seconds Groq asked us to wait, if it said."""
    try:
        return float(error.response.headers["retry-after"])
    except (KeyError, ValueError):
        return None


class GroqJsonLlm(JsonLlm):
    """Calls a Groq chat model with strict structured outputs.

    Strict mode makes Groq constrain the reply to the schema, so it is valid
    JSON in the right shape (Groq still rejects the odd generation with a
    400, which becomes an `LlmError` like any other failure).

    Requests are throttled to stay under Groq's limits: each call takes one
    request and its estimated tokens from the shared limiters. Those only count
    this process's calls, so Groq can still answer 429, for example after a
    restart. A short limit is waited out, for as long as Groq asks, a few times
    over. A daily limit, or anything else too long to wait for, fails straight
    away with `LlmQuotaError`, and other failures with `LlmError`.
    """

    def __init__(
        self,
        client: AsyncGroq | None = None,
        model: str = GROQ_LLM_MODEL,
        reasoning_effort: ReasoningEffort | None = "low",
        temperature: float = 0.0,
        max_completion_tokens: int = 1_024,
        expected_completion_tokens: int = 120,
        request_limiter: RateLimiter | None = None,
        token_limiter: RateLimiter | None = None,
        rate_limit_retries: int = 3,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if client is None:
            api_key = get_settings().groq_api_key
            if api_key is None:
                raise RuntimeError("GROQ_API_KEY is not set (see backend/.env).")
            client = AsyncGroq(api_key=api_key.get_secret_value())
        self._client = client
        self._model = model
        self._reasoning_effort = reasoning_effort
        self._temperature = temperature
        self._max_completion_tokens = max_completion_tokens
        self._expected_completion_tokens = expected_completion_tokens
        shared_requests, shared_tokens = _limiters_for(model)
        self._request_limiter = request_limiter or shared_requests
        self._token_limiter = token_limiter or shared_tokens
        self._rate_limit_retries = rate_limit_retries
        self._sleep = sleep

    async def _create_waiting_out_short_limits(self, **request: Any) -> Any:
        retries_left = self._rate_limit_retries
        while True:
            try:
                return await self._client.chat.completions.create(**request)
            except groq.RateLimitError as error:
                wait = _retry_after(error)
                if "per day" in str(error) or (wait or 0) > MAX_RATE_LIMIT_WAIT:
                    raise LlmQuotaError(f"Groq quota used up: {error}") from error
                if retries_left == 0:
                    raise
                retries_left -= 1
                logger.warning("Groq rate limited us, waiting %s s", wait)
            # A little extra, so calls limited together don't all retry together.
            await self._sleep((wait or DEFAULT_RATE_LIMIT_WAIT) + random.random())

    async def complete_json(self, system: str, user: str, schema: JsonSchema) -> str:
        """Return the model's JSON reply, constrained to `schema`."""
        schema_text = json.dumps(schema)
        estimated_tokens = (
            len(system) + len(user) + len(schema_text)
        ) // CHARS_PER_TOKEN + self._expected_completion_tokens
        kwargs = {}
        if self._reasoning_effort:
            kwargs["reasoning_effort"] = self._reasoning_effort
        try:
            await self._request_limiter.acquire()
            await self._token_limiter.acquire(cost=estimated_tokens)
            started = time.perf_counter()
            response = await self._create_waiting_out_short_limits(
                model=self._model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema.get("title", "answer"),
                        "schema": schema,
                        "strict": True,
                    },
                },
                temperature=self._temperature,
                max_completion_tokens=self._max_completion_tokens,
                **kwargs,
            )
        except QuotaUsedUp as error:
            raise LlmQuotaError(str(error)) from error
        except RateLimitExceeded as error:
            raise LlmError(str(error)) from error
        except groq.APIError as error:
            raise LlmError(f"Groq request failed: {error}") from error

        choice = response.choices[0]
        usage = response.usage
        cached = _cached_tokens(usage)
        logger.info(
            "%s answered in %.0f ms (%s prompt, %s cached, + %s completion tokens)",
            self._model,
            (time.perf_counter() - started) * 1000,
            usage.prompt_tokens if usage else "?",
            cached,
            usage.completion_tokens if usage else "?",
        )
        if usage and isinstance(self._token_limiter, RefundableRateLimiter):
            counted = usage.prompt_tokens - cached + usage.completion_tokens
            self._token_limiter.refund(estimated_tokens - counted)
        content = choice.message.content
        if choice.finish_reason != "stop" or not content:
            raise LlmError(
                f"{self._model} gave no complete answer "
                f"(finish reason: {choice.finish_reason})"
            )
        return content


def _cached_tokens(usage: Any) -> int:
    """How many of a call's prompt tokens Groq served from its cache."""
    details = getattr(usage, "prompt_tokens_details", None)
    return getattr(details, "cached_tokens", None) or 0
