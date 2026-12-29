"""Tests for humanize.filesize."""

from __future__ import annotations

import pytest

from humanize.filesize import naturalsize


@pytest.mark.parametrize(
    "args, expected",
    [
        ((3000000,), "3.0 MB"),
        ((300, False, True), "300B"),
        ((3000, False, True), "2.9K"),
        ((3000, False, True, "%.3f"), "2.930K"),
        ((3000, True), "2.9 KiB"),
        ((10**28,), "10.0 RB"),
        ((10**34 * 3,), "30000.0 QB"),
        ((-4096, True), "-4.0 KiB"),
    ],
)
def test_naturalsize_documented_examples(args, expected):
    assert naturalsize(*args) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        (0, "0 Bytes"),
        (1, "1 Byte"),
        (-1, "-1 Byte"),
        (2, "2 Bytes"),
        (999, "999 Bytes"),
        (1000, "1.0 kB"),
    ],
)
def test_naturalsize_byte_counts_and_first_boundary(value, expected):
    assert naturalsize(value) == expected


@pytest.mark.parametrize(
    "value, kwargs, expected",
    [
        (1, {"gnu": True}, "1B"),
        (1023, {"gnu": True}, "1023B"),
        (1024, {"gnu": True}, "1.0K"),
        (1023, {"binary": True}, "1023 Bytes"),
        (1024, {"binary": True}, "1.0 KiB"),
    ],
)
def test_naturalsize_base_1024_boundaries(value, kwargs, expected):
    assert naturalsize(value, **kwargs) == expected


def test_naturalsize_gnu_ignores_binary():
    assert naturalsize(3000, binary=True, gnu=True) == "2.9K"


@pytest.mark.parametrize(
    "power, suffix",
    list(enumerate(["kB", "MB", "GB", "TB", "PB", "EB", "ZB", "YB", "RB", "QB"], 1)),
)
def test_naturalsize_exact_decimal_powers(power, suffix):
    assert naturalsize(1000**power) == f"1.0 {suffix}"


@pytest.mark.parametrize(
    "value, kwargs, expected",
    [
        (999999, {}, "1.0 MB"),
        (-999999, {}, "-1.0 MB"),
        (1024**2 - 1, {"binary": True}, "1.0 MiB"),
        (1024**2 - 1, {"gnu": True}, "1.0M"),
    ],
)
def test_naturalsize_rounding_up_moves_to_next_suffix(value, kwargs, expected):
    assert naturalsize(value, **kwargs) == expected


def test_naturalsize_rounding_up_at_largest_suffix_stays_there():
    assert naturalsize(999999 * 10**27) == "1000.0 QB"


@pytest.mark.parametrize(
    "value, expected",
    [
        ("3000000", "3.0 MB"),
        (3000000.0, "3.0 MB"),
    ],
)
def test_naturalsize_accepts_str_and_float(value, expected):
    assert naturalsize(value) == expected


# Records what the code does now. Nothing in the project says it is right.
def test_naturalsize_non_numeric_string_raises():
    with pytest.raises(ValueError):
        naturalsize("not a number")
