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


def test_charset_inside_unterminated_quoted_string_is_ignored():
    assert http_content_type_encoding('text/html; foo="; charset=gbk') is None
