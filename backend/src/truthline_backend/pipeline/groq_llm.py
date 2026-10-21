"""LLM provider priority 1: Groq's hosted `openai/gpt-oss-120b` (AGENTS.md 2.1)."""

import json
import logging
import time
from typing import Literal

import groq
from groq import AsyncGroq

from truthline_backend.config import get_settings
from truthline_backend.pipeline.llm import JsonLlm, JsonSchema, LlmError
from truthline_backend.rate_limit import (
    RateLimit,
    RateLimiter,
    RateLimitExceeded,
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
# included, measured 20-170 tokens).
CHARS_PER_TOKEN = 4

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


class GroqJsonLlm(JsonLlm):
    """Calls a Groq chat model with strict structured outputs.

    Strict mode makes Groq constrain the reply to the schema, so it is valid
    JSON in the right shape (Groq still rejects the odd generation with a
    400, which becomes an `LlmError` like any other failure).

    Requests are throttled to stay under Groq's limits: each call takes one
    request and its estimated tokens from the shared limiters. If a quota is
    used up for longer than the limiter will wait, or Groq still answers 429
    after the SDK's retries, the call fails with `LlmError`.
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
            response = await self._client.chat.completions.create(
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
        except RateLimitExceeded as error:
            raise LlmError(str(error)) from error
        except groq.APIError as error:
            raise LlmError(f"Groq request failed: {error}") from error

        choice = response.choices[0]
        usage = response.usage
        logger.info(
            "%s answered in %.0f ms (%s prompt + %s completion tokens)",
            self._model,
            (time.perf_counter() - started) * 1000,
            usage.prompt_tokens if usage else "?",
            usage.completion_tokens if usage else "?",
        )
        content = choice.message.content
        if choice.finish_reason != "stop" or not content:
            raise LlmError(
                f"{self._model} gave no complete answer "
                f"(finish reason: {choice.finish_reason})"
            )
        return content
