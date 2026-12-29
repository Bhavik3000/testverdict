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


def test_body_declared_encoding_does_not_stop_at_other_tag():
    # <bodyguard> is not a body tag, so it must not end the search.
    # Module bug: the pattern matches "<body" without checking where the tag
    # name ends.
    html = '<bodyguard></bodyguard><meta charset="utf-8">'
    assert html_body_declared_encoding(html) == "utf-8"
