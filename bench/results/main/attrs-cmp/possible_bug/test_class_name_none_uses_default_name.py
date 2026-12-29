# SPDX-License-Identifier: MIT

import operator

import pytest

from attr._cmp import cmp_using


ORDER_FUNCS = {
    "lt": operator.lt,
    "le": operator.le,
    "gt": operator.gt,
    "ge": operator.ge,
}


def test_class_name_none_uses_default_name():
    """
    None is a documented value for class_name and should give the default name.
    """
    cls = cmp_using(eq=operator.eq, class_name=None)

    assert cls.__name__ == "Comparable"
