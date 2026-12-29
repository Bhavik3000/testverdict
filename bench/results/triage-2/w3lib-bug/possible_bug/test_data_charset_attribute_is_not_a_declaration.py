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


def test_data_charset_attribute_is_not_a_declaration():
    html = '<meta data-charset="gbk"><meta charset="utf-8">'
    assert html_body_declared_encoding(html) == "utf-8"
