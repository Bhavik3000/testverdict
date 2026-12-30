"""Run the benchmark. See bench/README.md.

all    everything that needs the model, in order; carries on where it stopped
run    ask the model for tests, one module at a time (uses your plan or API key)
score  measure the saved tests against planted faults, or the fixed bug (no model needed)
table  print the results as Markdown
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import anthropic

from testverdict import report, sandbox
from testverdict.agent import Settings, write_tests
from testverdict.backends import ApiBackend, Backend, PlanBackend, Reply, Request
from testverdict.errors import Stalled, TestverdictError
from testverdict.model import Model
from testverdict.pricing import PRICES, Usage
from testverdict.project import gather_context

from .catalogue import HERE, PYTHON, Entry, checkout, entries

RESULTS = HERE / "results"
LIMIT = 1.00  # dollars at API list prices, for each module

# What `all` runs: the set, the label, and for a run without triage, whose drafts it starts from.
PLAN = [
    ("modules", "main", None),
    ("bugs", "triage-1", None),
    ("bugs", "blind-1", "triage-1"),
    ("bugs", "triage-2", None),
    ("bugs", "blind-2", "triage-2"),
]


@dataclass
class SavedDraft:
    """Gives a draft from an earlier run, then asks the real model.

    Both versions then start from the same tests, so any difference comes from triage.
    """

    backend: Backend
    first: dict[str, Any] | None

    @property
    def billed(self) -> bool:
        return self.backend.billed

    def count_tokens(self, request: Request) -> int:
        return 0 if self.first else self.backend.count_tokens(request)

    def send(self, request: Request, max_tokens: int) -> Reply:
        if self.first is None:
            return self.backend.send(request, max_tokens)
        saved, self.first = self.first, None
        return Reply(
            saved["answer"], saved["stop_reason"], Usage(**saved["usage"]), saved["list_price_usd"]
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m bench",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(required=True)
    actions = {"all": _all, "run": _run, "score": _score, "table": _table}
    for name, action in actions.items():
        command = commands.add_parser(name)
        command.set_defaults(action=action)
        if name != "all":
            command.add_argument("which", help="a set, such as tuning, or one module")
            command.add_argument("--label", default="main", help="keeps separate attempts apart")
        if name in ("all", "run"):
            command.add_argument("--model", default="claude-sonnet-5-6", choices=list(PRICES))
            command.add_argument("--use-plan", action="store_true")
        if name == "run":
            command.add_argument(
                "--blind-from", metavar="LABEL", help="no triage, starting from that run's drafts"
            )
    args = parser.parse_args()
    try:
        return int(args.action(args))
    except TestverdictError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


def _all(args: argparse.Namespace) -> int:
    failed = 0
    for which, label, blind_from in PLAN:
        print(f"== {which}, {label}")
        args.which, args.label, args.blind_from = which, label, blind_from
        failed |= _run(args)
    print("All runs are done.")
    return failed


def _run(args: argparse.Namespace) -> int:
    chosen = entries(args.which)
    sandbox.require_docker()
    backend: Backend = PlanBackend.find() if args.use_plan else ApiBackend(anthropic.Anthropic())
    settings = Settings(triage=args.blind_from is None)
    failed = False
    for entry in chosen:
        folder = _folder(args.label, entry)
        if (folder / "result.json").exists():
            print(f"{entry.name}: already done")
            continue
        print(f"{entry.name}: running")
        source = backend
        if args.blind_from:
            source = SavedDraft(backend, _draft(_folder(args.blind_from, entry), args.model))
        failed |= not _run_one(entry, folder, source, args.model, settings)
    print(f"Results are in {RESULTS / args.label}.")
    return 1 if failed else 0


def _draft(folder: Path, model: str) -> dict[str, Any]:
    if not (folder / "run.json").exists():
        raise TestverdictError(f"There is no earlier run in {folder} to start from.")
    record = _load(folder / "run.json")
    if record["model"] != model:
        raise TestverdictError(f"The run in {folder} used {record['model']}, not {model}.")
    first: dict[str, Any] = record["requests"][0]
    return first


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
    except Stalled:
        raise  # not the agent's doing, so there is no result to keep
    except TestverdictError as error:
        problem = str(error)
    if model.cut_short:
        # A result from half a run would be unfair to the agent, so it is not kept.
        raise TestverdictError(
            f"Your plan's limit was reached during {entry.name}. Run the same command again "
            "later. Finished modules are kept."
        )
    if not model.log:
        raise TestverdictError(problem or "The model was never asked.")  # not the agent's doing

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
            "testverdict": _version(),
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
        if entry.set == "bugs":
            _save(folder / "score.json", _score_bug(entry, folder))
            continue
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


def _score_bug(entry: Entry, folder: Path) -> dict[str, Any]:
    """Run the saved tests on the fixed module. They were written against the buggy one."""
    target = checkout(entry, hide_tests=False, fixed=True)
    image = sandbox.build_image(target, PYTHON)

    def failing(path: Path) -> list[str]:
        if not path.exists():
            return []
        result = sandbox.run_tests(target, image, path.read_text(encoding="utf-8"))
        if not result.outcomes:
            raise TestverdictError(f"{path} could not run on the fixed version.")
        return sorted({o.test for o in result.outcomes if o.status in ("failed", "error")})

    def passing(fate: str) -> dict[str, bool]:
        return {path.stem: not failing(path) for path in sorted((folder / fate).glob("*.py"))}

    flagged = passing("possible_bug")
    return {
        # Kept tests that passed with the bug and fail without it: they expect the bug.
        "hides_bug": failing(folder / "kept.py"),
        # Reported tests that failed with the bug and pass without it: they found it.
        "found_bug": [name for name, passed in flagged.items() if passed],
        # The rest may be another real bug or a false alarm. A person has to look.
        "to_check": [name for name, passed in flagged.items() if not passed],
        # Tests that would have found the bug, but were not reported as one.
        "undecided": [name for name, passed in passing("undecided").items() if passed],
        "dropped": [name for name, passed in passing("dropped").items() if passed],
    }


def _bug_table(args: argparse.Namespace) -> int:
    print("| Bug | Tests kept | What happened to the bug | Other reports |")
    print("|---|---|---|---|")
    totals: Counter[str] = Counter()
    chosen = [e for e in entries(args.which) if (_folder(args.label, e) / "score.json").exists()]
    for entry in chosen:
        folder = _folder(args.label, entry)
        score = _load(folder / "score.json")
        fate = bug_fate(score)
        totals[fate] += 1
        kept = _load(folder / "result.json")["kept"]
        print(f"| {entry.name} | {kept} | {fate} | {len(score['to_check'])} |")
    print("\n" + ", ".join(f"{fate}: {count} of {len(chosen)}" for fate, count in totals.items()))
    return 0


def bug_fate(score: dict[str, Any]) -> str:
    """The worst thing comes first: a test that expects the bug gives false confidence."""
    fates = {
        "hides_bug": "hidden",
        "found_bug": "reported",
        "undecided": "left to the user",
        "dropped": "thrown away",
    }
    return next((fate for key, fate in fates.items() if score[key]), "not tested")


def _table(args: argparse.Namespace) -> int:
    if all(entry.set == "bugs" for entry in entries(args.which)):
        return _bug_table(args)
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
