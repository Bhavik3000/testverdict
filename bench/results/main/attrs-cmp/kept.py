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


@pytest.mark.parametrize("order_name", ["lt", "le", "gt", "ge"])
@pytest.mark.parametrize("a, b", [(1, 2), (2, 1), (2, 2)])
def test_one_order_function_with_eq_gives_full_ordering(order_name, a, b):
    """
    eq plus any single ordering function yields every comparison.
    """
    cls = cmp_using(eq=operator.eq, **{order_name: ORDER_FUNCS[order_name]})
    x, y = cls(a), cls(b)

    assert (x == y) is (a == b)
    assert (x != y) is (a != b)
    assert (x < y) is (a < b)
    assert (x <= y) is (a <= b)
    assert (x > y) is (a > b)
    assert (x >= y) is (a >= b)


def test_custom_callables_receive_wrapped_values_in_order():
    """
    Each operator uses its own callable on (self.value, other.value).
    """
    cls = cmp_using(
        eq=lambda a, b: ("eq", a, b),
        lt=lambda a, b: ("lt", a, b),
        le=lambda a, b: ("le", a, b),
        gt=lambda a, b: ("gt", a, b),
        ge=lambda a, b: ("ge", a, b),
    )
    x, y = cls(1), cls(2)

    assert x.__eq__(y) == ("eq", 1, 2)
    assert x.__lt__(y) == ("lt", 1, 2)
    assert x.__le__(y) == ("le", 1, 2)
    assert x.__gt__(y) == ("gt", 1, 2)
    assert x.__ge__(y) == ("ge", 1, 2)


# Records what the code does now. Nothing in the project says it is right.
def test_all_order_functions_without_eq_are_accepted():
    """
    With all four ordering functions there is nothing to complete, so eq is
    not needed.
    """
    cls = cmp_using(**ORDER_FUNCS)

    assert cls(1) < cls(2)
    assert cls(2) <= cls(2)
    assert cls(3) > cls(2)
    assert cls(2) >= cls(2)


@pytest.mark.parametrize(
    "names",
    [("lt",), ("le",), ("gt",), ("ge",), ("lt", "le", "gt")],
)
def test_partial_ordering_without_eq_raises(names):
    """
    Completing an ordering without eq is rejected at class creation.
    """
    with pytest.raises(ValueError, match="eq must be"):
        cmp_using(**{name: ORDER_FUNCS[name] for name in names})


@pytest.mark.parametrize("other_value", [1.0, True])
def test_different_value_types_are_not_implemented(other_value):
    """
    By default, values of different types are not compared, even if they
    would be equal.
    """
    cls = cmp_using(eq=operator.eq, lt=operator.lt)
    x, y = cls(1), cls(other_value)

    assert x.__eq__(y) is NotImplemented
    assert x.__ne__(y) is NotImplemented
    assert x.__lt__(y) is NotImplemented
    assert (x == y) is False
    assert (x != y) is True


@pytest.mark.parametrize(
    "op", [operator.lt, operator.le, operator.gt, operator.ge]
)
def test_ordering_different_value_types_raises(op):
    """
    Ordering values of different types ends in a TypeError, including for the
    completed methods.
    """
    cls = cmp_using(eq=operator.eq, lt=operator.lt)

    with pytest.raises(TypeError):
        op(cls(1), cls(2.0))


def test_require_same_type_false_compares_across_types():
    """
    With require_same_type=False, values of different types reach the
    callables.
    """
    cls = cmp_using(eq=operator.eq, lt=operator.lt, require_same_type=False)

    assert cls(1) == cls(1.0)
    assert cls(1) < cls(1.5)
    assert cls(2.5) > cls(2)


# Records what the code does now. Nothing in the project says it is right.
def test_not_implemented_from_callables_is_passed_through():
    """
    A callable returning NotImplemented makes the operator do the same.
    """
    cls = cmp_using(
        eq=lambda a, b: NotImplemented, lt=lambda a, b: NotImplemented
    )
    x, y = cls(1), cls(2)

    assert x.__eq__(y) is NotImplemented
    assert x.__ne__(y) is NotImplemented
    assert x.__lt__(y) is NotImplemented
    with pytest.raises(TypeError):
        x < y  # noqa: B015


def test_eq_only_class_cannot_be_ordered():
    """
    Without any ordering function no ordering is added.
    """
    cls = cmp_using(eq=operator.eq)

    assert cls(1) == cls(1)
    with pytest.raises(TypeError):
        cls(1) < cls(2)  # noqa: B015


def test_instance_stores_value_in_slot():
    """
    Instances hold the wrapped object in `value` and accept no other
    attributes.
    """
    wrapped = object()
    instance = cmp_using(eq=operator.eq)(wrapped)

    assert instance.value is wrapped
    with pytest.raises(AttributeError):
        instance.other = 1


@pytest.mark.parametrize(
    "kwargs, expected",
    [({}, "Comparable"), ({"class_name": "MyCmp"}, "MyCmp")],
)
def test_class_name(kwargs, expected):
    """
    The class is named after class_name, "Comparable" by default, and the
    named class is a working comparison class.
    """
    cls = cmp_using(eq=operator.eq, ge=operator.ge, **kwargs)

    assert cls.__name__ == expected

    # "Initialize object with *value*."
    assert cls(1).value == 1

    # "The resulting class will have a full set of ordering methods if at
    # least one of ``{lt, le, gt, ge}`` and ``eq`` are provided."
    assert cls(2) >= cls(1)
    assert cls(2) > cls(1)
    assert cls(1) <= cls(2)
    assert cls(1) < cls(2)

    # "When `True`, equality and ordering methods will return
    # `NotImplemented` if objects are not of the same type."
    assert cls(1).__eq__(cls(1.0)) is NotImplemented
    assert cls(1) != cls(1.0)

    # "functools.total_ordering requires __eq__ to be defined,
    # so raise early error here to keep a nice stack."
    with pytest.raises(ValueError):
        cmp_using(ge=operator.ge, **kwargs)
