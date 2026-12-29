import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from arrow import arrow, factory


@pytest.fixture
def arrow_factory():
    return factory.ArrowFactory()


def assert_is_now(result, before, offset):
    after = datetime.now(timezone.utc)
    assert before <= result.datetime <= after
    assert result.datetime.utcoffset() == offset


def test_get_explicit_none_tzinfo_without_input_returns_utc_now(arrow_factory):
    before = datetime.now(timezone.utc)
    result = arrow_factory.get(tzinfo=None)
    assert_is_now(result, before, timedelta(0))
