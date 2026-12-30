"""How the agent reaches a model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import anthropic

from testverdict.errors import TestverdictError
from testverdict.pricing import Usage, cost


class OutOfBudget(TestverdictError):
    """The next request might cost more than what is left."""


@dataclass(frozen=True)
class Request:
    model: str
    system: str
    material: str  # the same in every request, so it can be cached
    task: str
    schema: dict[str, Any]


@dataclass(frozen=True)
class Reply:
    text: str
    stop_reason: str | None
    usage: Usage
    list_price: float


class Backend(Protocol):
    def count_tokens(self, request: Request) -> int: ...

    def send(self, request: Request, max_tokens: int) -> Reply: ...


@dataclass
class ApiBackend:
    """Uses the Messages API, and pays for it."""

    client: anthropic.Anthropic

    def count_tokens(self, request: Request) -> int:
        return self.client.messages.count_tokens(**_api_arguments(request)).input_tokens

    def send(self, request: Request, max_tokens: int) -> Reply:
        with self.client.messages.stream(
            **_api_arguments(request), max_tokens=max_tokens
        ) as stream:
            message = stream.get_final_message()
        usage = Usage(
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
            cache_write_tokens=message.usage.cache_creation_input_tokens or 0,
            cache_read_tokens=message.usage.cache_read_input_tokens or 0,
        )
        text = "".join(block.text for block in message.content if block.type == "text")
        return Reply(text, message.stop_reason, usage, cost(request.model, usage))


def _api_arguments(request: Request) -> dict[str, Any]:
    files = {
        "type": "text",
        "text": request.material,
        "cache_control": {"type": "ephemeral"},
    }
    return {
        "model": request.model,
        "system": request.system,
        "messages": [{"role": "user", "content": [files, {"type": "text", "text": request.task}]}],
        "output_config": {
            "effort": "medium",
            "format": {"type": "json_schema", "schema": request.schema},
        },
    }
