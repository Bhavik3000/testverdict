"""Tests for country validators."""

# external
import pytest

# local
from src.validators.country import calling_code, country_code, currency
from validators.utils import ValidationError


def test_country_code_covers_holy_see_numeric():
    """The ISO 3166 numeric code of the Holy See (VAT) is valid."""
    assert country_code("336", iso_format="numeric") is True
