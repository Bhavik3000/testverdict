"""Tests for country, calling code and currency validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


@pytest.mark.parametrize("value", ["CKD", "KID"])
def test_currency_rejects_unofficial_codes(value: str):
    """Codes that are not part of ISO 4217 are invalid."""
    # Expected to fail: the module lists these unofficial codes as valid.
    assert isinstance(currency(value), ValidationError)
