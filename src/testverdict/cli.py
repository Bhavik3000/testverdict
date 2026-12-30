"""The command line."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import anthropic

from testverdict import report, sandbox
from testverdict.agent import write_tests
from testverdict.backends import ApiBackend, Backend, PlanBackend
from testverdict.changes import find_changes
from testverdict.errors import TestverdictError
from testverdict.github import GitHub
from testverdict.model import DEFAULT_MODEL, Model
from testverdict.pricing import PRICES
from testverdict.project import Target, gather_context, load_target


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return int(args.run(args))
    except TestverdictError as error:
        print(f"error: {error}", file=sys.stderr)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        print("error: The Anthropic API did not accept your credentials.", file=sys.stderr)
    except anthropic.APIStatusError as error:
        print(f"error: Anthropic API error {error.status_code}: {error.message}", file=sys.stderr)
    except anthropic.APIConnectionError:
        print("error: Could not reach the Anthropic API.", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
    return 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="testverdict", description=__doc__)
    commands = parser.add_subparsers(required=True)

    write = commands.add_parser("write", help="write tests for a module")
    write.add_argument("module", type=Path, nargs="?", help="the Python file to test")
    write.add_argument(
        "--diff", metavar="BASE", help="test only functions changed since this branch left BASE"
    )
    write.add_argument("--model", default=DEFAULT_MODEL, choices=list(PRICES))
    write.add_argument(
        "--max-cost", type=float, default=1.00, metavar="USD", help="spending limit (default 1.00)"
    )
    write.add_argument(
        "--use-plan",
        action="store_true",
        help="for your own use: ask the `claude` program you are signed in to, instead of the API",
    )
    write.add_argument(
        "--yes",
        action="store_true",
        help="don't ask questions; save the tests that pass every check",
    )
    write.add_argument(
        "--github", action="store_true", help="in GitHub Actions: show the results on the run"
    )
    write.set_defaults(run=_write)

    check = commands.add_parser(
        "check", help="run an existing test file in the sandbox (no API key needed)"
    )
    check.add_argument("module", type=Path, help="the Python file being tested")
    check.add_argument("tests", type=Path, help="the test file to run")
    check.set_defaults(run=_check)

    for command in (write, check):
        command.add_argument("--python", help="Python version in the sandbox, such as 3.12")
        command.add_argument("--timeout", type=int, default=120, metavar="SECONDS")
    return parser


def _write(args: argparse.Namespace) -> int:
    if not args.github:
        return _write_all(args, None)
    github = GitHub.find()
    github.start()
    try:
        return _write_all(args, github)
    except TestverdictError as error:
        github.add_note(f"Error: {error}")
        print(f"error: {error}", file=sys.stderr, flush=True)  # before GitHub obeys commands again
        return 2
    finally:
        github.finish()


def _write_all(args: argparse.Namespace, github: GitHub | None) -> int:
    targets = _targets(args)
    if not targets:
        print("No changed functions to test.")
        if github:
            github.add_note("No changed functions to test.")
        return 0
    sandbox.require_docker()
    backend: Backend = PlanBackend.find() if args.use_plan else ApiBackend(_client())

    for target in targets:
        if target.focus:
            print(f"Changed in {target.module_path.as_posix()}: {', '.join(target.focus)}")
    sent = {
        item.as_posix(): None
        for target in targets
        for item in (target.module_path, *(found.path for found in gather_context(target)))
    }
    print(f"Sends to Anthropic: {', '.join(sent)}")
    if backend.billed:
        print(f"Spends at most ${args.max_cost:.2f} with {args.model}.")
    else:
        print(f"Counts toward your plan's limits, not an API bill. Model: {args.model}.")
        print(f"Stops at about ${args.max_cost:.2f} worth of use at API list prices.")
    if not args.yes and not _confirm("Continue?"):
        print("Stopped. Nothing was sent.")
        return 1

    if len(targets) == 1:
        return _write_one(args, _model(args, backend, targets[0], args.max_cost), github)

    code, spent = 0, 0.0
    for target in targets:
        print(f"\n=== {target.module_path.as_posix()} ===")
        model = _model(args, backend, target, args.max_cost - spent)
        try:
            code = max(code, _write_one(args, model, github))
        except TestverdictError as error:  # the other modules may still work
            print(f"error: {error}", file=sys.stderr)
            if github:
                github.add_note(f"{target.module_path.as_posix()}: {error}")
            code = 2
        spent += model.spent
    return code


def _targets(args: argparse.Namespace) -> list[Target]:
    if args.diff is None:
        if args.module is None:
            raise TestverdictError("Name a module to test, or use --diff to test what changed.")
        return [load_target(args.module)]
    if args.module and not args.module.is_file():
        raise TestverdictError(f"{args.module} is not a Python file.")
    folder = args.module.resolve().parent if args.module else Path.cwd()
    changes = find_changes(args.diff, folder, args.module)
    for reason in changes.skipped:
        print(f"Skipped {reason}")
    return changes.targets


def _model(args: argparse.Namespace, backend: Backend, target: Target, budget: float) -> Model:
    return Model(backend, args.model, target, gather_context(target), budget)


def _write_one(args: argparse.Namespace, model: Model, github: GitHub | None) -> int:
    target = model.target
    # Everything that can fail for free happens before the first paid request.
    model.check_budget()
    print("Installing the project in a sandbox...")
    limits = sandbox.Limits(seconds=args.timeout)
    image = sandbox.build_image(target, args.python)
    baseline = sandbox.measure_import(target, image, limits)
    try:
        outcome = write_tests(target, image, model, limits, say=print)
    except TestverdictError as error:
        folder = report.save_trace(target.root, model, None)
        raise TestverdictError(
            f"{error}\n{report.cost_line(model)}\nDetails are in {folder.relative_to(target.root)}."
        ) from error
    folder = report.save_trace(target.root, model, outcome)
    found_bug = any(item.fate == "possible_bug" for item in outcome.set_aside)

    print()
    print(report.summary(target, baseline, outcome, report.cost_line(model)))
    print(f"Details:   {folder.relative_to(target.root)}")
    if github:
        github.add(target, outcome, report.cost_line(model))
    if found_bug:
        print(f"Bug tests: {(folder / 'possible_bug').relative_to(target.root)}")

    if outcome.kept:
        destination = target.suggested_test_path
        if not args.yes:
            print(f"\n{outcome.labelled_code}")
        if args.yes or _confirm(f"Save {report.tests(len(outcome.kept))} as {destination}?"):
            path = target.root / destination
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as file:  # never overwrite
                file.write(outcome.labelled_code)
            print(f"Saved {destination}.")
        else:
            print(f"Not saved. There is a copy in {folder.relative_to(target.root)}.")
    return 0 if outcome.kept and not found_bug else 1


def _check(args: argparse.Namespace) -> int:
    target = load_target(args.module)
    if not args.tests.is_file():
        raise TestverdictError(f"{args.tests} is not a file.")
    sandbox.require_docker()
    limits = sandbox.Limits(seconds=args.timeout)
    image = sandbox.build_image(target, args.python)
    baseline = sandbox.measure_import(target, image, limits)
    result = sandbox.run_tests(target, image, args.tests.read_text(encoding="utf-8"), limits)
    print(report.run_summary(baseline, result))
    if not result.outcomes:
        print(result.output)
    return 0 if result.all_passed else 1


def _client() -> anthropic.Anthropic:
    client = anthropic.Anthropic()
    if not (client.api_key or client.auth_token or client.credentials):
        raise TestverdictError(
            "No Anthropic credentials found. Run `ant auth login` or set ANTHROPIC_API_KEY."
        )
    return client


def _confirm(question: str) -> bool:
    """Ask until the answer is clear, so that a stray Enter doesn't end the run."""
    while True:
        try:
            answer = input(f"{question} Type y or n, then press Enter: ").strip().lower()
        except EOFError:
            return False
        if answer in ("y", "yes", "n", "no"):
            return answer.startswith("y")
