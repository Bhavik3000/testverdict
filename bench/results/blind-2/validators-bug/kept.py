"""Tests for country validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


@pytest.mark.parametrize("value", ["+91", "+1", "+1-264", "+44-1481", "+263"])
def test_calling_code_accepts_known_codes(value: str):
    """Known calling codes are valid."""
    assert calling_code(value) is True


@pytest.mark.parametrize("value", ["", "-31", "91", "+999", "+91 ", "IND"])
def test_calling_code_rejects_invalid_values(value: str):
    """Malformed or unassigned calling codes are invalid."""
    assert isinstance(calling_code(value), ValidationError)


@pytest.mark.parametrize(
    "value, iso_format",
    [
        ("USA", "auto"),
        ("US", "auto"),
        ("840", "auto"),
        ("IN", "alpha2"),
        ("ZWE", "alpha3"),
        ("004", "numeric"),
    ],
)
def test_country_code_accepts_valid_codes(value: str, iso_format: str):
    """Valid codes pass in their own format."""
    assert country_code(value, iso_format=iso_format) is True


@pytest.mark.parametrize(
    "value, iso_format",
    [
        ("GB", "alpha3"),
        ("GBR", "alpha2"),
        ("USA", "numeric"),
        ("840", "alpha3"),
        ("iN", "alpha2"),
        ("usa", "auto"),
        ("US", "alpha4"),
    ],
)
def test_country_code_rejects_wrong_format_or_case(value: str, iso_format: str):
    """A code in the wrong format or case is invalid."""
    assert isinstance(country_code(value, iso_format=iso_format), ValidationError)


@pytest.mark.parametrize("value", ["", "U", "USAA", "8400", "U1", "+1", "ZZZ", "000"])
def test_country_code_rejects_malformed_or_unassigned(value: str):
    """Wrong length, mixed characters and unassigned codes are invalid."""
    assert isinstance(country_code(value), ValidationError)
    # Controls: rejection only means something if well-formed, assigned codes pass.
    assert country_code("US") is True
    assert country_code("USA") is True
    assert country_code("840") is True


@pytest.mark.parametrize(
    "value, iso_format",
    [("us", "alpha2"), ("uSa", "alpha3"), ("gb", "auto"), ("gbr", "auto")],
)
def test_country_code_ignore_case(value: str, iso_format: str):
    """Case is ignored when requested."""
    assert country_code(value, iso_format=iso_format, ignore_case=True) is True


@pytest.mark.parametrize("value", ["USD", "EUR", "INR", "ZWL"])
def test_currency_accepts_iso_codes(value: str):
    """ISO 4217 codes are valid."""
    assert currency(value) is True


@pytest.mark.parametrize("value", ["", "ZWX", "US", "USDD", "usd"])
def test_currency_rejects_invalid_codes(value: str):
    """Unknown, wrong length or wrong case codes are invalid."""
    assert isinstance(currency(value), ValidationError)


def test_currency_ignore_case():
    """Lower case codes pass when case is ignored."""
    assert currency("usd", ignore_case=True) is True


@pytest.mark.parametrize("value", ["$", "€", "Rs"])
def test_currency_skips_symbols_by_default(value: str):
    """Symbols are not accepted by default."""
    assert isinstance(currency(value), ValidationError)
