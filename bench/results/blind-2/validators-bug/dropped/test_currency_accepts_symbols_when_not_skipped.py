"""Tests for country validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


@pytest.mark.parametrize("value", ["$", "€", "₹", "Rs", "रू", "৳", "⃀"])
def test_currency_accepts_symbols_when_not_skipped(value: str):
    """Currency symbols are valid when symbol validation is enabled."""
    assert currency(value, skip_symbols=False) is True
