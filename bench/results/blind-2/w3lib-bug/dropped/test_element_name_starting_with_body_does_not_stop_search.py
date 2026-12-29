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


def test_element_name_starting_with_body_does_not_stop_search():
    # Module bug: the "body" alternative has no tag name boundary, so
    # "<bodyguard>" is treated as a body tag and ends the search.
    html = '<bodyguard></bodyguard><meta charset="gbk">'
    assert html_body_declared_encoding(html) == "gb18030"
