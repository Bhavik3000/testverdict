import pytest

from testverdict import suite
from testverdict.errors import TestverdictError

CODE = '''\
"""Tests for cart."""
import pytest
from cart import nope, total


@pytest.fixture
def prices():
    return nope()


def check(value):
    assert value


@pytest.mark.parametrize("n", [1, 2])
def test_a(n):
    assert total([n]) == n


def test_b(prices):
    check(prices)


def test_c():
    check(1)
'''


def test_removes_tests_with_their_decorators_and_keeps_the_rest():
    code = suite.without(CODE, ["test_a", "test_c"])
    assert list(suite.tests_in(code)) == ["test_b"]
    assert "parametrize" not in code
    assert "def prices" in code


def test_replaces_one_test_and_nothing_else():
    code = suite.replace_test(CODE, "test_a", "def test_a():\n    assert total([]) == 0")
    assert suite.source_of(code, "test_a") == "def test_a():\n    assert total([]) == 0\n"
    assert suite.without(code, ["test_a"]) == suite.without(CODE, ["test_a"])


def test_adds_only_missing_imports_and_after_the_docstring():
    code = suite.add_imports(CODE, ["import pytest", "from math import inf"])
    assert code.splitlines()[:3] == [
        '"""Tests for cart."""',
        "from math import inf",
        "import pytest",
    ]


@pytest.mark.parametrize("line", ["import os; os.remove('x')", "print(1)", ""])
def test_refuses_to_add_anything_but_imports(line):
    with pytest.raises(ValueError):
        suite.add_imports(CODE, [line])


def test_drops_one_imported_name():
    assert "from cart import total\n" in suite.drop_imported_name(CODE, "nope")


def test_finds_users_through_fixtures_and_helpers():
    assert suite.users_of(CODE, "nope") == ["test_b"]
    assert suite.users_of(CODE, "check") == ["test_b", "test_c"]


@pytest.mark.parametrize(
    "code",
    [
        "x = 1\n",
        "def test_a(): ...\ndef test_a(): ...\n",
        "class TestA:\n    def test_a(self): ...\ndef test_b(): ...\n",
    ],
)
def test_refuses_layouts_it_cannot_edit(code):
    with pytest.raises(TestverdictError):
        suite.check_layout(code)
