"""The whole `write` command, with only the API and Docker replaced."""

import pytest
from test_drafter import GOOD_DRAFT, FakeApi

from testwarden import cli, sandbox
from testwarden.sandbox import Coverage, RunResult, TestOutcome


@pytest.fixture
def run(make_project, monkeypatch):
    root = make_project({"cart.py": "X = 1\n"})
    monkeypatch.setattr(cli, "_client", FakeApi().client)
    monkeypatch.setattr(sandbox, "require_docker", lambda: None)
    monkeypatch.setattr(sandbox, "build_image", lambda *_: "image")
    imported = RunResult([TestOutcome("test_import", "passed")], Coverage(1, 4, 0, 0), "")
    monkeypatch.setattr(sandbox, "measure_import", lambda *_: imported)

    def go(status, *options, answers=()):
        result = RunResult(
            [TestOutcome("test_add", status, "assert 1 == 2")],
            Coverage(4, 4, 0, 0),
            "",
            exit_code=int(status != "passed"),
        )
        monkeypatch.setattr(sandbox, "run_tests", lambda *_: result)
        replies = iter(answers)
        monkeypatch.setattr("builtins.input", lambda _: next(replies))
        return cli.main(["write", str(root / "cart.py"), *options]), root

    return go


def test_passing_tests_are_saved(run, capsys):
    code, root = run("passed", "--yes")
    assert code == 0
    assert (root / "tests/test_cart.py").read_text() == GOOD_DRAFT["code"]
    assert "+75.0 points" in capsys.readouterr().out


def test_failing_tests_are_reported_and_kept_as_a_draft(run, capsys):
    code, root = run("failed", "--yes")
    assert code == 1
    assert not (root / "tests/test_cart.py").exists()
    assert [p.read_text() for p in root.glob(".testwarden/runs/*/test_draft.py")] == [
        GOOD_DRAFT["code"]
    ]
    output = capsys.readouterr().out
    assert "failed: test_add" in output
    assert "or your code is" in output


def test_nothing_happens_without_consent(run):
    code, root = run("passed", answers=["n"])
    assert code == 1
    assert not (root / ".testwarden").exists()


def test_user_can_decline_the_file_after_seeing_it(run):
    code, root = run("passed", answers=["y", "y", "n"])
    assert code == 0
    assert not (root / "tests").exists()


def test_missing_credentials_are_explained(make_project, monkeypatch, capsys, tmp_path):
    root = make_project({"cart.py": "X = 1\n"})
    monkeypatch.setattr(sandbox, "require_docker", lambda: None)
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert cli.main(["write", str(root / "cart.py")]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err
