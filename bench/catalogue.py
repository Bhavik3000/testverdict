"""The modules in the benchmark, and copies of their projects."""

from __future__ import annotations

import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

from testverdict.errors import TestverdictError
from testverdict.project import Target, load_target

HERE = Path(__file__).parent
CACHE = HERE / ".cache"
PYTHON = "3.12"  # in the sandbox


@dataclass(frozen=True)
class Entry:
    name: str
    set: str
    repo: str
    release: str
    commit: str
    module: str
    own_tests: str


def entries(wanted: str) -> list[Entry]:
    listed = tomllib.loads((HERE / "modules.toml").read_text(encoding="utf-8"))["module"]
    found = [Entry(**item) for item in listed]
    chosen = [entry for entry in found if wanted in (entry.set, entry.name)]
    if not chosen:
        known = sorted({entry.set for entry in found} | {entry.name for entry in found})
        raise TestverdictError(f"No set or module is called {wanted}. Known: {', '.join(known)}.")
    return chosen


def checkout(entry: Entry, *, hide_tests: bool, fixed: bool = False) -> Target:
    """Get the project at its pinned commit, with or without the tests people wrote for it.

    For a past bug that is the version before the fix. `fixed` then puts only the module right.
    """
    folder = CACHE / entry.name
    if not (folder / ".git").exists():
        folder.mkdir(parents=True, exist_ok=True)
        _git(folder, "init", "-q")
        _git(folder, "config", "core.autocrlf", "false")  # the same bytes on Windows
    try:
        _git(folder, "cat-file", "-e", f"{entry.commit}^{{commit}}")
    except TestverdictError:
        _git(folder, "fetch", "-q", "--depth", "2", entry.repo, entry.commit)
    start = f"{entry.commit}^" if entry.set == "bugs" else entry.commit
    _git(folder, "checkout", "-q", "--force", start)
    _git(folder, "clean", "-qfdx")
    if fixed:
        _git(folder, "checkout", "-q", entry.commit, "--", entry.module)
    if hide_tests:
        for pattern in ("test_*.py", "*_test.py"):
            for path in folder.rglob(pattern):
                path.unlink()
    return load_target(folder / entry.module)


def _git(folder: Path, *arguments: str) -> None:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, capture_output=True, encoding="utf-8", errors="replace"
    )
    if done.returncode != 0:
        raise TestverdictError(f"git {arguments[0]} failed: {done.stderr.strip()}")
