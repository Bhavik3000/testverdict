"""Run the benchmark. See bench/README.md.

run    ask the model for tests, one module at a time (uses your plan or API key)
score  measure the saved tests against planted faults (no model needed)
table  print the results as Markdown
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

import anthropic

from testwarden import report, sandbox
from testwarden.agent import Settings, write_tests
from testwarden.backends import ApiBackend, Backend, PlanBackend
from testwarden.errors import TestwardenError
from testwarden.model import Model
from testwarden.pricing import PRICES
from testwarden.project import gather_context

from .catalogue import HERE, PYTHON, Entry, checkout, entries

RESULTS = HERE / "results"
LIMIT = 1.00  # dollars at API list prices, for each module


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m bench",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(required=True)
    for name, action in (("run", _run), ("score", _score), ("table", _table)):
        command = commands.add_parser(name)
        command.add_argument("which", help="a set, such as tuning, or one module")
        command.add_argument("--label", default="main", help="keeps separate attempts apart")
        command.set_defaults(action=action)
        if name == "run":
            command.add_argument("--model", default="claude-sonnet-5-6", choices=list(PRICES))
            command.add_argument("--use-plan", action="store_true")
            command.add_argument("--no-triage", action="store_true", help="repair blindly")
    args = parser.parse_args()
    try:
        return int(args.action(args))
    except TestwardenError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    chosen = entries(args.which)
    sandbox.require_docker()
    backend: Backend = PlanBackend.find() if args.use_plan else ApiBackend(anthropic.Anthropic())
    settings = Settings(triage=not args.no_triage)
    failed = False
    for entry in chosen:
        folder = _folder(args.label, entry)
        if (folder / "result.json").exists():
            print(f"{entry.name}: already done")
            continue
        print(f"{entry.name}: running")
        failed |= not _run_one(entry, folder, backend, args.model, settings)
    print(f"Results are in {RESULTS / args.label}.")
    return 1 if failed else 0


def _run_one(
    entry: Entry, folder: Path, backend: Backend, model_name: str, settings: Settings
) -> bool:
    target = checkout(entry, hide_tests=True)
    model = Model(backend, model_name, target, gather_context(target), LIMIT)
    limits = sandbox.Limits()
    image = sandbox.build_image(target, PYTHON)
    baseline = sandbox.measure_import(target, image, limits)
    outcome, problem = None, None
    try:
        outcome = write_tests(target, image, model, limits, settings, lambda s: print(f"  {s}"))
    except TestwardenError as error:
        problem = str(error)
    if model.cut_short:
        # A result from half a run would be unfair to the agent, so it is not kept.
        raise TestwardenError(
            f"Your plan's limit was reached during {entry.name}. Run the same command again "
            "later. Finished modules are kept."
        )
    if not model.log:
        raise TestwardenError(problem or "The model was never asked.")  # not the agent's doing

    if folder.exists():
        shutil.rmtree(folder)
    folder.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(report.save_trace(target.root, model, outcome), folder)
    final = outcome.final_run if outcome else None
    _save(
        folder / "result.json",
        {
            "entry": asdict(entry),
            "model": model_name,
            "settings": asdict(settings),
            "testwarden": _version(),
            "error": problem,
            "kept": len(outcome.kept) if outcome else 0,
            "recorded": len(outcome.recorded) if outcome else 0,
            "set_aside": {s.name: s.fate for s in outcome.set_aside} if outcome else {},
            "coverage_before": baseline.coverage.percent if baseline.coverage else None,
            "coverage": final.coverage.percent if final and final.coverage else None,
            "requests": len(model.log),
            "tokens": sum(sum(step["usage"].values()) for step in model.log),
            "list_price_usd": model.spent,
        },
    )
    print(f"  kept {len(outcome.kept) if outcome else 0} tests" if outcome else f"  {problem}")
    return problem is None


def _score(args: argparse.Namespace) -> int:
    from .scoring import caught, faults

    sandbox.require_docker()
    for entry in entries(args.which):
        folder = _folder(args.label, entry)
        if not (folder / "result.json").exists() or (folder / "score.json").exists():
            continue
        print(f"{entry.name}: scoring")
        target = checkout(entry, hide_tests=False)
        image = sandbox.build_image(target, PYTHON)
        tried = faults(target.source)
        suites = {"own": (target.root / entry.own_tests).read_text(encoding="utf-8")}
        if (folder / "kept.py").exists():
            suites["generated"] = (folder / "kept.py").read_text(encoding="utf-8")
        score: dict[str, Any] = {"faults": [f"line {f.line}: {f.description}" for f in tried]}
        for name, code in suites.items():
            result = sandbox.run_tests(target, image, code)
            coverage = result.coverage.percent if result.coverage else None
            score[name] = {
                "tests": len({outcome.test for outcome in result.outcomes}),
                "coverage": coverage,
                "caught": caught(target, image, code, tried),
            }
        _save(folder / "score.json", score)
    return _table(args)


def _table(args: argparse.Namespace) -> int:
    rows = []
    for entry in entries(args.which):
        folder = _folder(args.label, entry)
        if (folder / "result.json").exists():
            score = folder / "score.json"
            rows.append(
                table_row(_load(folder / "result.json"), _load(score) if score.exists() else {})
            )
    print("| Module | Kept | Possible bugs | Coverage | Faults caught | Own tests catch | Cost* |")
    print("|---|---|---|---|---|---|---|")
    print("\n".join(rows))
    print("\n\\* What the tokens would cost at API list prices.")
    return 0


def table_row(result: dict[str, Any], score: dict[str, Any]) -> str:
    def share(suite: str) -> str:
        if not score:
            return "not scored"
        hits = score.get(suite, {}).get("caught", [])
        return f"{sum(hits)} of {len(score['faults'])}"

    bugs = list(result["set_aside"].values()).count("possible_bug")
    coverage = "none" if result["coverage"] is None else f"{result['coverage']:.1f}%"
    cells = [
        result["entry"]["name"], str(result["kept"]), str(bugs), coverage,
        share("generated"), share("own"), f"${result['list_price_usd']:.2f}",
    ]  # fmt: skip
    return f"| {' | '.join(cells)} |"


def _folder(label: str, entry: Entry) -> Path:
    return RESULTS / label / entry.name


def _version() -> str:
    done = subprocess.run(
        ["git", "describe", "--always", "--dirty"], cwd=HERE, capture_output=True, text=True
    )
    return done.stdout.strip()


def _load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _save(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
