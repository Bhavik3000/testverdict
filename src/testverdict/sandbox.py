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
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from testverdict.errors import TestverdictError
from testverdict.mutants import Mutant
from testverdict.project import Target, install_commands, snapshot_files

WORK = "/work"
OUT = "/out"
TOOLS = "/testverdict"
IN_SANDBOX = Path(__file__).parent / "in_sandbox"
# Used instead of the project's own settings, which would change what is measured.
COVERAGE_SETTINGS = """\
[run]
branch = true
dynamic_context = test_function
[json]
show_contexts = true
"""
SANDBOX_USER = "10001:10001"
BUILD_TIMEOUT = 900
# Extra `docker build` arguments, for machines behind a proxy or a private package index.
BUILD_ARGS_VARIABLE = "TESTVERDICT_DOCKER_BUILD_ARGS"

Status = Literal["passed", "failed", "error", "skipped"]


@dataclass(frozen=True)
class TestOutcome:
    __test__ = False  # not a pytest class

    name: str
    status: Status
    message: str = ""
    traceback: str = ""

    @property
    def test(self) -> str:
        """The test function: the name without any parameters."""
        return self.name.split("[")[0]


@dataclass(frozen=True)
class Coverage:
    covered_lines: int
    total_lines: int
    covered_branches: int
    total_branches: int
    lines_by_test: Mapping[str, frozenset[int]] = field(default_factory=dict)
    run_lines: frozenset[int] = frozenset()
    missed_lines: frozenset[int] = frozenset()

    @property
    def percent(self) -> float:
        """Lines and branches together, as coverage.py reports it."""
        total = self.total_lines + self.total_branches
        return (
            100 * (self.covered_lines + self.covered_branches) / total if total else 100.0
        )  # empty module

    def percent_of(self, lines: frozenset[int]) -> float:
        """How much of these lines ran."""
        run, missed = len(self.run_lines & lines), len(self.missed_lines & lines)
        return 100 * run / (run + missed) if run + missed else 100.0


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
        raise TestverdictError("Docker is not installed. See https://docs.docker.com/get-docker/.")
    if subprocess.run(["docker", "info"], capture_output=True, check=False).returncode != 0:
        raise TestverdictError("Docker is installed but not running. Start it and try again.")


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
    with tempfile.TemporaryDirectory(prefix="testverdict-") as folder:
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
                encoding="utf-8",
                errors="replace",
                timeout=BUILD_TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise TestverdictError("Installing the project took over 15 minutes.") from error
        if result.returncode != 0:
            tail = "\n".join(result.stderr.strip().splitlines()[-15:])
            raise TestverdictError(f"The project could not be installed in the sandbox:\n{tail}")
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
        raise TestverdictError(
            f"{target.import_name} could not be imported in the sandbox:\n{tail}"
        )
    return result


def run_tests(target: Target, image: str, code: str, limits: Limits = Limits()) -> RunResult:  # noqa: B008
    """Run one test file in a fresh container and measure coverage of the target module."""
    script = (
        f"python -m coverage run --rcfile={TOOLS}/coveragerc "
        f"--include={shlex.quote(_module(target))} "
        f"-m pytest {shlex.quote(_test_path(target))} -o addopts= -p no:cacheprovider "
        f"--tb=short -q --junitxml={OUT}/junit.xml\n"
        "status=$?\n"
        f"python -m coverage json --rcfile={TOOLS}/coveragerc -q -o {OUT}/coverage.json\n"
        "exit $status\n"
    )
    with _container(target, image, code, script, limits) as done:
        return RunResult(
            outcomes=_read_outcomes(done.out / "junit.xml"),
            coverage=_read_coverage(done.out / "coverage.json", _module(target)),
            output=done.output,
            timed_out=done.timed_out,
            exit_code=done.exit_code,
        )


@dataclass(frozen=True)
class UnknownName:
    """Something a test file uses that the installed packages don't have."""

    scope: str | None  # the top-level function it is in, if any
    line: int
    name: str
    message: str


def find_unknown_names(
    target: Target,
    image: str,
    code: str,
    limits: Limits = Limits(),  # noqa: B008
) -> list[UnknownName]:
    """Check every imported name, attribute and call against what is really installed."""
    script = (
        f"python {TOOLS}/testverdict_probe.py {shlex.quote(_test_path(target))} {OUT}/names.json"
    )
    with _container(target, image, code, script, limits) as done:
        found = _read_json(done.out / "names.json")
        if found is None:  # an import exited or hung; running the tests will show why
            return []
        return [UnknownName(**item) for item in found]


def run_repeatedly(
    target: Target,
    image: str,
    code: str,
    *,
    seeds: Sequence[int] = (),
    mutants: Sequence[Mutant] = (),
    seconds: int = 300,
) -> list[frozenset[str] | None]:
    """Run the tests once per seed, in a different order each time, then once per mutant.

    Gives the tests that failed in each run, or None for a run that hung or crashed. The list is
    shorter than asked for if time ran out.
    """
    jobs = [{"TESTVERDICT_SEED": str(seed)} for seed in seeds]
    files = {}
    for number, mutant in enumerate(mutants):
        files[f"mutant-{number}.py"] = mutant.source
        jobs.append(
            {
                "TESTVERDICT_MODULE": _module(target),
                "TESTVERDICT_MUTANT": f"{TOOLS}/mutant-{number}.py",
            }
        )
    files["jobs.json"] = json.dumps(jobs)
    script = (
        f'export PYTHONPATH="{TOOLS}:$PYTHONPATH"\n'
        f"python {TOOLS}/testverdict_jobs.py {TOOLS}/jobs.json {shlex.quote(_test_path(target))} "
        f"{OUT}/results.json {seconds}\n"
    )
    limits = Limits(seconds=seconds + 30)
    with _container(target, image, code, script, limits, files) as done:
        results = _read_json(done.out / "results.json")
        return [None if item is None else frozenset(item) for item in results or []]


@dataclass(frozen=True)
class _Finished:
    out: Path
    output: str
    exit_code: int
    timed_out: bool


@contextmanager
def _container(
    target: Target,
    image: str,
    code: str,
    script: str,
    limits: Limits,
    files: Mapping[str, str] | None = None,
) -> Iterator[_Finished]:
    """Run a shell script in a fresh, locked-down container that holds one test file.

    The caller reads what the script left in the output folder, which is then deleted.
    """
    name = f"testverdict-{uuid.uuid4().hex[:12]}"
    with tempfile.TemporaryDirectory(prefix="testverdict-") as folder:
        Path(folder).chmod(0o755)
        test_file = Path(folder) / "test_file.py"
        test_file.write_text(code, encoding="utf-8")
        tools = Path(folder) / "tools"
        tools.mkdir()
        for tool in IN_SANDBOX.glob("testverdict_*.py"):
            shutil.copyfile(tool, tools / tool.name)
        for file_name, text in {"coveragerc": COVERAGE_SETTINGS, **(files or {})}.items():
            (tools / file_name).write_text(text, encoding="utf-8")
        for path in (test_file, *tools.iterdir()):
            path.chmod(0o644)
        tools.chmod(0o755)
        out = Path(folder) / "out"
        out.mkdir()
        out.chmod(0o777)  # the container's user is not the host's user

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
            "--mount", f"type=bind,src={test_file},dst={_test_path(target)},readonly",
            "--mount", f"type=bind,src={tools},dst={TOOLS},readonly",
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
            finished = _Finished(
                out, process.stdout.decode(errors="replace"), process.returncode, False
            )
        except subprocess.TimeoutExpired as error:
            # Stopping the client does not stop the container.
            subprocess.run(["docker", "rm", "--force", name], capture_output=True, check=False)
            finished = _Finished(out, (error.stdout or b"").decode(errors="replace"), -1, True)
        yield finished


def _test_path(target: Target) -> str:
    """Where the tests would be saved, so that the project's conftest.py files apply."""
    return f"{WORK}/{target.suggested_test_path.as_posix()}"


def _module(target: Target) -> str:
    return f"{WORK}/{target.module_path.as_posix()}"


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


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
            return TestOutcome(name, status, found.get("message", ""), found.text or "")
    return TestOutcome(name, "passed")


def _read_coverage(path: Path, module: str) -> Coverage | None:
    try:
        files: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))["files"]
        # Names are relative to the working directory when the file is inside it.
        measured = next(files[name] for name in files if f"{WORK}/{name}" == module)
        summary = measured["summary"]
        lines_by_test = defaultdict(set)
        for line, contexts in measured["contexts"].items():
            for context in filter(None, contexts):  # "" is code that ran outside any test
                lines_by_test[context.rpartition(".")[2]].add(int(line))
        return Coverage(
            covered_lines=summary["covered_lines"],
            total_lines=summary["num_statements"],
            covered_branches=summary["covered_branches"],
            total_branches=summary["num_branches"],
            lines_by_test={test: frozenset(lines) for test, lines in lines_by_test.items()},
            run_lines=frozenset(measured["executed_lines"]),
            missed_lines=frozenset(measured["missing_lines"]),
        )
    except (OSError, ValueError, KeyError, StopIteration):
        return None  # the module was never imported, or coverage did not finish
