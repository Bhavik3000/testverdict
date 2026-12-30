"""Turn results into text for a person, and into files for later."""

from __future__ import annotations

import json
import textwrap
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from testverdict.agent import Outcome, SetAside
from testverdict.changes import lines_of
from testverdict.model import Model
from testverdict.project import Target
from testverdict.sandbox import RunResult


def summary(target: Target, baseline: RunResult, outcome: Outcome, cost: str) -> str:
    """The report at the end of `write`. Possible bugs come first: they matter most."""
    groups = {
        fate: [item for item in outcome.set_aside if item.fate == fate]
        for fate in ("possible_bug", "undecided", "dropped")
    }
    lines = []
    if groups["possible_bug"]:
        lines.append("POSSIBLE BUGS IN YOUR CODE")
        for item in groups["possible_bug"]:
            lines += [f"  {item.name}", f"    Your files say: {_one_line(item.quote)}"]
            lines += [*_wrapped(item.reason), f"    Failure: {last_line(item.failure)}"]
        lines.append("")
    if groups["undecided"]:
        lines.append("FAILED, AND NOTHING SAYS WHO IS RIGHT")
        lines += [f"  {item.name}: {_one_line(item.reason)}" for item in groups["undecided"]]
        lines.append("")
    if groups["dropped"]:
        lines.append("DROPPED")
        lines += [f"  {item.name}: {_one_line(item.reason)}" for item in groups["dropped"]]
        lines.append("")

    recorded = outcome.recorded
    note = ", but nothing in your files says these are right:" if recorded else ""
    lines.append(f"Kept:      {tests(len(outcome.kept))}{note}")
    lines += [f"             {name}" for name in recorded]
    if outcome.unchecked:
        lines.append(f"           {len(outcome.unchecked)} were not checked against planted faults")
    lines.append(_coverage_line(baseline, outcome.final_run, lines_of(target.source, target.focus)))
    lines.append(cost)
    return "\n".join(lines)


def tests(count: int) -> str:
    return "1 test" if count == 1 else f"{count} tests"


def cost_line(model: Model) -> str:
    if model.backend.billed:
        return f"Cost:      ${model.spent:.4f}"
    return f"Cost:      no API bill; the same use is about ${model.spent:.4f} at API list prices"


def run_summary(baseline: RunResult, result: RunResult) -> str:
    """The report for `check`."""
    lines = []
    if result.timed_out:
        lines.append("Tests:     stopped, they ran past the time limit")
    elif not result.outcomes:
        lines.append(f"Tests:     none ran (pytest exit code {result.exit_code})")
    else:
        parts = [f"{count} {status}" for status, count in sorted(result.counts.items())]
        lines.append(f"Tests:     {', '.join(parts)}")
    lines.append(_coverage_line(baseline, result))
    for item in result.outcomes:
        if item.status in ("failed", "error"):
            lines.append(f"  {item.status}: {item.name}: {_one_line(item.message)}")
    return "\n".join(lines)


def save_trace(root: Path, model: Model, outcome: Outcome | None) -> Path:
    """Save everything about a run under .testverdict/, which git ignores."""
    home = root / ".testverdict"
    folder = home / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    (home / ".gitignore").write_text("*\n", encoding="utf-8")

    record = {
        "model": model.name,
        "billed": model.backend.billed,
        "list_price_usd": model.spent,
        "material": model.material,
        "requests": model.log,
        "kept": [case.model_dump() for case in outcome.kept.values()] if outcome else None,
        "unchecked": sorted(outcome.unchecked) if outcome else None,
        "set_aside": [asdict(item) for item in outcome.set_aside] if outcome else None,
    }
    (folder / "run.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    if outcome:
        if outcome.kept:
            (folder / "kept.py").write_text(outcome.labelled_code, encoding="utf-8")
        for item in outcome.set_aside:
            _save_alone(folder, item)
    return folder


def _save_alone(folder: Path, item: SetAside) -> None:
    place = folder / item.fate
    place.mkdir(exist_ok=True)
    (place / f"{item.name}.py").write_text(item.code, encoding="utf-8")


def _coverage_line(
    baseline: RunResult, result: RunResult | None, focus: frozenset[int] = frozenset()
) -> str:
    if not (result and result.coverage and baseline.coverage):
        return "Coverage:  not measured"
    if focus:
        share = result.coverage.percent_of(focus)
        return f"Coverage:  {share:.1f}% of the lines in the changed functions"
    before, after = baseline.coverage.percent, result.coverage.percent
    return (
        f"Coverage:  {after:.1f}% of the module's lines and branches "
        f"({after - before:+.1f} points over importing it)"
    )


def _wrapped(text: str) -> list[str]:
    indent = " " * 4
    return textwrap.wrap(
        " ".join(text.split()), 100, initial_indent=indent, subsequent_indent=indent
    )


def _one_line(text: str) -> str:
    joined = " ".join(text.split())
    return joined if len(joined) <= 200 else joined[:197] + "..."


def last_line(text: str) -> str:
    """pytest puts the error itself on the last lines that start with E."""
    errors = [line[1:] for line in text.splitlines() if line.startswith("E ")]
    return _one_line(errors[0] if errors else text)
