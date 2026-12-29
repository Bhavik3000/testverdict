from __future__ import annotations

import pytest

from packaging.tags import Tag
from packaging.utils import (
    InvalidName,
    InvalidSdistFilename,
    InvalidWheelFilename,
    canonicalize_name,
    canonicalize_version,
    is_normalized_name,
    parse_sdist_filename,
    parse_wheel_filename,
)
from packaging.version import Version


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Django", "django"),
        ("oslo.concurrency", "oslo-concurrency"),
        ("requests", "requests"),
        ("Foo__Bar", "foo-bar"),
        ("a-_.-_.b", "a-b"),
        ("_not_legal", "-not-legal"),
    ],
)
def test_canonicalize_name_normalizes(name: str, expected: str) -> None:
    assert canonicalize_name(name) == expected


@pytest.mark.parametrize("name", ["a", "7", "A.b_c-d", "a--b"])
def test_canonicalize_name_validate_accepts_valid_names(name: str) -> None:
    assert canonicalize_name(name, validate=True) == canonicalize_name(name)


@pytest.mark.parametrize(
    "name",
    ["", "-a", "a-", ".a", "a_", "a b", "a+b", "a\n", "caf\u00e9", "\u212a"],
)
def test_canonicalize_name_validate_rejects_invalid_names(name: str) -> None:
    with pytest.raises(InvalidName):
        canonicalize_name(name, validate=True)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("requests", True),
        ("a", True),
        ("zope-interface2", True),
        ("Django", False),
        ("-not-legal", False),
        ("not-legal-", False),
        ("a--b", False),
        ("a_b", False),
        ("a.b", False),
        ("", False),
        ("a\n", False),
    ],
)
def test_is_normalized_name(name: str, expected: bool) -> None:
    assert is_normalized_name(name) is expected


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("1.0.1", "1.0.1"),
        ("1.0.0", "1"),
        ("1.4.0.0.0", "1.4"),
        ("0.0.0", "0"),
        ("100.0", "100"),
        ("1.0.0rc1", "1rc1"),
        ("1!2.0.post0+local.0", "1!2.post0+local.0"),
        ("v1.0-ALPHA", "1a0"),
    ],
)
def test_canonicalize_version_strips_trailing_zeros(
    version: str, expected: str
) -> None:
    assert canonicalize_version(version) == expected
    assert canonicalize_version(Version(version)) == expected


def test_canonicalize_version_can_keep_trailing_zeros() -> None:
    assert canonicalize_version("1.0.0", strip_trailing_zero=False) == "1.0.0"
    assert canonicalize_version(Version("1.0.0"), strip_trailing_zero=False) == "1.0.0"


def test_canonicalize_version_returns_invalid_input_unaltered() -> None:
    assert canonicalize_version("foo bar baz") == "foo bar baz"


def test_parse_wheel_filename_without_build_tag() -> None:
    name, version, build, tags = parse_wheel_filename(
        "Foo_Bar.baz-1.0-py3-none-any.whl"
    )
    assert name == "foo-bar-baz"
    assert version == Version("1.0")
    assert build == ()
    assert tags == {Tag("py3", "none", "any")}


@pytest.mark.parametrize(
    ("build_part", "expected"),
    [("1", (1, "")), ("42abc", (42, "abc")), ("007_x", (7, "_x"))],
)
def test_parse_wheel_filename_build_tag(
    build_part: str, expected: tuple[int, str]
) -> None:
    result = parse_wheel_filename(f"foo-1.0-{build_part}-py3-none-any.whl")
    assert result[2] == expected


def test_parse_wheel_filename_expands_compressed_tags() -> None:
    tags = parse_wheel_filename("foo-1.0-py2.py3-none-any.whl")[3]
    assert tags == {Tag("py2", "none", "any"), Tag("py3", "none", "any")}


def test_parse_wheel_filename_validate_order() -> None:
    filename = "foo-1.0-py3.py2-none-any.whl"
    assert len(parse_wheel_filename(filename)[3]) == 2
    with pytest.raises(InvalidWheelFilename):
        parse_wheel_filename(filename, validate_order=True)


@pytest.mark.parametrize(
    "filename",
    [
        "foo-1.0-py3-none-any.zip",
        "foo-1.0-py3-none.whl",
        "foo-1.0-1-2-py3-none-any.whl",
        "-1.0-py3-none-any.whl",
        "foo__bar-1.0-py3-none-any.whl",
        "foo bar-1.0-py3-none-any.whl",
        "foo-bad-py3-none-any.whl",
        "foo-1.0-abc-py3-none-any.whl",
        "foo-1.0--py3-none-any.whl",
        "foo-1.0-3py-none-any.whl",
        "foo-1.0-py3..py2-none-any.whl",
        "foo-1.0-py3--any.whl",
        "foo-1.0-py3-none-.whl",
    ],
)
def test_parse_wheel_filename_rejects_invalid(filename: str) -> None:
    with pytest.raises(InvalidWheelFilename):
        parse_wheel_filename(filename)


@pytest.mark.parametrize(
    ("filename", "expected_name", "expected_version"),
    [
        ("foo-1.0.tar.gz", "foo", "1.0"),
        ("foo-1.0.zip", "foo", "1.0"),
        ("Foo-Bar_baz-2.0rc1.tar.gz", "foo-bar-baz", "2.0rc1"),
    ],
)
def test_parse_sdist_filename(
    filename: str, expected_name: str, expected_version: str
) -> None:
    assert parse_sdist_filename(filename) == (expected_name, Version(expected_version))


@pytest.mark.parametrize(
    "filename",
    [
        "foo-1.0.tar.bz2",
        "foo-1.0.whl",
        "foo1.0.tar.gz",
        "-1.0.tar.gz",
        "foo-bar.zip",
        "foo-.tar.gz",
    ],
)
def test_parse_sdist_filename_rejects_invalid(filename: str) -> None:
    with pytest.raises(InvalidSdistFilename):
        parse_sdist_filename(filename)
