from types import MappingProxyType
from datetime import date
from datetime import datetime
from datetime import time
from datetime import timedelta

import pytest

from tomlkit._utils import escape_string
from tomlkit._utils import merge_dicts
from tomlkit._utils import parse_rfc3339
from tomlkit._utils import validate_comment


@pytest.mark.parametrize(
    "string",
    [
        "1979-05-27\n",
        "07:32:00\n",
        "1979-05-27T07:32:00\n",
        "79-05-27",
        "01979-05-27",
        "\u0661\u0669\u0667\u0669-05-27T07:32:00",
    ],
    ids=[
        "date-trailing-newline",
        "time-trailing-newline",
        "datetime-trailing-newline",
        "two-digit-year",
        "five-digit-year",
        "non-ascii-digit-year",
    ],
)
def test_parse_rfc3339_rejects_non_rfc3339_forms(string):
    # RFC 3339 requires a four-digit year in ASCII digits and allows no trailing
    # newline, so a failure here is a module bug: `$` matches before a final
    # newline, the date pattern takes any number of year digits, and `\d`
    # matches non-ASCII digits.
    with pytest.raises(ValueError):
        parse_rfc3339(string)
