"""The `write` command, with only the API and the sandbox replaced."""

import subprocess

import pytest
from test_model import FakeApi

from testverdict import cli, sandbox
from testverdict.agent import Outcome, SetAside
from testverdict.errors import TestverdictError
from testverdict.model import TestCase
from testverdict.sandbox import Coverage, RunResult, TestOutcome

KEPT = "def test_add():\n    assert add(1, 1) == 2\n"
BUG = SetAside(
    "test_sub",
    "possible_bug",
    "It adds.",
    "def test_sub(): ...\n",
    "Subtracts.",
    "E   assert 3 == 1",
)


def outcome(*set_aside, kept=True):
    cases = {"test_add": TestCase(name="test_add", basis="docstring", evidence="Adds.")}
    run = RunResult([TestOutcome("test_add", "passed")], Coverage(4, 4, 0, 0), "")
    return Outcome(KEPT if kept else "", cases if kept else {}, list(set_aside), run)


@pytest.fixture
def run(make_project, monkeypatch):
    root = make_project({"cart.py": "X = 1\n"})
    monkeypatch.setattr(cli, "_client", FakeApi().client)
    monkeypatch.setattr(sandbox, "require_docker", lambda: None)
    monkeypatch.setattr(sandbox, "build_image", lambda *_: "image")
    imported = RunResult([TestOutcome("test_import", "passed")], Coverage(1, 4, 0, 0), "")
    monkeypatch.setattr(sandbox, "measure_import", lambda *_: imported)

    def go(result, *options, answers=()):
        def write_tests(*_, **__):
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(cli, "write_tests", write_tests)
        replies = iter(answers)
        monkeypatch.setattr("builtins.input", lambda _: next(replies))
        return cli.main(["write", str(root / "cart.py"), *options]), root

    return go


def test_kept_tests_are_saved(run, capsys):
    code, root = run(outcome(), "--yes")
    assert code == 0
    assert (root / "tests/test_cart.py").read_text() == KEPT
    assert "+75.0 points" in capsys.readouterr().out


def test_a_possible_bug_is_shown_first_and_changes_the_exit_code(run, capsys):
    code, root = run(outcome(BUG), "--yes")
    assert code == 1
    assert (root / "tests/test_cart.py").read_text() == KEPT
    assert [p.read_text() for p in root.glob(".testverdict/runs/*/possible_bug/test_sub.py")] == [
        BUG.code
    ]
    output = capsys.readouterr().out
    assert output.index("POSSIBLE BUGS") < output.index("Kept:")
    assert "Your files say: Subtracts." in output
    assert "assert 3 == 1" in output


def test_nothing_is_saved_when_nothing_is_kept(run):
    code, root = run(outcome(kept=False), "--yes")
    assert code == 1
    assert not (root / "tests").exists()


def test_nothing_happens_without_consent(run):
    code, root = run(outcome(), answers=["n"])
    assert code == 1
    assert not (root / ".testverdict").exists()


def test_user_can_decline_the_file_after_seeing_it(run):
    _, root = run(outcome(), answers=["y", "n"])
    assert not (root / "tests").exists()


def test_a_failed_run_still_says_what_it_spent(run, capsys):
    code, root = run(TestverdictError("It broke."), "--yes")
    assert code == 2
    assert "Cost:      $0.0000" in capsys.readouterr().err
    assert list(root.glob(".testverdict/runs/*/run.json"))


def test_missing_credentials_are_explained(make_project, monkeypatch, capsys, tmp_path):
    root = make_project({"cart.py": "X = 1\n"})
    monkeypatch.setattr(sandbox, "require_docker", lambda: None)
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert cli.main(["write", str(root / "cart.py")]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_diff_covers_every_changed_module_within_one_limit(run, make_project, capsys, monkeypatch):
    _, root = run(outcome(BUG), "--yes")
    (root / "other.py").write_text("def f():\n    return 1\n")
    (root / "third.py").write_text("def g():\n    return 1\n")
    git = ["git", "-c", "user.name=a", "-c", "user.email=a@example.com", "-C", str(root)]
    subprocess.run([*git, "-c", "commit.gpgsign=false", "commit", "-qm", "x", "--allow-empty"])
    monkeypatch.chdir(root)
    budgets = []

    def write_tests(target, image, model, *_, **__):
        budgets.append((target.focus, model.budget))
        model.spent = 0.25
        if target.import_name == "other":
            raise TestverdictError("It broke.")
        return outcome()

    monkeypatch.setattr(cli, "write_tests", write_tests)
    assert cli.main(["write", "--diff", "HEAD", "--yes"]) == 2
    assert budgets == [(("f",), 1.0), (("g",), 0.75)]
    assert (root / "tests/test_third.py").exists()
    assert "It broke." in capsys.readouterr().err


def test_write_needs_a_module_or_diff(capsys):
    assert cli.main(["write"]) == 2
    assert "--diff" in capsys.readouterr().err


def test_a_stray_enter_asks_again(run):
    code, root = run(outcome(), answers=["", "y", "", "y"])
    assert code == 0
    assert (root / "tests/test_cart.py").exists()


def test_saying_no_says_that_nothing_was_sent(run, capsys):
    run(outcome(), answers=["n"])
    assert "Nothing was sent" in capsys.readouterr().out


def test_tests_without_evidence_are_named_and_labelled(run, capsys):
    unsure = outcome()
    unsure.kept["test_add"].basis = "current_behaviour"
    _, root = run(unsure, "--yes")
    assert "nothing in your files says these are right:\n             test_add" in (
        capsys.readouterr().out
    )
    assert (root / "tests/test_cart.py").read_text().startswith("# Records what the code does now.")
