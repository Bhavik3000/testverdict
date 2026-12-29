"""Tests for the hook decorators in marshmallow.decorators."""

import pytest

from marshmallow import (
    Schema,
    ValidationError,
    fields,
    post_dump,
    post_load,
    pre_dump,
    pre_load,
    validates,
    validates_schema,
)
from marshmallow.decorators import set_hook


@pytest.mark.parametrize(
    "decorator", [pre_load, post_load, pre_dump, post_dump, validates_schema]
)
def test_decorators_return_the_original_function(decorator):
    def bare(self, data, **kwargs):
        return data

    def configured(self, data, **kwargs):
        return data

    assert decorator(bare) is bare
    assert decorator()(configured) is configured


def test_set_hook_factory_returns_the_original_function():
    def hook(self, data, **kwargs):
        return data

    assert set_hook(None, "pre_load")(hook) is hook


@pytest.mark.parametrize(
    ("many", "data", "expected"),
    [
        (False, {"name": " Mick "}, {"name": "Mick"}),
        (True, [{"name": " Mick "}, {"name": "Keith "}], [{"name": "Mick"}, {"name": "Keith"}]),
    ],
)
def test_pre_load_and_post_load_handle_one_object_at_a_time(many, data, expected):
    class MySchema(Schema):
        name = fields.Str()

        @pre_load
        def strip(self, item, **kwargs):
            assert kwargs["many"] is many
            return {"name": item["name"].strip()}

        @post_load
        def wrap(self, item, **kwargs):
            assert kwargs["many"] is many
            return ("loaded", item)

    result = MySchema().load(data, many=many)

    if many:
        assert result == [("loaded", item) for item in expected]
    else:
        assert result == ("loaded", expected)


@pytest.mark.parametrize(
    ("many", "data", "expected"),
    [
        (False, {"name": "a"}, {"name": "A!"}),
        (True, [{"name": "a"}, {"name": "b"}], [{"name": "A!"}, {"name": "B!"}]),
    ],
)
def test_pre_dump_and_post_dump_handle_one_object_at_a_time(many, data, expected):
    class MySchema(Schema):
        name = fields.Str()

        @pre_dump
        def upper(self, obj, **kwargs):
            assert kwargs["many"] is many
            return {"name": obj["name"].upper()}

        @post_dump
        def exclaim(self, item, **kwargs):
            assert kwargs["many"] is many
            return {"name": item["name"] + "!"}

    assert MySchema().dump(data, many=many) == expected


@pytest.mark.parametrize(
    ("many", "namespace", "items"),
    [
        (False, "result", {"name": "Mick"}),
        (True, "results", [{"name": "Mick"}, {"name": "Keith"}]),
    ],
)
def test_pass_collection_hooks_receive_the_whole_envelope(many, namespace, items):
    class MySchema(Schema):
        name = fields.Str()

        @pre_load(pass_collection=True)
        def remove_envelope(self, data, many, **kwargs):
            namespace = "results" if many else "result"
            return data[namespace]

        @post_dump(pass_collection=True)
        def add_envelope(self, data, many, **kwargs):
            namespace = "results" if many else "result"
            return {namespace: data}

    schema = MySchema()

    assert schema.load({namespace: items}, many=many) == items
    assert schema.dump(items, many=many) == {namespace: items}


def test_pre_dump_and_post_load_pass_collection_receive_the_list():
    class MySchema(Schema):
        name = fields.Str()

        @pre_dump(pass_collection=True)
        def reverse(self, data, **kwargs):
            return list(reversed(data))

        @post_load(pass_collection=True)
        def count(self, data, **kwargs):
            return {"count": len(data), "items": data}

    items = [{"name": "a"}, {"name": "b"}]
    schema = MySchema(many=True)

    assert schema.dump(items) == [{"name": "b"}, {"name": "a"}]
    assert schema.load(items) == {"count": 2, "items": items}


@pytest.mark.parametrize("pass_collection", [False, True])
def test_post_load_pass_original_receives_input_before_deserializing(pass_collection):
    class MySchema(Schema):
        age = fields.Integer()

        @post_load(pass_original=True, pass_collection=pass_collection)
        def pair(self, data, original, **kwargs):
            return (data, original)

    result = MySchema(many=True).load([{"age": "1"}, {"age": "2"}])

    if pass_collection:
        assert result == ([{"age": 1}, {"age": 2}], [{"age": "1"}, {"age": "2"}])
    else:
        assert result == [({"age": 1}, {"age": "1"}), ({"age": 2}, {"age": "2"})]


def test_post_dump_pass_original_receives_object_before_serializing():
    class MySchema(Schema):
        name = fields.Str()

        @post_dump(pass_original=True)
        def add_secret(self, data, original, **kwargs):
            return {**data, "extra": original["secret"]}

    objects = [{"name": "a", "secret": 1}, {"name": "b", "secret": 2}]

    assert MySchema().dump(objects, many=True) == [
        {"name": "a", "extra": 1},
        {"name": "b", "extra": 2},
    ]


@pytest.mark.parametrize("decorator", [pre_load, post_load, validates_schema])
def test_load_hooks_receive_partial_many_and_unknown(decorator):
    received = []

    class MySchema(Schema):
        name = fields.Str(required=True)

        @decorator
        def record(self, data, **kwargs):
            received.append(kwargs)
            if decorator is not validates_schema:
                return data

    MySchema().load({}, partial=True, unknown="exclude")

    assert len(received) == 1
    assert received[0]["partial"] is True
    assert received[0]["many"] is False
    assert received[0]["unknown"] == "exclude"


@pytest.mark.parametrize(("age", "is_valid"), [(13, False), (14, True)])
def test_validates_checks_the_named_field(age, is_valid):
    class MySchema(Schema):
        age = fields.Integer(required=True)

        @validates("age")
        def validate_age(self, data, **kwargs):
            if data < 14:
                raise ValidationError("Too young!")

    errors = MySchema().validate({"age": age})

    assert errors == ({} if is_valid else {"age": ["Too young!"]})


def test_validates_accepts_multiple_fields_and_passes_data_key():
    received = []

    class MySchema(Schema):
        first = fields.Str(data_key="firstName")
        last = fields.Str()

        @validates("first", "last")
        def record(self, value, data_key):
            received.append((value, data_key))

    MySchema().load({"firstName": "Monty", "last": "Python"})

    assert sorted(received) == [("Monty", "firstName"), ("Python", "last")]


@pytest.mark.parametrize(("only_if_valid", "expected_calls"), [(True, 0), (False, 1)])
def test_validates_schema_skip_on_field_errors(only_if_valid, expected_calls):
    calls = []

    class MySchema(Schema):
        age = fields.Integer()
        name = fields.Str()

        @validates_schema(skip_on_field_errors=only_if_valid)
        def check(self, data, **kwargs):
            calls.append(data)

    errors = MySchema().validate({"age": "not a number", "name": "a"})

    assert "age" in errors
    assert len(calls) == expected_calls


def test_validates_schema_skips_on_field_errors_by_default():
    class MySchema(Schema):
        age = fields.Integer()
        name = fields.Str()

        @validates_schema
        def check(self, data, **kwargs):
            raise ValidationError("schema validator ran", "name")

    errors = MySchema().validate({"age": "not a number"})

    assert "age" in errors
    assert "name" not in errors

    # Without field errors the validator must run, so the skip above is meaningful.
    assert MySchema().validate({"age": 1}) == {"name": ["schema validator ran"]}


def test_validates_schema_checks_each_item_with_its_original_data():
    class MySchema(Schema):
        age = fields.Integer()

        @validates_schema(pass_original=True)
        def check(self, data, original, **kwargs):
            if data["age"] > 1:
                raise ValidationError(f"got {original['age']!r}", "age")

    errors = MySchema().validate([{"age": "1"}, {"age": "2"}], many=True)

    assert errors == {1: {"age": ["got '2'"]}}


def test_validates_schema_pass_collection_receives_all_items():
    class MySchema(Schema):
        name = fields.Str()

        @validates_schema(pass_collection=True, pass_original=True)
        def unique_names(self, data, original, many, **kwargs):
            assert many is True
            assert original == [{"name": "a"}, {"name": "a"}]
            if len({item["name"] for item in data}) != len(data):
                raise ValidationError("duplicate names", "name")

    errors = MySchema().validate([{"name": "a"}, {"name": "a"}], many=True)

    assert errors == {"name": ["duplicate names"]}


def test_one_method_can_be_registered_for_several_hooks():
    class MySchema(Schema):
        name = fields.Str()

        @pre_load
        @post_dump
        def upper(self, data, **kwargs):
            return {"name": data["name"].upper()}

    schema = MySchema()

    assert schema.load({"name": "a"}) == {"name": "A"}
    assert schema.dump({"name": "b"}) == {"name": "B"}
