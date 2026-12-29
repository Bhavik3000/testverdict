"""Tests for country validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


@pytest.mark.parametrize("value", ["+225", "+211"])
def test_calling_code_covers_all_countries(value: str):
    """Calling codes of Cote d'Ivoire and South Sudan are valid."""
    assert calling_code(value) is True
