"""A chat model that answers in JSON, so LLM stages don't depend on a provider.

The LLM provider is one of the things the team compares (AGENTS.md section
4.3), so the LLM stages only talk to this interface and each provider is a
subclass in its own module, like the stage options.
"""

from abc import ABC, abstractmethod
from typing import Any

JsonSchema = dict[str, Any]


class LlmError(RuntimeError):
    """The LLM call failed or gave no usable answer."""


class LlmQuotaError(LlmError):
    """The provider's quota is used up for a long while, such as a daily limit.

    Unlike other failures, this will happen to every call for now.
    """


class JsonLlm(ABC):
    """A chat model that replies with JSON matching a schema."""

    @abstractmethod
    async def complete_json(self, system: str, user: str, schema: JsonSchema) -> str:
        """Return the model's reply to `user`: JSON text meant to match `schema`.

        `schema` is a JSON Schema, such as a Pydantic model's
        `model_json_schema()`. The reply isn't checked against it here, since
        callers parse it with their own model. Raises `LlmError` if the call
        fails, or `LlmQuotaError` if the quota is used up.
        """
