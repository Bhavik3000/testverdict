"""The two ways to reach a model: an API key, or a plan you are already signed in with."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic

from testverdict.errors import TestverdictError
from testverdict.pricing import Usage, cost

PLAN_SECONDS = 1_200
PLAN_OVERHEAD_TOKENS = 1_500  # what the command line tool adds to each prompt, rounded up


class OutOfBudget(TestverdictError):
    """The next request might cost more than what is left."""


class PlanUsedUp(OutOfBudget):
    """The plan's own limit was reached. Trying again later can work."""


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
    @property
    def billed(self) -> bool: ...

    def count_tokens(self, request: Request) -> int: ...

    def send(self, request: Request, max_tokens: int) -> Reply: ...


@dataclass
class ApiBackend:
    """Uses the Messages API, and pays for it."""

    client: anthropic.Anthropic
    billed: bool = field(default=True, init=False)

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


@dataclass
class PlanBackend:
    """Asks the `claude` program on this computer, which its user has signed in to.

    testverdict never sees the sign-in. The program runs as installed, with no tools, in an empty
    folder, so it can only answer.
    """

    program: str
    billed: bool = field(default=False, init=False)

    @classmethod
    def find(cls) -> PlanBackend:
        # On Windows, npm installs a .cmd wrapper that garbles quoted arguments.
        program = shutil.which("claude.exe" if os.name == "nt" else "claude")
        if program is None:
            raise TestverdictError(
                "--use-plan needs the `claude` program. Install it from "
                "https://code.claude.com/docs/en/setup, then open a new terminal."
            )
        backend = cls(program)
        backend._require_plan()
        return backend

    def _require_plan(self) -> None:
        """Refuse any other kind of sign-in, because those are billed by use."""
        done = self._run(["auth", "status", "--json"], "", _plan_environment(), seconds=60)
        try:
            method = json.loads(done.stdout)["authMethod"]
        except (ValueError, KeyError, TypeError) as error:
            raise TestverdictError(
                "Could not tell how `claude` is signed in. Update it with `claude update`."
            ) from error
        if method not in ("claude.ai", "oauth_token"):
            raise TestverdictError(
                f"`claude` is not signed in with a plan (it reports: {method}). "
                "Run `claude auth login` and choose your subscription."
            )

    def count_tokens(self, request: Request) -> int:
        """A deliberately high guess. The program has no way to count."""
        characters = len(request.system) + len(request.material) + len(request.task)
        return characters // 3 + PLAN_OVERHEAD_TOKENS

    def send(self, request: Request, max_tokens: int) -> Reply:
        arguments = ["-p", "--output-format", "json", "--model", request.model]
        arguments += ["--effort", "medium", "--system-prompt", request.system]
        arguments += ["--json-schema", json.dumps(request.schema), "--tools", ""]
        # Leave out the user's own instructions, hooks, servers and history.
        arguments += ["--safe-mode", "--strict-mcp-config", "--setting-sources", ""]
        arguments += ["--disable-slash-commands", "--no-session-persistence"]
        environment = _plan_environment() | {"CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(max_tokens)}
        prompt = f"{request.material}\n\n{request.task}"
        done = self._run(arguments, prompt, environment, seconds=PLAN_SECONDS)
        try:
            result = json.loads(done.stdout)
            return _plan_reply(result)
        except (ValueError, KeyError, TypeError) as error:
            detail = (done.stderr or done.stdout).strip()[-500:]
            raise TestverdictError(f"`claude` gave no usable answer. {detail}") from error

    def _run(
        self, arguments: list[str], text: str, environment: dict[str, str], seconds: int
    ) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory(prefix="testverdict-") as empty:
            try:
                return subprocess.run(
                    [self.program, *arguments],
                    input=text,
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    cwd=empty,
                    env=environment,
                    timeout=seconds,
                )
            except subprocess.TimeoutExpired as error:
                raise TestverdictError(f"`claude` did not finish in {seconds} seconds.") from error
            except OSError as error:
                raise TestverdictError(f"Could not start `claude`: {error}") from error


def _plan_environment() -> dict[str, str]:
    """Drop every variable that would make `claude` use a paid key or a cloud account instead."""
    return {
        name: value
        for name, value in os.environ.items()
        if not name.upper().startswith(("ANTHROPIC_", "CLAUDE_CODE_USE_"))
    }


def _plan_reply(result: dict[str, Any]) -> Reply:
    counts = result["usage"]
    usage = Usage(
        input_tokens=counts["input_tokens"],
        output_tokens=counts["output_tokens"],
        cache_write_tokens=counts.get("cache_creation_input_tokens") or 0,
        cache_read_tokens=counts.get("cache_read_input_tokens") or 0,
    )
    price = float(result["total_cost_usd"])
    if result.get("structured_output") is not None:
        return Reply(json.dumps(result["structured_output"]), "end_turn", usage, price)

    message = str(result.get("result") or result.get("subtype") or "no reason given")
    if result.get("api_error_status") == 429:
        raise PlanUsedUp(f"Your plan's limit is used up for now. {message}")
    if result.get("api_error") or result.get("api_error_status"):
        raise TestverdictError(f"`claude` stopped: {message}")
    return Reply(message, str(result.get("subtype")), usage, price)
