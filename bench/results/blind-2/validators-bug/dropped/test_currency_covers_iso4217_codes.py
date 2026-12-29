"""Tests for country validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


@pytest.mark.parametrize("value", ["SLE", "COU", "XAU"])
def test_currency_covers_iso4217_codes(value: str):
    """Active ISO 4217 codes are valid."""
    assert currency(value) is True
