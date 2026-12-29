"""Tests for src.validators.card."""

# external
import pytest

# local
from src.validators.card import (
    amex,
    card_number,
    diners,
    discover,
    jcb,
    mastercard,
    mir,
    unionpay,
    visa,
)
from src.validators.utils import ValidationError


@pytest.mark.parametrize("value", ["4222222222222", "4000000000000000006"])
def test_visa_accepts_13_and_19_digit_numbers(value: str):
    """Visa issues 13 and 19 digit numbers as well as 16 digit ones."""
    assert visa(value) is True
