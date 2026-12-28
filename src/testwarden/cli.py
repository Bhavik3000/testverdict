"""The command line."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import anthropic

from testwarden import drafter, report, sandbox
from testwarden.errors import TestwardenError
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
    write.add_argument("--model", default=drafter.DEFAULT_MODEL, choices=list(PRICES))
    write.add_argument(
        "--max-cost", type=float, default=1.00, metavar="USD", help="spending limit (default 1.00)"
    )
    write.add_argument(
        "--yes",
        action="store_true",
        help="don't ask questions; save the file only if every test passes",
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
    client = _client()

    context = gather_context(target)
    prompt = drafter.build_prompt(target, context)
    sent = ", ".join([target.module_path.as_posix(), *(str(item.path) for item in context)])
    print(f"Sends to the Anthropic API: {sent}")
    if not args.yes and not _confirm("Continue?"):
        return 1

    planned = drafter.plan(client, args.model, prompt, args.max_cost)
    print(f"Costs at most ${planned.most_it_can_cost:.2f} with {args.model}.")
    if not args.yes and not _confirm("Write the tests?"):
        return 1

    # Everything that can fail for free happens before the paid request.
    print("Installing the project in a sandbox...")
    limits = sandbox.Limits(seconds=args.timeout)
    image = sandbox.build_image(target, args.python)
    baseline = sandbox.measure_import(target, image, limits)

    print("Writing tests...")
    drafted = drafter.draft(client, planned)
    print("Running them...")
    result = sandbox.run_tests(target, image, drafted.draft.code, limits)
    trace = report.save_trace(target.root, planned, drafted, result)

    print()
    print(report.summary(baseline, result))
    print(f"Cost:      ${drafted.cost:.4f}")
    print(f"Details:   {trace.relative_to(target.root)}")

    destination = target.suggested_test_path
    if args.yes:
        save = result.all_passed
    else:
        print(f"\n{drafted.draft.code}")
        save = _confirm(f"Save as {destination}?")
    if save:
        path = target.root / destination
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as file:  # never overwrite
            file.write(drafted.draft.code)
        print(f"Saved {destination}.")
    else:
        print(f"Not saved. The draft is in {trace.relative_to(target.root)}/test_draft.py.")
    return 0 if result.all_passed else 1


def _check(args: argparse.Namespace) -> int:
    target = load_target(args.module)
    if not args.tests.is_file():
        raise TestwardenError(f"{args.tests} is not a file.")
    sandbox.require_docker()
    limits = sandbox.Limits(seconds=args.timeout)
    image = sandbox.build_image(target, args.python)
    baseline = sandbox.measure_import(target, image, limits)
    result = sandbox.run_tests(target, image, args.tests.read_text(encoding="utf-8"), limits)
    print(report.summary(baseline, result))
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
