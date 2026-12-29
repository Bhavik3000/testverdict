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


def test_abruptly_closed_comment_does_not_hide_meta():
    assert html_body_declared_encoding(b'<!--><meta charset="gbk">') == "gb18030"
