"""Tests for country, calling code and currency validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


@pytest.mark.parametrize("value", ["$", "€", "₹", "Rs", "¥", "৳", "⃀"])
def test_currency_accepts_symbols_when_not_skipped(value: str):
    """Each listed symbol is valid when symbol validation is enabled."""
    # "৳" and "⃀" are expected to fail: a missing comma in the module joins them.
    assert currency(value, skip_symbols=False) is True
