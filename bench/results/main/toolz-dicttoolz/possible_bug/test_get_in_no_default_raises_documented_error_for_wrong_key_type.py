from collections import OrderedDict, defaultdict

import pytest

from toolz.dicttoolz import (assoc, assoc_in, dissoc, get_in, itemfilter,
                             itemmap, keyfilter, keymap, merge, merge_with,
                             update_in, valfilter, valmap)


def iseven(x):
    return x % 2 == 0


def test_get_in_no_default_raises_documented_error_for_wrong_key_type():
    with pytest.raises((KeyError, IndexError)):
        get_in(["items", "apple"], {"items": ["Apple"]}, no_default=True)
