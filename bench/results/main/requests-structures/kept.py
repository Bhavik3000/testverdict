import pytest

from requests.structures import CaseInsensitiveDict, LookupDict


@pytest.mark.parametrize("key", ["Accept", "accept", "ACCEPT", "aCCEPT"])
def test_lookup_and_contains_ignore_case(key):
    cid = CaseInsensitiveDict()
    cid["Accept"] = "application/json"

    assert cid[key] == "application/json"
    assert key in cid
    assert cid.get(key) == "application/json"


def test_last_set_key_case_and_value_are_kept():
    cid = CaseInsensitiveDict()
    cid["Accept"] = "text/html"
    cid["aCCEPT"] = "application/json"

    assert len(cid) == 1
    assert list(cid) == ["aCCEPT"]
    assert list(cid.keys()) == ["aCCEPT"]
    assert list(cid.items()) == [("aCCEPT", "application/json")]


@pytest.mark.parametrize(
    "args, kwargs",
    [
        (({"Accept": "a", "Host": "b"},), {}),
        (([("Accept", "a"), ("Host", "b")],), {}),
        ((), {"Accept": "a", "Host": "b"}),
        (({"Accept": "a"},), {"Host": "b"}),
    ],
)
def test_constructor_accepts_mappings_pairs_and_kwargs(args, kwargs):
    cid = CaseInsensitiveDict(*args, **kwargs)

    assert dict(cid.items()) == {"Accept": "a", "Host": "b"}


@pytest.mark.parametrize("data", [None, {}, []])
def test_constructor_with_no_data_is_empty(data):
    cid = CaseInsensitiveDict(data)

    assert len(cid) == 0
    assert list(cid) == []


def test_delete_ignores_case():
    cid = CaseInsensitiveDict({"Content-Encoding": "gzip", "Host": "h"})

    del cid["content-ENCODING"]

    assert "Content-Encoding" not in cid
    assert list(cid) == ["Host"]


def test_mutable_mapping_operations_ignore_case():
    cid = CaseInsensitiveDict({"Accept": "a"})

    assert cid.setdefault("ACCEPT", "z") == "a"
    cid.update({"accept": "b"})
    assert list(cid.items()) == [("accept", "b")]
    assert cid.pop("AcCePt") == "b"
    assert len(cid) == 0


@pytest.mark.parametrize("operation", ["get", "delete"])
def test_missing_key_raises_key_error(operation):
    cid = CaseInsensitiveDict({"Accept": "a"})

    with pytest.raises(KeyError):
        if operation == "get":
            cid["Host"]
        else:
            del cid["Host"]


def test_lower_items_yields_lowercase_keys():
    cid = CaseInsensitiveDict([("Accept", "A"), ("X-Token", "B")])

    assert list(cid.lower_items()) == [("accept", "A"), ("x-token", "B")]


@pytest.mark.parametrize(
    "other, expected",
    [
        ({"ACCEPT": "a"}, True),
        (CaseInsensitiveDict({"accept": "a"}), True),
        ({"Accept": "A"}, False),
        ({"Accept": "a", "Host": "h"}, False),
        ({}, False),
    ],
)
def test_equality_compares_keys_insensitively(other, expected):
    cid = CaseInsensitiveDict({"Accept": "a"})

    assert (cid == other) is expected


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("other", [None, 1, "Accept", [("Accept", "a")]])
def test_not_equal_to_non_mappings(other):
    cid = CaseInsensitiveDict({"Accept": "a"})

    assert cid != other


def test_copy_is_equal_and_independent():
    cid = CaseInsensitiveDict({"Accept": "a"})

    duplicate = cid.copy()

    assert isinstance(duplicate, CaseInsensitiveDict)
    assert duplicate is not cid
    assert list(duplicate.items()) == [("Accept", "a")]

    duplicate["Host"] = "h"
    duplicate["ACCEPT"] = "b"

    assert list(cid.items()) == [("Accept", "a")]


# Records what the code does now. Nothing in the project says it is right.
def test_repr_shows_cased_keys():
    cid = CaseInsensitiveDict({"Accept": "a"})

    assert repr(cid) == "{'Accept': 'a'}"


def test_lookup_dict_reads_attributes_as_items():
    lookup = LookupDict(name="codes")
    lookup.ok = 200

    assert lookup.ok == 200
    assert lookup["ok"] == 200
    assert lookup.get("ok") == 200
    assert lookup.name == "codes"


def test_lookup_dict_missing_item_is_none():
    lookup = LookupDict()
    lookup.present = "value"

    assert lookup["missing"] is None
    assert lookup.get("missing") is None
    # Only missing keys fall through; stored values must still be returned.
    assert lookup["present"] == "value"
    assert lookup.get("present") == "value"
    assert lookup.get("missing", "fallback") == "fallback"


def test_lookup_dict_get_returns_default_only_when_missing():
    lookup = LookupDict()
    lookup.zero = 0

    assert lookup.get("missing", 5) == 5
    assert lookup.get("zero", 5) == 0


# Records what the code does now. Nothing in the project says it is right.
def test_lookup_dict_missing_attribute_raises():
    lookup = LookupDict()

    with pytest.raises(AttributeError, match="missing"):
        lookup.missing


# Records what the code does now. Nothing in the project says it is right.
def test_lookup_dict_repr_includes_name():
    assert repr(LookupDict(name="status_codes")) == "<lookup 'status_codes'>"
