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
    "body",
    [
        '<!--><meta charset="utf-8">',
        b'<!--><meta charset="utf-8">',
    ],
)
def test_body_declared_encoding_after_short_comment(body):
    # In the WHATWG prescan "<!-->" is a complete comment.
    assert html_body_declared_encoding(body) == "utf-8"
