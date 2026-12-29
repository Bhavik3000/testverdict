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


def test_get_string_with_offset_is_not_overridden_by_tzinfo_kwarg(arrow_factory):
    # The string itself, a positional argument, names the timezone.
    result = arrow_factory.get(
        "2013-05-05T12:30:45+05:00", tzinfo=timezone(timedelta(hours=2))
    )
    assert result.datetime.isoformat() == "2013-05-05T12:30:45+05:00"
