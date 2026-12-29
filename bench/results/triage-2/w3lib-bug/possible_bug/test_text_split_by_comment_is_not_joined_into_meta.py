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


def test_text_split_by_comment_is_not_joined_into_meta():
    assert html_body_declared_encoding(b'<me<!-- -->ta charset="gbk">') is None
