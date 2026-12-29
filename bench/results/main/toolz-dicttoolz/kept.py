from collections import OrderedDict, defaultdict

import pytest

from toolz.dicttoolz import (assoc, assoc_in, dissoc, get_in, itemfilter,
                             itemmap, keyfilter, keymap, merge, merge_with,
                             update_in, valfilter, valmap)


def iseven(x):
    return x % 2 == 0


def test_merge_later_dicts_take_precedence_without_mutating_inputs():
    first = {1: 2, 3: 4}
    second = {3: 3, 4: 4}

    assert merge(first, second) == {1: 2, 3: 3, 4: 4}
    assert first == {1: 2, 3: 4}
    assert second == {3: 3, 4: 4}


@pytest.mark.parametrize("make", [list, tuple, iter])
def test_merge_accepts_a_single_collection_of_dicts(make):
    assert merge(make([{1: 1}, {2: 2}])) == {1: 1, 2: 2}


def test_merge_with_passes_all_values_of_a_key_as_a_list_in_order():
    result = merge_with(lambda values: values, {1: 1, 2: 2}, {2: 20, 3: 30})

    assert result == {1: [1], 2: [2, 20], 3: [30]}


# Records what the code does now. Nothing in the project says it is right.
def test_merge_with_accepts_a_single_collection_of_dicts():
    assert merge_with(sum, [{1: 1, 2: 2}, {1: 10, 2: 20}]) == {1: 11, 2: 22}


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("call", [
    lambda: merge({1: 1}, factroy=dict),
    lambda: merge_with(sum, {1: 1}, factroy=dict),
    lambda: dissoc({1: 1}, 1, factroy=dict),
])
def test_unknown_keyword_argument_raises_type_error(call):
    with pytest.raises(TypeError, match="factroy"):
        call()


@pytest.mark.parametrize("call, expected", [
    (lambda f: merge({1: 2}, factory=f), {1: 2}),
    (lambda f: merge_with(sum, {1: 2}, factory=f), {1: 2}),
    (lambda f: valmap(str, {1: 2}, factory=f), {1: "2"}),
    (lambda f: keymap(str, {1: 2}, factory=f), {"1": 2}),
    (lambda f: itemmap(reversed, {1: 2}, factory=f), {2: 1}),
    (lambda f: valfilter(iseven, {1: 2}, factory=f), {1: 2}),
    (lambda f: keyfilter(iseven, {2: 1}, factory=f), {2: 1}),
    (lambda f: itemfilter(bool, {1: 2}, factory=f), {1: 2}),
    (lambda f: assoc({}, 1, 2, factory=f), {1: 2}),
    (lambda f: dissoc({1: 2, 3: 4}, 3, factory=f), {1: 2}),
    (lambda f: assoc_in({}, [1], 2, factory=f), {1: 2}),
    (lambda f: update_in({}, [1], str, 2, factory=f), {1: "2"}),
])
def test_factory_determines_result_type(call, expected):
    result = call(OrderedDict)

    assert type(result) is OrderedDict
    assert result == expected


def test_factory_is_used_for_nested_dicts():
    result = update_in({}, [1, 2, 3], str, "x",
                       factory=lambda: defaultdict(int))

    assert isinstance(result[1], defaultdict)
    assert isinstance(result[1][2], defaultdict)
    assert result == {1: {2: {3: "x"}}}


def test_valmap_applies_function_to_values_only():
    bills = {"Alice": [20, 15, 30], "Bob": [10, 35]}

    assert valmap(sum, bills) == {"Alice": 65, "Bob": 45}


def test_keymap_applies_function_to_keys_only():
    bills = {"Alice": [20, 15, 30], "Bob": [10, 35]}

    assert keymap(str.lower, bills) == {"alice": [20, 15, 30],
                                        "bob": [10, 35]}


def test_itemmap_applies_function_to_items():
    assert itemmap(reversed, {"Alice": 10, "Bob": 20}) == {10: "Alice",
                                                           20: "Bob"}


@pytest.mark.parametrize("func, predicate, expected", [
    (valfilter, iseven, {1: 2, 3: 4}),
    (keyfilter, iseven, {2: 3, 4: 5}),
    (itemfilter, lambda item: item[0] % 2 == 0 and item[1] < 4, {2: 3}),
])
def test_filters_keep_only_matching_entries(func, predicate, expected):
    d = {1: 2, 2: 3, 3: 4, 4: 5}

    assert func(predicate, d) == expected
    assert d == {1: 2, 2: 3, 3: 4, 4: 5}


@pytest.mark.parametrize("key, value, expected", [
    ("x", 2, {"x": 2}),
    ("y", 3, {"x": 1, "y": 3}),
])
def test_assoc_sets_key_without_modifying_input(key, value, expected):
    d = {"x": 1}

    assert assoc(d, key, value) == expected
    assert d == {"x": 1}


@pytest.mark.parametrize("keys, expected", [
    ((), {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}),
    ((1,), {2: 2, 3: 3, 4: 4, 5: 5}),
    ((1, 2, 3, 4), {5: 5}),
    ((1, 9), {2: 2, 3: 3, 4: 4, 5: 5}),
    ((1, 2, 3, 4, 5, 9), {}),
    ((1, 1, 1, 1), {2: 2, 3: 3, 4: 4, 5: 5}),
])
def test_dissoc_removes_keys_without_modifying_input(keys, expected):
    d = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}

    assert dissoc(d, *keys) == expected
    assert d == {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}


def test_assoc_in_replaces_nested_value_without_modifying_input():
    purchase = {"name": "Alice",
                "order": {"items": ["Apple"], "costs": [0.50]}}

    result = assoc_in(purchase, ["order", "costs"], [0.25])

    assert result == {"name": "Alice",
                      "order": {"items": ["Apple"], "costs": [0.25]}}
    assert purchase == {"name": "Alice",
                        "order": {"items": ["Apple"], "costs": [0.50]}}


def test_update_in_updates_deep_value_and_keeps_original_intact():
    d = {"a": {"b": {"c": 1, "keep": 2}}, "z": 0}

    result = update_in(d, ["a", "b", "c"], lambda x: x + 10)

    assert result == {"a": {"b": {"c": 11, "keep": 2}}, "z": 0}
    assert d == {"a": {"b": {"c": 1, "keep": 2}}, "z": 0}


@pytest.mark.parametrize("d, keys, expected", [
    ({}, [1, 2, 3], {1: {2: {3: "bar!"}}}),
    ({1: "foo"}, [2, 3, 4], {1: "foo", 2: {3: {4: "bar!"}}}),
    ({1: {}}, [1, 2, 3], {1: {2: {3: "bar!"}}}),
])
def test_update_in_creates_missing_levels_from_default(d, keys, expected):
    assert update_in(d, keys, lambda x: x + "!", default="bar") == expected


def test_update_in_does_not_take_values_from_upper_levels_for_new_path():
    d = {"b": 100}

    result = update_in(d, ["a", "b"], lambda x: x + 1, default=0)

    assert result == {"b": 100, "a": {"b": 1}}


@pytest.mark.parametrize("keys, expected", [
    (["purchase", "items", 0], "Apple"),
    (["name"], "Alice"),
])
def test_get_in_returns_nested_value(keys, expected):
    transaction = {"name": "Alice", "purchase": {"items": ["Apple"]}}

    assert get_in(keys, transaction) == expected


@pytest.mark.parametrize("keys", [
    ["purchase", "total"],
    ["purchase", "items", 10],
    ["purchase", "items", "apple"],
])
def test_get_in_returns_default_when_not_found(keys):
    transaction = {"purchase": {"items": ["Apple"]}}

    assert get_in(keys, transaction) is None
    assert get_in(keys, transaction, 0) == 0


@pytest.mark.parametrize("keys, error", [
    (["y"], KeyError),
    (["items", 10], IndexError),
])
def test_get_in_no_default_raises_lookup_error(keys, error):
    with pytest.raises(error):
        get_in(keys, {"items": ["Apple"]}, no_default=True)
