"""Tests for country, calling code and currency validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


@pytest.mark.parametrize(
    "value",
    [
        "AX", "ALA",
        "BQ", "BES",
        "BL", "BLM",
        "CI", "CIV",
        "CW", "CUW",
        "MF", "MAF",
        "SS", "SSD",
        "SX", "SXM",
    ],
)
def test_country_code_accepts_all_iso3166_alpha_codes(value: str):
    """Officially assigned ISO 3166 alpha codes are valid."""
    # Expected to fail: these assigned codes are missing from the module's mapping.
    assert country_code(value) is True
