"""Run a test file against a copy of the project, inside a locked-down Docker container.

The image is built with network access, because dependencies have to be installed. Generated
tests run later, in a container with no network, no root user, a read-only filesystem, and
limits on time, memory, processes and file size. The API key is never passed to either.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ElementTree
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from testwarden.errors import TestwardenError
from testwarden.project import Target, install_commands, snapshot_files

WORK = "/work"
OUT = "/out"
SANDBOX_USER = "10001:10001"
BUILD_TIMEOUT = 900
# Extra `docker build` arguments, for machines behind a proxy or a private package index.
BUILD_ARGS_VARIABLE = "TESTWARDEN_DOCKER_BUILD_ARGS"

Status = Literal["passed", "failed", "error", "skipped"]


@dataclass(frozen=True)
class TestOutcome:
    __test__ = False  # not a pytest class

    name: str
    status: Status
    message: str = ""


@dataclass(frozen=True)
class Coverage:
    covered_lines: int
    total_lines: int
    covered_branches: int
    total_branches: int

    @property
    def percent(self) -> float:
        """Lines and branches together, as coverage.py reports it."""
        total = self.total_lines + self.total_branches
        return (
            100 * (self.covered_lines + self.covered_branches) / total if total else 100.0
        )  # empty module


@dataclass(frozen=True)
class RunResult:
    outcomes: list[TestOutcome]
    coverage: Coverage | None
    output: str
    timed_out: bool = False
    exit_code: int = 0
    counts: Counter[str] = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "counts", Counter(item.status for item in self.outcomes))

    @property
    def all_passed(self) -> bool:
        return (
            self.exit_code == 0
            and not self.timed_out
            and bool(self.outcomes)
            and self.counts["passed"] == len(self.outcomes)
        )


@dataclass(frozen=True)
class Limits:
    seconds: int = 120
    memory: str = "1g"
    cpus: str = "2"
    processes: int = 256


def require_docker() -> None:
    if shutil.which("docker") is None:
        raise TestwardenError("Docker is not installed. See https://docs.docker.com/get-docker/.")
    if subprocess.run(["docker", "info"], capture_output=True, check=False).returncode != 0:
        raise TestwardenError("Docker is installed but not running. Start it and try again.")


def dockerfile(target: Target, python: str) -> str:
    lines = [
        f"FROM python:{python}-slim",
        # Projects that take their version from git tags can't: .git is not copied.
        "ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore"
        " SETUPTOOLS_SCM_PRETEND_VERSION=0.0.0",
        f"WORKDIR {WORK}",
        f"COPY . {WORK}",
        *(f"RUN {command}" for command in install_commands(target.root)),
        # Last, so the project's own pins can't remove them.
        "RUN pip install 'pytest>=8' 'coverage>=7.6'",
        f"ENV PYTHONPATH={WORK}/{target.import_root.as_posix()}"
        " PYTHONDONTWRITEBYTECODE=1 HOME=/tmp",
    ]
    return "\n".join(lines) + "\n"


def build_image(target: Target, python: str | None = None) -> str:
    """Build an image holding the project and its dependencies. Returns the image id."""
    python = python or f"{sys.version_info.major}.{sys.version_info.minor}"
    with tempfile.TemporaryDirectory(prefix="testwarden-") as folder:
        context = Path(folder) / "context"
        for name in snapshot_files(target.root):
            destination = context / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(target.root / name, destination)
        recipe = Path(folder) / "Dockerfile"
        recipe.write_text(dockerfile(target, python), encoding="utf-8")
        id_file = Path(folder) / "image-id"

        extra = shlex.split(os.environ.get(BUILD_ARGS_VARIABLE, ""))
        command = [
            "docker",
            "build",
            "--progress",
            "plain",
            "--iidfile",
            str(id_file),
            "-f",
            str(recipe),
        ]
        try:
            result = subprocess.run(
                [*command, *extra, str(context)],
                capture_output=True,
                text=True,
                timeout=BUILD_TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise TestwardenError("Installing the project took over 15 minutes.") from error
        if result.returncode != 0:
            tail = "\n".join(result.stderr.strip().splitlines()[-15:])
            raise TestwardenError(f"The project could not be installed in the sandbox:\n{tail}")
        return id_file.read_text(encoding="utf-8").strip()


def measure_import(target: Target, image: str, limits: Limits = Limits()) -> RunResult:  # noqa: B008
    """Coverage from importing the module and nothing else: the baseline for coverage gain."""
    code = (
        "import importlib\n\n\n"
        "def test_import():\n"
        f"    importlib.import_module({target.import_name!r})\n"
    )
    result = run_tests(target, image, code, limits)
    if not result.all_passed:
        tail = "\n".join(result.output.strip().splitlines()[-15:])
        raise TestwardenError(f"{target.import_name} could not be imported in the sandbox:\n{tail}")
    return result


def run_tests(target: Target, image: str, code: str, limits: Limits = Limits()) -> RunResult:  # noqa: B008
    """Run one test file in a fresh container and measure coverage of the target module."""
    name = f"testwarden-{uuid.uuid4().hex[:12]}"
    # The file goes where it would be saved, so the project's conftest.py files apply.
    test_path = f"{WORK}/{target.suggested_test_path.as_posix()}"
    module = f"{WORK}/{target.module_path.as_posix()}"
    # The project's own pytest options and coverage settings would change what is measured.
    script = (
        f"python -m coverage run --rcfile=/dev/null --branch --include={shlex.quote(module)} "
        f"-m pytest {shlex.quote(test_path)} -o addopts= -p no:cacheprovider "
        f"--tb=short -q --junitxml={OUT}/junit.xml\n"
        "status=$?\n"
        f"python -m coverage json --rcfile=/dev/null -q -o {OUT}/coverage.json\n"
        "exit $status\n"
    )

    with tempfile.TemporaryDirectory(prefix="testwarden-") as folder:
        test_file = Path(folder) / "test_file.py"
        test_file.write_text(code, encoding="utf-8")
        test_file.chmod(0o644)
        out = Path(folder) / "out"
        out.mkdir()
        out.chmod(0o777)  # the container's user is not the host's user
        Path(folder).chmod(0o755)

        command = [
            "docker", "run", "--rm", "--name", name,
            "--network", "none",
            "--user", SANDBOX_USER,
            "--read-only", "--tmpfs", "/tmp:rw,size=256m,mode=1777",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", limits.memory, "--memory-swap", limits.memory,
            "--cpus", limits.cpus, "--pids-limit", str(limits.processes),
            "--ulimit", "fsize=52428800",
            "--env", f"COVERAGE_FILE={OUT}/.coverage",
            "--mount", f"type=bind,src={test_file},dst={test_path},readonly",
            "--mount", f"type=bind,src={out},dst={OUT}",
            image, "sh", "-c", script,
        ]  # fmt: skip
        try:
            process = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=limits.seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            # Stopping the client does not stop the container.
            subprocess.run(["docker", "rm", "--force", name], capture_output=True, check=False)
            text = (error.stdout or b"").decode(errors="replace")
            return RunResult([], None, text, timed_out=True, exit_code=-1)

        return RunResult(
            outcomes=_read_outcomes(out / "junit.xml"),
            coverage=_read_coverage(out / "coverage.json", module),
            output=process.stdout.decode(errors="replace"),
            exit_code=process.returncode,
        )


def _read_outcomes(path: Path) -> list[TestOutcome]:
    try:
        cases = list(ElementTree.parse(path).iter("testcase"))
    except (OSError, ElementTree.ParseError):
        return []  # pytest died early; the exit code and output say why
    return [_outcome(case) for case in cases]


def _outcome(case: ElementTree.Element) -> TestOutcome:
    name = case.get("name", "?")
    statuses: tuple[tuple[str, Status], ...] = (
        ("failure", "failed"),
        ("error", "error"),
        ("skipped", "skipped"),
    )
    for tag, status in statuses:
        found = case.find(tag)
        if found is not None:
            return TestOutcome(name, status, found.get("message", ""))
    return TestOutcome(name, "passed")


def _read_coverage(path: Path, module: str) -> Coverage | None:
    try:
        files: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))["files"]
        # Names are relative to the working directory when the file is inside it.
        summary = next(files[name] for name in files if f"{WORK}/{name}" == module)["summary"]
        return Coverage(
            covered_lines=summary["covered_lines"],
            total_lines=summary["num_statements"],
            covered_branches=summary["covered_branches"],
            total_branches=summary["num_branches"],
        )
    except (OSError, ValueError, KeyError, StopIteration):
        return None  # the module was never imported, or coverage did not finish
