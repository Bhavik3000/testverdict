import pytest

from testverdict.checks import find_problems


def kinds(body, extra=""):
    code = f"{extra}\n\ndef test_it():\n" + "".join(f"    {line}\n" for line in body.split("\n"))
    return [problem.kind for problem in find_problems(code, "cart.py")]


@pytest.mark.parametrize(
    ("body", "kind"),
    [
        ("total([1])", "no_assertion"),
        ("assert True", "always_true"),
        ("assert 1 + 1 == 2", "always_true"),
        ("x = total([1])\nassert x == x", "always_true"),
        ("assert (total([1]) == 5, 'message')", "always_true"),
        ("send(mock)\nmock.assert_called_once_with(1)", "only_mocks"),
        ("pytest.skip()\nassert total([1]) == 1", "skipped"),
        ("assert 'sum' in inspect.getsource(total)", "reads_source"),
        ("assert open('/work/cart.py').read()", "reads_source"),
    ],
)
def test_finds_tests_that_prove_nothing(body, kind):
    assert kinds(body) == [kind]


@pytest.mark.parametrize(
    "body",
    [
        "assert total([1]) == 1",
        "with pytest.raises(ValueError):\n    total(None)",
        "assert total([1]) == total([1])",  # may differ, so it is not always true
        "send(mock)\nmock.assert_called_once()\nassert mock.result == 1",
        "check(total([1]))",
        "try:\n    total(None)\n    assert False\nexcept TypeError:\n    pass",
    ],
)
def test_accepts_tests_that_check_something(body):
    assert kinds(body, extra="def check(value):\n    assert value == 1") == []


def test_finds_skip_decorators():
    code = "@pytest.mark.xfail\ndef test_it():\n    assert total([1]) == 1\n"
    assert [p.kind for p in find_problems(code, "cart.py")] == ["skipped"]
