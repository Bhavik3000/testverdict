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


@pytest.mark.parametrize(
    "kwargs",
    [{}, {"locale": "fr_FR"}, {"normalize_whitespace": True}],
)
def test_get_without_input_returns_current_utc_time(arrow_factory, kwargs):
    before = datetime.now(timezone.utc)
    result = arrow_factory.get(**kwargs)
    assert_is_now(result, before, timedelta(0))


@pytest.mark.parametrize(
    "tz",
    ["+02:00", timezone(timedelta(hours=2))],
)
def test_get_with_only_tzinfo_returns_now_in_that_zone(arrow_factory, tz):
    before = datetime.now(timezone.utc)
    result = arrow_factory.get(tzinfo=tz)
    assert_is_now(result, before, timedelta(hours=2))


def test_get_tzinfo_object_returns_now_converted(arrow_factory):
    before = datetime.now(timezone.utc)
    result = arrow_factory.get(timezone(timedelta(hours=-7)))
    assert_is_now(result, before, timedelta(hours=-7))


@pytest.mark.parametrize(
    "value, expected",
    [
        (1367992474.293378, "2013-05-08T05:54:34.293378+00:00"),
        (1367992474, "2013-05-08T05:54:34+00:00"),
        (0, "1970-01-01T00:00:00+00:00"),
        ("2013-09-29T01:26:43.830580", "2013-09-29T01:26:43.830580+00:00"),
        ("20160413T133656.456289", "2016-04-13T13:36:56.456289+00:00"),
        (datetime(2013, 5, 5), "2013-05-05T00:00:00+00:00"),
        (date(2013, 5, 5), "2013-05-05T00:00:00+00:00"),
        (time.gmtime(0), "1970-01-01T00:00:00+00:00"),
        ((2013, 18, 7), "2013-05-05T00:00:00+00:00"),
    ],
)
def test_get_single_input(arrow_factory, value, expected):
    result = arrow_factory.get(value)
    assert result.datetime.isoformat() == expected


# Records what the code does now. Nothing in the project says it is right.
def test_get_decimal_is_treated_as_timestamp(arrow_factory):
    result = arrow_factory.get(Decimal("1367992474.5"))
    assert result.datetime.isoformat() == "2013-05-08T05:54:34.500000+00:00"


def test_get_aware_datetime_keeps_its_zone(arrow_factory):
    dt = datetime(2013, 5, 5, 8, 15, tzinfo=timezone(timedelta(hours=-7)))
    result = arrow_factory.get(dt)
    assert result.datetime.isoformat() == "2013-05-05T08:15:00-07:00"


def test_get_arrow_returns_equal_copy(arrow_factory):
    original = arrow.Arrow(
        2013, 5, 5, 12, 30, 45, 123, tzinfo=timezone(timedelta(hours=3))
    )
    result = arrow_factory.get(original)
    assert result is not original
    assert result.datetime.isoformat() == "2013-05-05T12:30:45.000123+03:00"


def test_get_timestamp_with_tzinfo_converts_instant(arrow_factory):
    result = arrow_factory.get(1367992474, tzinfo=timezone(timedelta(hours=2)))
    assert result.datetime.isoformat() == "2013-05-08T07:54:34+02:00"


@pytest.mark.parametrize(
    "value",
    [
        datetime(2013, 5, 5),
        datetime(2013, 5, 5, tzinfo=timezone(timedelta(hours=-7))),
        date(2013, 5, 5),
        "2013-05-05T00:00:00",
        (2013, 18, 7),
    ],
)
def test_get_tzinfo_kwarg_replaces_zone(arrow_factory, value):
    result = arrow_factory.get(value, tzinfo=timezone(timedelta(hours=2)))
    assert result.datetime.isoformat() == "2013-05-05T00:00:00+02:00"


def test_get_struct_time_ignores_tzinfo_kwarg(arrow_factory):
    result = arrow_factory.get(time.gmtime(0), tzinfo=timezone(timedelta(hours=2)))
    assert result.datetime.isoformat() == "1970-01-01T00:00:00+00:00"


@pytest.mark.parametrize("value", [datetime(2013, 5, 5), date(2013, 5, 5)])
def test_get_positional_zone_applies_to_datetime_or_date(arrow_factory, value):
    result = arrow_factory.get(value, "US/Pacific")
    assert result.datetime.isoformat() == "2013-05-05T00:00:00-07:00"


def test_get_positional_zone_wins_over_tzinfo_kwarg(arrow_factory):
    result = arrow_factory.get(
        datetime(2013, 5, 5),
        timezone(timedelta(hours=-7)),
        tzinfo=timezone(timedelta(hours=2)),
    )
    assert result.datetime.isoformat() == "2013-05-05T00:00:00-07:00"


@pytest.mark.parametrize(
    "string, fmt, expected",
    [
        (
            "2013-05-05 12:30:45 America/Chicago",
            "YYYY-MM-DD HH:mm:ss ZZZ",
            "2013-05-05T12:30:45-05:00",
        ),
        (
            "2013-05-05 12:30:45",
            ["MM/DD/YYYY", "YYYY-MM-DD HH:mm:ss"],
            "2013-05-05T12:30:45+00:00",
        ),
    ],
)
def test_get_string_with_format(arrow_factory, string, fmt, expected):
    result = arrow_factory.get(string, fmt)
    assert result.datetime.isoformat() == expected


def test_get_uses_locale_for_parsing(arrow_factory):
    result = arrow_factory.get("5 mai 2013", "D MMMM YYYY", locale="fr_FR")
    assert result.datetime.isoformat() == "2013-05-05T00:00:00+00:00"


@pytest.mark.parametrize(
    "args",
    [
        ("2013-05-05  \t 12:30:45", "YYYY-MM-DD HH:mm:ss"),
        ("2013-05-05T12:30:45  \n",),
    ],
)
def test_get_normalizes_whitespace(arrow_factory, args):
    result = arrow_factory.get(*args, normalize_whitespace=True)
    assert result.datetime.isoformat() == "2013-05-05T12:30:45+00:00"


@pytest.mark.parametrize(
    "args, kwargs, expected",
    [
        ((2013, 5, 5), {}, "2013-05-05T00:00:00+00:00"),
        ((2013, 5, 5, 12, 30, 45), {}, "2013-05-05T12:30:45+00:00"),
        (
            (2013, 5, 5, 12),
            {"tzinfo": timezone(timedelta(hours=2))},
            "2013-05-05T12:00:00+02:00",
        ),
        (
            (),
            {"year": 2013, "month": 5, "day": 5},
            "2013-05-05T00:00:00+00:00",
        ),
    ],
)
def test_get_constructor_form(arrow_factory, args, kwargs, expected):
    result = arrow_factory.get(*args, **kwargs)
    assert result.datetime.isoformat() == expected


@pytest.mark.parametrize("value", [None, object(), (2013, 18), [2013, 18, 7]])
def test_get_rejects_unsupported_single_argument(arrow_factory, value):
    with pytest.raises(TypeError, match="Cannot parse"):
        arrow_factory.get(value)


@pytest.mark.parametrize(
    "args",
    [
        (datetime(2013, 5, 5), 5),
        (date(2013, 5, 5), 5),
        ("2013-05-05", 5),
        (2013, 5),
    ],
)
def test_get_rejects_unsupported_argument_pair(arrow_factory, args):
    with pytest.raises(TypeError, match="Cannot parse two arguments"):
        arrow_factory.get(*args)


def test_factory_constructs_the_given_type():
    class CustomArrow(arrow.Arrow):
        pass

    custom = factory.ArrowFactory(CustomArrow)
    results = [
        custom.get(),
        custom.get(0),
        custom.get("2013-05-05"),
        custom.get(2013, 5, 5),
        custom.utcnow(),
        custom.now("+02:00"),
    ]
    assert all(type(result) is CustomArrow for result in results)


def test_utcnow_returns_current_utc_time(arrow_factory):
    before = datetime.now(timezone.utc)
    result = arrow_factory.utcnow()
    assert_is_now(result, before, timedelta(0))


def test_now_defaults_to_local_time(arrow_factory):
    before = datetime.now(timezone.utc)
    result = arrow_factory.now()
    assert_is_now(result, before, before.astimezone().utcoffset())


@pytest.mark.parametrize(
    "tz",
    ["+02:00", timezone(timedelta(hours=2))],
)
def test_now_in_given_zone(arrow_factory, tz):
    before = datetime.now(timezone.utc)
    result = arrow_factory.now(tz)
    assert_is_now(result, before, timedelta(hours=2))
