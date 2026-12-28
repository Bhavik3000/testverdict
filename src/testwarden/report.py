"""Turn results into text for a person, and into files for later."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from testwarden.drafter import DraftResult, Plan
from testwarden.sandbox import RunResult


def summary(baseline: RunResult, result: RunResult) -> str:
    lines = []
    if result.timed_out:
        lines.append("Tests:     stopped, they ran past the time limit")
    elif not result.outcomes:
        lines.append(f"Tests:     none ran (pytest exit code {result.exit_code})")
    else:
        parts = [f"{count} {status}" for status, count in sorted(result.counts.items())]
        lines.append(f"Tests:     {', '.join(parts)}")

    if result.coverage and baseline.coverage:
        before, after = baseline.coverage.percent, result.coverage.percent
        lines.append(
            f"Coverage:  {after:.1f}% of the module's lines and branches "
            f"({after - before:+.1f} points over importing it)"
        )
    else:
        lines.append("Coverage:  not measured")

    for item in result.outcomes:
        if item.status in ("failed", "error"):
            first_line = item.message.splitlines()[0] if item.message else ""
            lines.append(f"  {item.status}: {item.name}: {first_line}"[:200])
    if result.counts["failed"]:
        lines.append("A failed test can mean the test is wrong or your code is. Check it first.")
    return "\n".join(lines)


def save_trace(root: Path, planned: Plan, drafted: DraftResult, result: RunResult) -> Path:
    """Save everything about a run under .testwarden/, which git ignores."""
    home = root / ".testwarden"
    folder = home / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    (home / ".gitignore").write_text("*\n", encoding="utf-8")

    (folder / "prompt.txt").write_text(planned.prompt, encoding="utf-8")
    (folder / "test_draft.py").write_text(drafted.draft.code, encoding="utf-8")
    (folder / "pytest-output.txt").write_text(result.output, encoding="utf-8")
    record = {
        "model": planned.model,
        "cost_usd": drafted.cost,
        "usage": asdict(drafted.usage),
        "cases": [case.model_dump() for case in drafted.draft.cases],
        "outcomes": [asdict(item) for item in result.outcomes],
        "coverage": asdict(result.coverage) if result.coverage else None,
        "timed_out": result.timed_out,
        "exit_code": result.exit_code,
    }
    (folder / "run.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return folder
