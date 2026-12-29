"""Tests for country, calling code and currency validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


@pytest.mark.parametrize("value", ["+91", "+1", "+1-264", "+44-1481", "+263"])
def test_calling_code_accepts_known_codes(value: str):
    """Known calling codes are valid."""
    assert calling_code(value) is True


@pytest.mark.parametrize("value", ["-31", "91", "+", "+000", "+91 ", ""])
def test_calling_code_rejects_invalid_values(value: str):
    """Malformed, unknown and empty values are invalid."""
    assert isinstance(calling_code(value), ValidationError)


@pytest.mark.parametrize(
    ("value", "iso_format"),
    [
        ("IN", "auto"),
        ("USA", "auto"),
        ("840", "auto"),
        ("IN", "alpha2"),
        ("ZWE", "alpha3"),
        ("004", "numeric"),
    ],
)
def test_country_code_accepts_valid_codes(value: str, iso_format: str):
    """Valid codes are accepted in each format."""
    assert country_code(value, iso_format=iso_format) is True


@pytest.mark.parametrize(
    ("value", "iso_format"),
    [
        ("GB", "alpha3"),
        ("GBR", "alpha2"),
        ("GBR", "numeric"),
        ("840", "alpha3"),
        ("USA", "alpha4"),
    ],
)
def test_country_code_rejects_format_mismatch(value: str, iso_format: str):
    """A code is invalid under a format it does not belong to."""
    assert isinstance(country_code(value, iso_format=iso_format), ValidationError)


@pytest.mark.parametrize("value", ["", "U", "USAA", "8400", "U1", "+91", "ZZ", "ZZZ", "999"])
def test_country_code_rejects_invalid_values(value: str):
    """Wrong length, mixed or unassigned values are invalid."""
    assert isinstance(country_code(value), ValidationError)
    # Positive controls: rejection only means something if valid codes of each kind pass.
    assert country_code("US") is True
    assert country_code("USA") is True
    assert country_code("840") is True


@pytest.mark.parametrize("value", ["in", "iN", "usa", "Usa"])
def test_country_code_case_handling(value: str):
    """Matching is case-sensitive unless ignore_case is set."""
    assert isinstance(country_code(value), ValidationError)
    assert country_code(value, ignore_case=True) is True


@pytest.mark.parametrize("value", ["USD", "EUR", "INR", "ZWL"])
def test_currency_accepts_iso4217_codes(value: str):
    """ISO 4217 codes are valid."""
    assert currency(value) is True


@pytest.mark.parametrize("value", ["", "ZWX", "US", "USDD"])
def test_currency_rejects_invalid_codes(value: str):
    """Unknown, empty and wrong length codes are invalid."""
    assert isinstance(currency(value), ValidationError)


def test_currency_case_handling():
    """Matching is case-sensitive unless ignore_case is set."""
    assert isinstance(currency("usd"), ValidationError)
    assert currency("usd", ignore_case=True) is True


@pytest.mark.parametrize("value", ["$", "€", "Rs"])
def test_currency_skips_symbols_by_default(value: str):
    """Symbols are not accepted by default."""
    assert isinstance(currency(value), ValidationError)


def test_currency_still_accepts_codes_when_symbols_enabled():
    """Enabling symbols does not disable code validation."""
    assert currency("USD", skip_symbols=False) is True
