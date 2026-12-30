"""Show results on GitHub: a report on the run's page, and marks on the lines that changed.

The text comes from a model that has read the pull request, so it is not trusted. It must not be
able to act as Markdown, HTML or a workflow command.
"""

from __future__ import annotations

import html
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from testverdict import report
from testverdict.agent import Outcome, SetAside
from testverdict.changes import lines_of
from testverdict.errors import TestverdictError
from testverdict.project import Target


@dataclass
class GitHub:
    summary: Path
    output: Path
    root: Path  # the checked-out repository, which file names in marks are relative to
    bugs: int = 0
    marks: list[str] = field(default_factory=list)
    token: str = field(default_factory=lambda: secrets.token_hex(16))

    @classmethod
    def find(cls) -> GitHub:
        names = ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT", "GITHUB_WORKSPACE")
        summary, output, root = (os.environ.get(name) for name in names)
        if not (summary and output and root):
            raise TestverdictError("--github only works inside GitHub Actions.")
        return cls(Path(summary), Path(output), Path(root))

    def start(self) -> None:
        """Stop GitHub from obeying commands in anything printed from here on."""
        print(f"::stop-commands::{self.token}", flush=True)

    def add(self, target: Target, outcome: Outcome, cost: str) -> None:
        bugs = [item for item in outcome.set_aside if item.fate == "possible_bug"]
        self.bugs += len(bugs)
        self.marks += [self._mark(target, item) for item in bugs]
        self._write(markdown(target, outcome, cost))

    def add_note(self, text: str) -> None:
        self._write(f"{_text(text)}\n")

    def finish(self) -> None:
        print(f"::{self.token}::")
        for mark in self.marks:
            print(mark)
        with self.output.open("a", encoding="utf-8") as file:
            file.write(f"possible-bugs={self.bugs}\n")

    def _write(self, text: str) -> None:
        with self.summary.open("a", encoding="utf-8") as file:
            file.write(text + "\n")

    def _mark(self, target: Target, item: SetAside) -> str:
        path = (target.root / target.module_path).resolve()
        where = path.relative_to(self.root.resolve()).as_posix()
        place = f"file={_property(where)},title={_property('Possible bug')}"
        if line := _line(target, item):
            place += f",line={line}"
        return f"::warning {place}::{_data(f'{item.reason}\n\nFound by {item.name}.')}"


def markdown(target: Target, outcome: Outcome, cost: str) -> str:
    groups = {
        fate: [item for item in outcome.set_aside if item.fate == fate]
        for fate in ("possible_bug", "undecided", "dropped")
    }
    lines = [f"## {_text(target.module_path.as_posix())}", ""]
    if target.focus:
        lines += [f"Changed: {', '.join(_text(name) for name in target.focus)}", ""]
    if bugs := groups["possible_bug"]:
        lines += ["### Possible bugs", ""]
        for item in bugs:
            lines += [f"**{_text(item.name)}**", "", _text(item.reason), ""]
            lines += [f"- Your files say: {_text(item.quote)}"]
            lines += [f"- Failure: {_text(report.last_line(item.failure))}", ""]
            lines += _folded("Test", item.code)
    if undecided := groups["undecided"]:
        lines += ["### Failed, and nothing says who is right", ""]
        for item in undecided:
            lines += [f"**{_text(item.name)}**: {_text(item.reason)}", ""]
            lines += _folded("Test", item.code)
    lines += [f"### Kept {report.tests(len(outcome.kept))}", ""]
    if outcome.kept:
        lines += [f"To use them, save this as {_text(target.suggested_test_path.as_posix())}.", ""]
        lines += _folded("Tests", outcome.labelled_code)
    if dropped := groups["dropped"]:
        lines += ["### Dropped", ""]
        lines += [f"- {_text(item.name)}: {_text(item.reason)}" for item in dropped] + [""]
    lines += [_text(" ".join(cost.split())), ""]
    return "\n".join(lines)


def _line(target: Target, item: SetAside) -> int | None:
    """Mark the changed function that the test names, if there is one."""
    used = [n for n in target.focus if re.search(rf"\b{re.escape(n.split('.')[-1])}\b", item.code)]
    lines = lines_of(target.source, tuple((used or list(target.focus))[:1]))
    return min(lines, default=None)


def _folded(title: str, code: str) -> list[str]:
    longest = max((len(run) for run in re.findall("`+", code)), default=0)
    fence = "`" * max(3, longest + 1)
    opening = f"<details><summary>{title}</summary>"
    return [opening, "", f"{fence}python", code.rstrip(), fence, "", "</details>", ""]


def _text(text: str) -> str:
    """Escape everything except code in backticks, where nothing has a meaning."""
    parts = re.split(r"(`[^`]+`)", " ".join(text.split()))
    for index in range(0, len(parts), 2):
        parts[index] = re.sub(r"([\\`*_\[\]|~#])", r"\\\1", html.escape(parts[index], quote=False))
    return "".join(parts)


def _data(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _property(text: str) -> str:
    return _data(text).replace(":", "%3A").replace(",", "%2C")
