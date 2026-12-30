import subprocess
import uuid

import pytest

from testverdict import sandbox
from testverdict.errors import TestverdictError
from testverdict.project import load_target

pytestmark = pytest.mark.docker

CART = '''\
def total(prices, discount=0):
    """Sum the prices, less a percentage discount."""
    if discount:
        return sum(prices) * (100 - discount) / 100
    return sum(prices)
'''


@pytest.fixture(scope="module")
def cart(tmp_path_factory):
    root = tmp_path_factory.mktemp("project")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / "cart.py").write_text(CART)
    # Settings that would break the run or the measurement if they were used.
    (root / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\naddopts = "--no-such-flag"\n'
        '[tool.coverage.run]\nsource = ["another_package"]\n'
    )
    (root / "tests").mkdir()
    (root / "tests/conftest.py").write_text(
        "import pytest\n\n@pytest.fixture\ndef prices():\n    return [10, 20]\n"
    )
    target = load_target(root / "cart.py")
    return target, sandbox.build_image(target)


def test_reports_each_outcome_and_partial_coverage(cart):
    code = """\
import pytest
from cart import total

def test_right(prices):
    assert total(prices) == 30

def test_wrong(prices):
    assert total(prices) == 31

@pytest.mark.skip
def test_skipped():
    pass

def test_error(no_such_fixture):
    pass
"""
    result = sandbox.run_tests(*cart, code)
    assert {item.name: item.status for item in result.outcomes} == {
        "test_right": "passed",
        "test_wrong": "failed",
        "test_skipped": "skipped",
        "test_error": "error",
    }
    assert not result.all_passed
    measured = result.coverage
    assert (measured.covered_lines, measured.total_lines) == (3, 4)
    assert (measured.covered_branches, measured.total_branches) == (1, 2)
    assert measured.lines_by_test["test_right"] == {3, 5}


def test_coverage_gain_is_measured_from_the_import(cart):
    code = """\
from cart import total

def test_both_paths(prices):
    assert total(prices) == 30
    assert total(prices, discount=50) == 15
"""
    baseline = sandbox.measure_import(*cart)
    result = sandbox.run_tests(*cart, code)
    assert result.all_passed
    assert baseline.coverage.percent < result.coverage.percent == 100


def test_generated_code_is_locked_in(cart):
    code = """\
import os
import socket
from pathlib import Path

import pytest

def test_no_network():
    with pytest.raises(OSError):
        socket.create_connection(("1.1.1.1", 443), timeout=3)

def test_not_root():
    assert os.getuid() != 0

def test_source_is_read_only():
    with pytest.raises(OSError):
        Path("/work/cart.py").write_text("")

def test_no_api_key():
    assert not [name for name in os.environ if "ANTHROPIC" in name]
"""
    result = sandbox.run_tests(*cart, code)
    assert result.all_passed, result.output


def test_endless_test_is_stopped_and_its_container_removed(cart, monkeypatch):
    name = uuid.uuid4()  # other tests may be running containers too
    monkeypatch.setattr(sandbox.uuid, "uuid4", lambda: name)
    code = "def test_forever():\n    while True:\n        pass\n"
    result = sandbox.run_tests(*cart, code, sandbox.Limits(seconds=8))
    assert result.timed_out
    assert not result.all_passed
    running = subprocess.run(
        ["docker", "ps", "-q", "--filter", f"name=testverdict-{name.hex[:12]}"],
        capture_output=True,
        text=True,
    )
    assert running.stdout == ""


def test_file_that_cannot_be_collected_is_not_a_pass(cart):
    result = sandbox.run_tests(*cart, "import no_such_module\n")
    assert not result.all_passed


def test_uninstallable_project_gives_the_reason(make_project):
    root = make_project({"cart.py": "", "requirements.txt": "no-such-package-testverdict==9\n"})
    with pytest.raises(TestverdictError, match="no-such-package-testverdict"):
        sandbox.build_image(load_target(root / "cart.py"))
