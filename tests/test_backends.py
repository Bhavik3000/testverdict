"""--use-plan, with a stand-in for the `claude` program that records how it was called."""

import json
import os
import sys

import pytest

from testverdict import cli, sandbox
from testverdict.backends import OutOfBudget, PlanBackend, Request
from testverdict.errors import TestverdictError
from testverdict.model import Model
from testverdict.project import load_target

REQUEST = Request("claude-sonnet-5-6", "Be brief.", "THE FILES", "THE TASK", {"type": "object"})
ANSWER = {
    "is_error": False,
    "subtype": "success",
    "result": '{"a": 1}',
    "structured_output": {"a": 1},
    "total_cost_usd": 0.0075,
    "usage": {
        "input_tokens": 1000,
        "output_tokens": 500,
        "cache_creation_input_tokens": 200,
        "cache_read_input_tokens": 300,
    },
}
FAILED = ANSWER | {"is_error": True, "structured_output": None}

PROGRAM = """\
#!{python}
import json, os, pathlib, sys
here = pathlib.Path(__file__).parent
if sys.argv[1] == "auth":
    print(json.dumps({{"loggedIn": True, "authMethod": (here / "method").read_text()}}))
else:
    call = {{"args": sys.argv[1:], "stdin": sys.stdin.read(), "env": dict(os.environ),
            "folder": os.listdir()}}
    (here / "call.json").write_text(json.dumps(call))
    print((here / "answer").read_text())
"""

pytestmark = pytest.mark.skipif(os.name == "nt", reason="the stand-in is a Unix script")


@pytest.fixture
def program(tmp_path, monkeypatch):
    folder = tmp_path / "bin"
    folder.mkdir()
    script = folder / "claude"
    script.write_text(PROGRAM.format(python=sys.executable))
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(folder), prepend=os.pathsep)

    def set_up(answer=ANSWER, method="claude.ai"):
        (folder / "method").write_text(method)
        (folder / "answer").write_text(answer if isinstance(answer, str) else json.dumps(answer))
        return folder

    return set_up


def test_the_answer_comes_back_with_what_it_would_have_cost(program):
    folder = program()
    reply = PlanBackend.find().send(REQUEST, 5_000)
    assert json.loads(reply.text) == {"a": 1}
    assert (reply.stop_reason, reply.list_price) == ("end_turn", 0.0075)
    assert reply.usage.prompt_tokens == 1500
    call = json.loads((folder / "call.json").read_text())
    assert call["stdin"] == "THE FILES\n\nTHE TASK"
    assert call["env"]["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "5000"


def test_the_program_gets_no_tools_and_an_empty_folder(program):
    folder = program()
    PlanBackend.find().send(REQUEST, 5_000)
    call = json.loads((folder / "call.json").read_text())
    assert call["args"][call["args"].index("--tools") + 1] == ""
    assert "--safe-mode" in call["args"]
    assert call["folder"] == []


def test_a_paid_key_is_never_passed_on(program, monkeypatch):
    folder = program()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "paid")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")
    PlanBackend.find().send(REQUEST, 5_000)
    env = json.loads((folder / "call.json").read_text())["env"]
    assert not {"ANTHROPIC_API_KEY", "CLAUDE_CODE_USE_BEDROCK"} & set(env)


@pytest.mark.parametrize("method", ["none", "api_key", "api_key_helper"])
def test_a_sign_in_that_is_billed_by_use_is_refused(program, method):
    program(method=method)
    with pytest.raises(TestverdictError, match="not signed in with a plan"):
        PlanBackend.find()


def test_a_missing_program_is_explained(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(TestverdictError, match="Install it"):
        PlanBackend.find()


def test_a_used_up_plan_counts_as_out_of_budget(program):
    program(FAILED | {"api_error_status": 429, "result": "Resets at 3pm."})
    with pytest.raises(OutOfBudget, match="Resets at 3pm"):
        PlanBackend.find().send(REQUEST, 5_000)


@pytest.mark.parametrize("answer", ["", "not json", "[]", {"is_error": False}])
def test_output_it_cannot_read_is_an_error(program, answer):
    program(answer)
    with pytest.raises(TestverdictError, match="no usable answer"):
        PlanBackend.find().send(REQUEST, 5_000)


def test_an_answer_without_the_form_asked_for_is_not_accepted(program):
    program(FAILED | {"subtype": "error_max_structured_output_retries"})
    assert PlanBackend.find().send(REQUEST, 5_000).stop_reason != "end_turn"


def test_the_command_says_that_nothing_is_billed(program, make_project, monkeypatch, capsys):
    program()
    monkeypatch.setattr(sandbox, "require_docker", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: "n")
    root = make_project({"cart.py": "X = 1\n"})
    assert cli.main(["write", str(root / "cart.py"), "--use-plan"]) == 1
    assert "not an API bill" in capsys.readouterr().out


def test_a_run_cut_short_by_the_plan_is_marked(program, make_project):
    program(FAILED | {"api_error_status": 429, "result": "Resets at 3pm."})
    target = load_target(make_project({"cart.py": "X = 1\n"}) / "cart.py")
    model = Model(PlanBackend.find(), "claude-sonnet-5-6", target, [], 1.0)
    with pytest.raises(OutOfBudget):
        model.draft()
    assert model.cut_short
