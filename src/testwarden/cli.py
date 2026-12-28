"""The command line."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import anthropic

from testwarden import report, sandbox
from testwarden.agent import write_tests
from testwarden.backends import ApiBackend, Backend, PlanBackend
from testwarden.errors import TestwardenError
from testwarden.model import DEFAULT_MODEL, Model
from testwarden.pricing import PRICES
from testwarden.project import gather_context, load_target


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return int(args.run(args))
    except TestwardenError as error:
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
    parser = argparse.ArgumentParser(prog="testwarden", description=__doc__)
    commands = parser.add_subparsers(required=True)

    write = commands.add_parser("write", help="write tests for a module")
    write.add_argument("module", type=Path, help="the Python file to test")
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
    target = load_target(args.module)
    sandbox.require_docker()
    context = gather_context(target)
    backend: Backend = PlanBackend.find() if args.use_plan else ApiBackend(_client())
    model = Model(backend, args.model, target, context, args.max_cost)

    sent = ", ".join([target.module_path.as_posix(), *(str(item.path) for item in context)])
    print(f"Sends to Anthropic: {sent}")
    if backend.billed:
        print(f"Spends at most ${args.max_cost:.2f} with {args.model}.")
    else:
        print(f"Counts toward your plan's limits, not an API bill. Model: {args.model}.")
        print(f"Stops at about ${args.max_cost:.2f} worth of use at API list prices.")
    if not args.yes and not _confirm("Continue?"):
        return 1

    # Everything that can fail for free happens before the first paid request.
    model.check_budget()
    print("Installing the project in a sandbox...")
    limits = sandbox.Limits(seconds=args.timeout)
    image = sandbox.build_image(target, args.python)
    baseline = sandbox.measure_import(target, image, limits)
    try:
        outcome = write_tests(target, image, model, limits, say=print)
    except TestwardenError as error:
        folder = report.save_trace(target.root, model, None)
        raise TestwardenError(
            f"{error}\n{report.cost_line(model)}\nDetails are in {folder.relative_to(target.root)}."
        ) from error
    folder = report.save_trace(target.root, model, outcome)

    print()
    print(report.summary(baseline, outcome, report.cost_line(model)))
    print(f"Details:   {folder.relative_to(target.root)}")

    if outcome.kept:
        destination = target.suggested_test_path
        if not args.yes:
            print(f"\n{outcome.code}")
        if args.yes or _confirm(f"Save {len(outcome.kept)} tests as {destination}?"):
            path = target.root / destination
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as file:  # never overwrite
                file.write(outcome.code)
            print(f"Saved {destination}.")
    found_bug = any(item.fate == "possible_bug" for item in outcome.set_aside)
    return 0 if outcome.kept and not found_bug else 1


def _check(args: argparse.Namespace) -> int:
    target = load_target(args.module)
    if not args.tests.is_file():
        raise TestwardenError(f"{args.tests} is not a file.")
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
        raise TestwardenError(
            "No Anthropic credentials found. Run `ant auth login` or set ANTHROPIC_API_KEY."
        )
    return client


def _confirm(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False
