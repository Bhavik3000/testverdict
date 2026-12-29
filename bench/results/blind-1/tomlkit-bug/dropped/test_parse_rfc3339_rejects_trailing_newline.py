from datetime import date
from datetime import datetime
from datetime import time
from datetime import timedelta
from types import MappingProxyType

import pytest

from tomlkit._utils import escape_string
from tomlkit._utils import merge_dicts
from tomlkit._utils import parse_rfc3339
from tomlkit._utils import validate_comment


@pytest.mark.parametrize(
    "string", ["1979-05-27\n", "07:32:00\n", "1979-05-27T07:32:00\n"]
)
def test_parse_rfc3339_rejects_trailing_newline(string):
    # This failure is a module bug: RFC 3339 allows no trailing newline, but the
    # patterns end in "$", which also matches just before a final "\n".
    with pytest.raises(ValueError):
        parse_rfc3339(string)
