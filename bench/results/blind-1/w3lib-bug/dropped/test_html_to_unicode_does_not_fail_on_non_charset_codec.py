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


@pytest.mark.parametrize("label", ["base64", "rot13", "idna"])
def test_html_to_unicode_does_not_fail_on_non_charset_codec(label):
    # Module bug: a header can name a Python codec that is not a usable
    # charset, and the decoding error then escapes html_to_unicode.
    data = b"caf\xc3\xa9"
    _, text = html_to_unicode(f"text/html; charset={label}", data)
    assert text.startswith("caf")
