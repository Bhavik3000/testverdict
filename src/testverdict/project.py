"""Find out what a target module is and what the model should see about it."""

from __future__ import annotations

import subprocess
import tomllib
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path, PurePath, PurePosixPath

from testverdict.errors import TestverdictError

ROOT_MARKERS = ("pyproject.toml", "setup.py", "setup.cfg", ".git")
SKIPPED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".tox", ".testverdict"}
SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
TEST_EXTRAS = ("test", "tests", "testing")
MAX_CONTEXT_FILE_CHARS = 20_000


@dataclass(frozen=True)
class Target:
    """One module to test, inside one project."""

    root: Path
    module_path: Path  # relative to root
    import_name: str
    import_root: Path  # relative to root; the directory that must be on sys.path
    focus: tuple[str, ...] = ()  # test only these functions, or everything if empty

    @property
    def source(self) -> str:
        return (self.root / self.module_path).read_text(encoding="utf-8")

    @property
    def tests_dir(self) -> Path:
        """Where generated tests go: the project's own test directory if it has one."""
        for name in ("tests", "test"):
            if (self.root / name).is_dir():
                return Path(name)
        return Path("tests")

    @property
    def suggested_test_path(self) -> Path:
        """A path in the test directory that does not exist yet."""
        base = "test_" + self.import_name.replace(".", "_")
        candidate = self.tests_dir / f"{base}.py"
        number = 2
        while (self.root / candidate).exists():
            candidate = self.tests_dir / f"{base}_{number}.py"
            number += 1
        return candidate


def load_target(module: Path) -> Target:
    path = module.resolve()
    if path.suffix != ".py" or not path.is_file():
        raise TestverdictError(f"{module} is not a Python file.")

    root = next(
        (p for p in path.parents if any((p / marker).exists() for marker in ROOT_MARKERS)), None
    )
    if root is None:
        raise TestverdictError(
            f"Could not find the project for {module}. "
            "Expected a pyproject.toml, setup.py or .git folder above it."
        )

    import_root = path.parent
    while import_root != root and (import_root / "__init__.py").exists():
        import_root = import_root.parent
    parts = path.relative_to(import_root).with_suffix("").parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    if not parts or not all(part.isidentifier() for part in parts):
        raise TestverdictError(f"{module} cannot be imported by name, so it cannot be tested.")

    return Target(
        root=root,
        module_path=path.relative_to(root),
        import_name=".".join(parts),
        import_root=import_root.relative_to(root),
    )


def snapshot_files(root: Path) -> list[Path]:
    """List the files copied into the sandbox image, relative to root.

    Git decides where possible, so ignored files stay out. Common secret files and links
    are always left out.
    """
    listed = None
    with suppress(FileNotFoundError):  # git is not installed
        listed = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=root,
            capture_output=True,
            check=False,
        )
    if listed and listed.returncode == 0:
        names = [Path(name) for name in listed.stdout.decode().split("\0") if name]
    else:
        names = [p.relative_to(root) for p in root.rglob("*")]
    return sorted(name for name in set(names) if _is_safe_to_copy(root, name))


def _is_safe_to_copy(root: Path, name: Path) -> bool:
    path = root / name
    return (
        path.is_file()
        and path.resolve() == root.resolve() / name  # no link anywhere in the path
        and not SKIPPED_DIRS.intersection(name.parts)
        and not name.name.startswith(".env")
        and name.suffix not in SECRET_SUFFIXES
    )


def install_commands(root: Path) -> list[str]:
    """Shell commands that install the project's dependencies inside the image."""
    commands = []
    pyproject = root / "pyproject.toml"
    config = tomllib.loads(pyproject.read_text(encoding="utf-8")) if pyproject.exists() else {}

    if "project" in config or "build-system" in config or (root / "setup.py").exists():
        extras = config.get("project", {}).get("optional-dependencies", {})
        extra = next((name for name in TEST_EXTRAS if name in extras), None)
        commands.append(f"pip install -e '.[{extra}]'" if extra else "pip install -e .")
    groups = config.get("dependency-groups", {})
    group = next((name for name in TEST_EXTRAS if name in groups), None)
    if group:
        # The Python images can come with an older pip that has no --group.
        commands.append("pip install --upgrade 'pip>=25.1'")
        commands.append(f"pip install --group {group}")
    for name in ("requirements.txt", "requirements-test.txt", "requirements-dev.txt"):
        if (root / name).is_file():
            commands.append(f"pip install -r {name}")
    return commands


@dataclass(frozen=True)
class ContextFile:
    label: str
    path: PurePath
    text: str


def gather_context(target: Target) -> list[ContextFile]:
    """Files sent to the model along with the module: shared fixtures and one test for style."""
    found: list[ContextFile] = []
    tests = target.root / target.tests_dir

    for conftest in (target.root / "conftest.py", tests / "conftest.py"):
        if conftest.is_file():
            found.append(_context_file("shared fixtures", target.root, conftest))

    samples = [p for p in tests.rglob("test_*.py") if p.is_file()] if tests.is_dir() else []
    samples = [p for p in samples if 200 < p.stat().st_size <= MAX_CONTEXT_FILE_CHARS]
    if samples:
        stem = target.module_path.stem
        # Prefer a test of a different module: this one's tests may already cover the target.
        best = min(samples, key=lambda p: (stem in p.stem, p.stat().st_size, str(p)))
        found.append(_context_file("example of this project's test style", target.root, best))
    return [item for item in found if len(item.text) <= MAX_CONTEXT_FILE_CHARS]


def _context_file(label: str, root: Path, path: Path) -> ContextFile:
    relative = PurePosixPath(path.relative_to(root).as_posix())
    return ContextFile(label, relative, path.read_text(encoding="utf-8", errors="replace"))
