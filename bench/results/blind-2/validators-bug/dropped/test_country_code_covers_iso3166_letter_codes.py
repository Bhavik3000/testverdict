"""Tests for country validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


@pytest.mark.parametrize(
    "value",
    ["AX", "ALA", "BQ", "BES", "BL", "BLM", "CI", "CIV", "CW", "CUW", "MF", "MAF", "SS", "SSD",
     "SX", "SXM"],
)
def test_country_code_covers_iso3166_letter_codes(value: str):
    """Every assigned ISO 3166 letter code is valid."""
    assert country_code(value) is True
