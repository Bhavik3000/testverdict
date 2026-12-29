import codecs

import pytest

from w3lib.encoding import (
    html_body_declared_encoding,
    html_to_unicode,
    http_content_type_encoding,
    read_bom,
    resolve_encoding,
    to_unicode,
)


@pytest.mark.parametrize(
    ("alias", "expected"),
    [
        ("latin1", "cp1252"),
        ("gb_2312-80", "gb18030"),
        ("US-ASCII", "cp1252"),
        ("GBK", "gb18030"),
        ("Shift_JIS", "cp932"),
        ("UTF8", "utf-8"),
    ],
)
def test_resolve_encoding_translates_aliases(alias, expected):
    assert resolve_encoding(alias) == expected


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("alias", ["no-such-encoding", "utf-7", "UTF7"])
def test_resolve_encoding_rejects_unusable_labels(alias):
    assert resolve_encoding(alias) is None


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("Content-Type: text/html; charset=ISO-8859-4", "iso8859-4"),
        ('text/html; CharSet="utf-8"', "utf-8"),
        ("text/html; charset=utf-8, text/html; charset=gbk", "utf-8"),
        ("text/html", None),
        ("", None),
        (None, None),
    ],
)
def test_http_content_type_encoding(header, expected):
    assert http_content_type_encoding(header) == expected


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ('text/html; foo="; charset=gbk"', None),
        ('text/html; foo="; charset=gbk"; charset=utf-8', "utf-8"),
        (r'text/html; foo="a\"; charset=gbk"; charset=utf-8', "utf-8"),
    ],
)
def test_charset_inside_quoted_string_is_ignored(header, expected):
    assert http_content_type_encoding(header) == expected


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    "body",
    [
        '<meta charset="gbk">',
        '<meta httpequiv="ContentType" content="text/html; charset=gbk">',
        '<?xml version="1.0" encoding="gbk"?>',
    ],
)
@pytest.mark.parametrize("as_bytes", [False, True])
def test_body_declared_encoding_found(body, as_bytes):
    data = body.encode("ascii") if as_bytes else body
    assert html_body_declared_encoding(data) == "gb18030"


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    "body",
    [
        b'<!-- <meta charset="gbk"> --><meta charset="utf-8">',
        b'<!-- <body> --><meta charset="utf-8">',
    ],
)
def test_comment_contents_are_skipped(body):
    assert html_body_declared_encoding(body) == "utf-8"


# Records what the code does now. Nothing in the project says it is right.
def test_meta_after_body_tag_is_ignored():
    assert html_body_declared_encoding('<body><meta charset="gbk">') is None


@pytest.mark.parametrize(("padding", "expected"), [(2000, "utf-8"), (4096, None)])
def test_body_declared_encoding_scan_limit(padding, expected):
    html = b" " * padding + b'<meta charset="utf-8">'
    assert html_body_declared_encoding(html) == expected


@pytest.mark.parametrize(
    ("bom", "encoding"),
    [
        (codecs.BOM_UTF8, "utf-8"),
        (codecs.BOM_UTF16_BE, "utf-16-be"),
        (codecs.BOM_UTF16_LE, "utf-16-le"),
        (codecs.BOM_UTF32_BE, "utf-32-be"),
        (codecs.BOM_UTF32_LE, "utf-32-le"),
    ],
)
def test_read_bom_detects_each_bom(bom, encoding):
    assert read_bom(bom) == (encoding, bom)


@pytest.mark.parametrize("data", [b"", b"\x01\x02\x03\x04", b"\xef\xbb"])
def test_read_bom_without_bom(data):
    assert read_bom(data) == (None, None)


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    ("data", "encoding", "expected"),
    [
        (b"a\xffb", "utf-8", "a\ufffdb"),
        (b"a\x80b", "gb18030", "a\u20acb"),
        (b"a\xffb", "gb18030", "a\ufffdb"),
    ],
)
def test_to_unicode_handles_bad_bytes(data, encoding, expected):
    assert to_unicode(data, encoding) == expected


def test_bom_takes_priority_and_is_stripped():
    body = codecs.BOM_UTF8 + "é".encode("utf-8")
    assert html_to_unicode("text/html; charset=gbk", body) == ("utf-8", "é")


def test_header_takes_priority_over_meta():
    body = b'<meta charset="utf-8">\xe9'
    result = html_to_unicode("text/html; charset=latin1", body)
    assert result == ("cp1252", '<meta charset="utf-8">é')


@pytest.mark.parametrize("header", [None, "text/html; charset=utf-7"])
def test_meta_used_when_header_gives_no_usable_encoding(header):
    body = b'<meta charset="latin1">+ADw-\xe9'
    result = html_to_unicode(header, body)
    assert result == ("cp1252", '<meta charset="latin1">+ADw-é')


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    ("label", "expected"), [("utf-16", "utf-16-be"), ("utf-32", "utf-32-be")]
)
def test_header_wide_encoding_without_bom_is_big_endian(label, expected):
    result = html_to_unicode(f"text/html; charset={label}", "hi".encode(expected))
    assert result == (expected, "hi")


def test_auto_detected_encoding_is_not_overridden():
    result = html_to_unicode(None, b"\xe9", auto_detect_fun=lambda x: "latin-1")
    assert result == ("latin-1", "é")


@pytest.mark.parametrize("auto_detect_fun", [None, lambda x: None])
def test_default_encoding_used_as_last_resort(auto_detect_fun):
    result = html_to_unicode(
        None, b"\xe9", default_encoding="latin-1", auto_detect_fun=auto_detect_fun
    )
    assert result == ("latin-1", "é")
