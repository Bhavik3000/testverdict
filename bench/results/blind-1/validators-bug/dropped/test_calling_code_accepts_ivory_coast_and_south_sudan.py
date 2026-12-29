"""Tests for country, calling code and currency validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


@pytest.mark.parametrize("value", ["+225", "+211"])
def test_calling_code_accepts_ivory_coast_and_south_sudan(value: str):
    """Assigned country calling codes are valid."""
    # Expected to fail: the module has no CIV (+225) or SSD (+211) entry.
    assert calling_code(value) is True
