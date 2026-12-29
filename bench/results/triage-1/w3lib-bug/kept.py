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
        ("US-ASCII", "cp1252"),
        ("GBK", "gb18030"),
        ("gb2312", "gb18030"),
        ("Shift_JIS", "cp932"),
        ("EUC-KR", "cp949"),
        ("UTF8", "utf-8"),
    ],
)
def test_resolve_encoding_translates_aliases(alias, expected):
    assert resolve_encoding(alias) == expected


@pytest.mark.parametrize("alias", ["no-such-encoding", "utf-7", "UTF7"])
def test_resolve_encoding_rejects_unusable_labels(alias):
    assert resolve_encoding(alias) is None


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ('text/html; charset="utf-8"', "utf-8"),
        ("text/html;CHARSET=UTF-8", "utf-8"),
        ("text/html; charset=utf-8, text/html; charset=gbk", "utf-8"),
        ('text/html; foo="a; charset=gbk; b"; charset=utf-8', "utf-8"),
        ('text/html; foo="a; charset=gbk; b"', None),
        ("text/html", None),
        ("", None),
        (None, None),
    ],
)
def test_http_content_type_encoding_parses_parameters(header, expected):
    assert http_content_type_encoding(header) == expected


@pytest.mark.parametrize(
    "body",
    [
        '<meta charset="gbk">',
        '<meta httpequiv="ContentType" content="text/html; charset=gbk">',
        '<?xml version="1.0" encoding="gbk"?>',
        b'<meta charset="gbk">',
        b'<?xml version="1.0" encoding="gbk"?>',
    ],
)
def test_body_declared_encoding_reads_meta_and_xml(body):
    assert html_body_declared_encoding(body) == "gb18030"


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    "body",
    [
        '<!-- <meta charset="gbk"> --><meta charset="utf-8">',
        '<!-- <body> --><meta charset="utf-8">',
        b'<!-- <meta charset="gbk"> --><meta charset="utf-8">',
    ],
)
def test_body_declared_encoding_ignores_comments(body):
    assert html_body_declared_encoding(body) == "utf-8"


# Records what the code does now. Nothing in the project says it is right.
def test_body_declared_encoding_stops_at_body_tag():
    assert html_body_declared_encoding('<body><meta charset="utf-8">') is None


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
def test_html_to_unicode_bom_wins_and_is_stripped(bom, encoding):
    data = bom + "h\u00e9".encode(encoding)
    result = html_to_unicode("text/html; charset=gbk", data)
    assert result == (encoding, "h\u00e9")


@pytest.mark.parametrize("data", [b"", b"abc", b"\xef\xbb"])
def test_read_bom_without_complete_bom(data):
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
def test_to_unicode_handles_undecodable_bytes(data, encoding, expected):
    assert to_unicode(data, encoding) == expected


def test_html_to_unicode_header_beats_meta_and_applies_override():
    data = b'<meta charset="utf-8">\x93'
    result = html_to_unicode("text/html; charset=latin1", data)
    assert result == ("cp1252", '<meta charset="utf-8">\u201c')


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    ("label", "expected"), [("utf-16", "utf-16-be"), ("utf-32", "utf-32-be")]
)
def test_html_to_unicode_header_without_endianness(label, expected):
    data = "hi".encode(expected)
    result = html_to_unicode(f"text/html; charset={label}", data)
    assert result == (expected, "hi")


def test_html_to_unicode_meta_beats_auto_detect():
    data = b'<meta charset="utf-8">'
    result = html_to_unicode(None, data, auto_detect_fun=lambda _: "cp1251")
    assert result == ("utf-8", '<meta charset="utf-8">')


@pytest.mark.parametrize(
    ("detected", "expected"),
    [
        ("latin-1", ("latin-1", "\x93")),
        (None, ("cp1251", "\u201c")),
    ],
)
def test_html_to_unicode_auto_detect_then_default(detected, expected):
    result = html_to_unicode(
        None,
        b"\x93",
        default_encoding="cp1251",
        auto_detect_fun=lambda _: detected,
    )
    assert result == expected
