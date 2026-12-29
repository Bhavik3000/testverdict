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


def test_get_explicit_none_tzinfo_with_input_uses_default(arrow_factory):
    result = arrow_factory.get("2013-05-05T12:30:45", tzinfo=None)
    assert result.datetime.isoformat() == "2013-05-05T12:30:45+00:00"
