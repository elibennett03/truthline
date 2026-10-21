"""Fake LLM and pipeline stages, so tests never call real APIs."""

from types import SimpleNamespace

from truthline_backend.pipeline.llm import JsonLlm, JsonSchema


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
