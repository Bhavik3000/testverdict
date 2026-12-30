"""What GitHub is told, and that text from the model can't do anything there."""

from dataclasses import replace

import pytest

from testverdict import cli
from testverdict.agent import Outcome, SetAside
from testverdict.errors import TestverdictError
from testverdict.github import GitHub, markdown
from testverdict.project import load_target

SOURCE = 'def add(a, b):\n    """Adds."""\n    return a + b\n\n\ndef sub(a, b):\n    return a + b\n'
BUG = SetAside(
    "test_sub",
    "possible_bug",
    "It `adds`.",
    "def test_sub():\n    assert sub(3, 1) == 2\n",
    "Subtracts.",
)


@pytest.fixture
def target(make_project):
    root = make_project({"pkg/cart.py": SOURCE})
    return replace(load_target(root / "pkg/cart.py"), focus=("add", "sub"))


@pytest.fixture
def github(target, tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    monkeypatch.setenv("GITHUB_WORKSPACE", str(target.root))
    return GitHub.find()


def test_a_bug_is_marked_on_the_function_it_is_in(github, target, capsys):
    github.start()
    github.add(target, Outcome("", {}, [BUG], None), "Cost: $0.01")
    github.finish()
    lines = capsys.readouterr().out.splitlines()
    assert lines[:2] == [f"::stop-commands::{github.token}", f"::{github.token}::"]
    assert lines[2].startswith("::warning file=pkg/cart.py,title=Possible bug,line=7::It `adds`.")
    assert github.output.read_text() == "possible-bugs=1\n"
    assert "Possible bugs" in github.summary.read_text()


def test_text_from_the_model_stays_text(github, target, capsys):
    reason = "Bad.\n::error::x\n# Heading <img src=x> [a](https://example.com) @someone"
    bug = replace(BUG, reason=reason, code='def test_sub():\n    """```\n    </details>"""\n')
    github.add(target, Outcome("", {}, [bug], None), "")
    github.finish()
    assert not [line for line in capsys.readouterr().out.splitlines() if line.startswith("::error")]
    text = github.summary.read_text()
    assert "<img" not in text
    assert "[a](" not in text
    assert "\n# Heading" not in text
    assert "````python" in text


def test_dropped_and_undecided_tests_are_listed(target):
    aside = [replace(BUG, fate="undecided", name="test_a"), replace(BUG, fate="dropped", name="b")]
    text = markdown(target, Outcome("", {}, aside, None), "")
    assert (
        text.index("nothing says who is right") < text.index("Kept 0 tests") < text.index("Dropped")
    )


def test_it_needs_github(monkeypatch):
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    with pytest.raises(TestverdictError, match="inside GitHub Actions"):
        GitHub.find()


def test_an_error_is_shown_too(github, monkeypatch, capsys):
    def fail(*_):
        raise TestverdictError("It broke.")

    monkeypatch.setattr(cli, "_targets", fail)
    assert cli.main(["write", "--diff", "main", "--github"]) == 2
    assert "Error: It broke." in github.summary.read_text()
    assert "It broke." in capsys.readouterr().err
