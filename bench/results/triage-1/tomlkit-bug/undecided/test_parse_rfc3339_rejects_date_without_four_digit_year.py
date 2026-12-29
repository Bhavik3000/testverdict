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


@pytest.mark.parametrize("string", ["99-01-01", "01979-05-27"])
def test_parse_rfc3339_rejects_date_without_four_digit_year(string):
    with pytest.raises(ValueError):
        parse_rfc3339(string)
