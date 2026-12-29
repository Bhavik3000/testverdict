"""Tests for country, calling code and currency validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


@pytest.mark.parametrize("value", ["SLE", "ZWG"])
def test_currency_accepts_recent_iso4217_codes(value: str):
    """Currently active ISO 4217 codes are valid."""
    # Expected to fail: the module's currency list lacks these codes.
    assert currency(value) is True
