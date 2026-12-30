import pytest

from testverdict.evidence import Evidence
from testverdict.project import ContextFile, load_target

CART = '''\
"""Prices for a shop."""


def total(prices: list[int], discount: int = 0) -> float:
    """Sum the prices, less a
    percentage discount."""
    # Discounts never go
    # below zero.
    return sum(prices) - discount
'''


@pytest.fixture
def evidence(make_project):
    target = load_target(make_project({"cart.py": CART}) / "cart.py")
    readme = ContextFile("documentation", target.module_path, "Empty carts cost nothing.")
    return Evidence(target, [readme])


@pytest.mark.parametrize(
    "quote",
    [
        "less a percentage discount",  # runs over a line break
        '"Sum the prices"',
        "Discounts never go below zero",
        "discount: int = 0",
        "-> float",
        "Empty carts cost nothing.",
    ],
)
def test_accepts_what_the_files_say(evidence, quote):
    assert evidence.supports(quote)


@pytest.mark.parametrize(
    "quote",
    [
        "return sum(prices) - discount",  # what the code does, not what it should do
        "Discounts are capped at 50 percent",  # made up
        "less",  # too short to mean anything
        "",
    ],
)
def test_rejects_everything_else(evidence, quote):
    assert not evidence.supports(quote)
