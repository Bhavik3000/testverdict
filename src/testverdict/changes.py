"""Find the functions that a branch added or changed."""

from __future__ import annotations

import ast
import subprocess
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from testverdict.errors import TestverdictError
from testverdict.project import Target, load_target

NOT_SOURCE = {"conftest.py", "setup.py", "noxfile.py"}


@dataclass(frozen=True)
class Changes:
    targets: list[Target]  # each with its changed functions in `focus`
    skipped: list[str]  # changed files that can't be tested this way, and why


def find_changes(base: str, folder: Path, only: Path | None = None) -> Changes:
    """Compare the files as they are now with where this branch left `base`.

    Uncommitted and new files count. Functions are compared by meaning, so comments and formatting
    don't.
    """
    top = Path(_git(folder, "rev-parse", "--show-toplevel").strip())
    start = _git(top, "merge-base", base, "HEAD").strip()

    targets, skipped = [], []
    for name, old_name in sorted(_changed_files(top, start).items()):
        path = top / name
        if _is_test(name) or (only and path.resolve() != only.resolve()):
            continue
        try:
            new = path.read_text(encoding="utf-8")
            old = _git(top, "show", f"{start}:{old_name}") if old_name else ""
            focus, elsewhere = _compare(old, new)
            if focus:
                targets.append(replace(load_target(path), focus=focus))
            elif elsewhere:
                skipped.append(f"{name}: changed only outside its functions")
        except (SyntaxError, UnicodeDecodeError):
            skipped.append(f"{name}: could not be read as Python")
        except TestverdictError as error:
            skipped.append(f"{name}: {error}")
    return Changes(targets, skipped)


def _changed_files(top: Path, start: str) -> dict[str, str | None]:
    """Changed Python files, each with its name at the start of the branch if it had one."""
    fields = _git(top, "diff", "--name-status", "-z", "-M", "--diff-filter=AMR", start).split("\0")
    found: dict[str, str | None] = {}
    rest = iter(fields)
    for status in rest:
        if not status:
            break
        old_name = next(rest)
        name = next(rest) if status.startswith("R") else old_name
        found[name] = None if status == "A" else old_name
    for name in _git(top, "ls-files", "-z", "--others", "--exclude-standard").split("\0"):
        found.setdefault(name, None)
    return {name: old for name, old in found.items() if name.endswith(".py")}


def _is_test(name: str) -> bool:
    path = PurePosixPath(name)
    return (
        path.name in NOT_SOURCE
        or path.name.startswith("test_")
        or path.name.endswith("_test.py")
        or bool({"test", "tests"}.intersection(path.parts))
    )


def _compare(old: str, new: str) -> tuple[tuple[str, ...], bool]:
    """The functions that are new or different, and whether anything outside functions is."""
    before, after = _pieces(old), _pieces(new)
    changed = [name for name in after if name and after[name] != before.get(name)]
    return tuple(changed), after.get("") != before.get("")


def _pieces(source: str) -> dict[str, list[str]]:
    """What each function means, by name. Everything outside functions is under ""."""
    pieces: defaultdict[str, list[str]] = defaultdict(list)
    for name, node in _walk(ast.parse(source).body):
        # A name can be defined more than once, as with property setters.
        pieces[name].append(ast.dump(node))
    return dict(pieces)


def _walk(body: list[ast.stmt], prefix: str = "") -> list[tuple[str, ast.stmt]]:
    found: list[tuple[str, ast.stmt]] = []
    for node in body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            found.append((prefix + node.name, node))
        elif isinstance(node, ast.ClassDef):
            found += _walk(node.body, f"{prefix}{node.name}.")
        else:
            found.append(("", node))
    return found


def lines_of(source: str, functions: tuple[str, ...]) -> frozenset[int]:
    """The lines inside these functions. `def` lines are left out: importing runs those."""
    return frozenset(
        line
        for name, node in _walk(ast.parse(source).body)
        if name in functions and isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        for line in range(node.body[0].lineno, (node.end_lineno or node.lineno) + 1)
    )


def _git(folder: Path, *arguments: str) -> str:
    try:
        done = subprocess.run(["git", *arguments], cwd=folder, capture_output=True, check=False)
    except FileNotFoundError as error:
        raise TestverdictError("--diff needs git, which is not installed.") from error
    if done.returncode != 0:
        reason = done.stderr.decode(errors="replace").strip() or "no common starting point"
        raise TestverdictError(f"git {arguments[0]} failed: {reason}")
    return done.stdout.decode()
