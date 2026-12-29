from collections import OrderedDict
from types import SimpleNamespace

import pytest

from structlog._base import BoundLoggerBase, get_context
from structlog.exceptions import DropEvent


def make_logger(context=None, processors=(), logger=None):
    return BoundLoggerBase(
        logger, list(processors), {} if context is None else context
    )


def echo_logger():
    return SimpleNamespace(info=lambda *args, **kw: (args, kw))


def test_bind_adds_values_without_changing_original():
    original = make_logger({"a": 1, "b": 2})

    bound = original.bind(b=3, c=4)

    assert get_context(bound) == {"a": 1, "b": 3, "c": 4}
    assert get_context(original) == {"a": 1, "b": 2}


def test_bind_keeps_logger_subclass_and_context_class():
    class Wrapper(BoundLoggerBase):
        pass

    original = Wrapper(None, [], OrderedDict(a=1))

    bound = original.bind(b=2)

    assert type(bound) is Wrapper
    assert type(get_context(bound)) is OrderedDict
    assert list(get_context(bound).items()) == [("a", 1), ("b", 2)]


@pytest.mark.parametrize("method", ["unbind", "try_unbind"])
def test_removing_keys_returns_new_logger(method):
    original = make_logger({"a": 1, "b": 2, "c": 3})

    result = getattr(original, method)("a", "c")

    assert get_context(result) == {"b": 2}
    assert get_context(original) == {"a": 1, "b": 2, "c": 3}


def test_unbind_missing_key_raises_and_leaves_original():
    original = make_logger({"a": 1})

    with pytest.raises(KeyError):
        original.unbind("a", "missing")

    assert get_context(original) == {"a": 1}


def test_try_unbind_ignores_missing_keys():
    original = make_logger({"a": 1, "b": 2})

    result = original.try_unbind("missing", "a")

    assert get_context(result) == {"b": 2}


def test_new_returns_logger_with_only_new_values():
    original = make_logger({"a": 1})

    result = original.new(b=2)

    assert get_context(result) == {"b": 2}


# Records what the code does now. Nothing in the project says it is right.
def test_equality_depends_on_context():
    first = make_logger({"a": 1})
    same = make_logger({"a": 1})
    different = make_logger({"a": 2})

    assert first == same
    assert not (first != same)
    assert first != different
    assert not (first == different)


# Records what the code does now. Nothing in the project says it is right.
def test_logger_is_not_equal_to_object_without_context():
    logger = make_logger()

    assert not (logger == object())
    assert logger != object()


# Records what the code does now. Nothing in the project says it is right.
def test_repr_shows_class_context_and_processors():
    logger = make_logger({"a": 1})

    assert repr(logger) == (
        "<BoundLoggerBase(context={'a': 1}, processors=[])>"
    )


def test_get_context_returns_actual_context_object():
    context = {"a": 1}

    assert get_context(make_logger(context)) is context


def test_process_event_merges_context_and_event_kw():
    logger = make_logger({"a": 1, "b": 2})

    args, kw = logger._process_event("info", "hello", {"b": 3, "c": 4})

    assert args == ()
    assert kw == {"a": 1, "b": 3, "c": 4, "event": "hello"}
    assert get_context(logger) == {"a": 1, "b": 2}


# Records what the code does now. Nothing in the project says it is right.
def test_process_event_without_event_adds_no_event_key():
    logger = make_logger({"a": 1})

    args, kw = logger._process_event("info", None, {})

    assert args == ()
    assert kw == {"a": 1}


def test_process_event_chains_processors_and_passes_arguments():
    wrapped = object()

    def first(logger, method_name, event_dict):
        event_dict["seen"] = (logger, method_name)
        return event_dict

    def second(logger, method_name, event_dict):
        event_dict["after_first"] = "seen" in event_dict
        return event_dict

    logger = make_logger(processors=[first, second], logger=wrapped)

    _, kw = logger._process_event("warning", "hi", {})

    assert kw == {
        "event": "hi",
        "seen": (wrapped, "warning"),
        "after_first": True,
    }


@pytest.mark.parametrize("output", ["text", b"bytes", bytearray(b"array")])
def test_process_event_wraps_string_like_output(output):
    logger = make_logger(processors=[lambda *_: output])

    assert logger._process_event("info", "hi", {}) == ((output,), {})


# Records what the code does now. Nothing in the project says it is right.
def test_process_event_passes_tuple_through():
    output = (("x", 1), {"k": "v"})
    logger = make_logger(processors=[lambda *_: output])

    assert logger._process_event("info", "hi", {}) == output


@pytest.mark.parametrize("output", [None, 42, ["a"]])
def test_process_event_rejects_invalid_output(output):
    logger = make_logger(processors=[lambda *_: output])

    with pytest.raises(ValueError, match="appropriate value"):
        logger._process_event("info", "hi", {})


def test_proxy_to_logger_calls_method_and_returns_result():
    logger = make_logger({"a": 1}, logger=echo_logger())

    result = logger._proxy_to_logger("info", "hi", b=2)

    assert result == ((), {"a": 1, "b": 2, "event": "hi"})


def test_proxy_to_logger_drop_event_skips_logger():
    emitted = []

    def drop(logger, method_name, event_dict):
        raise DropEvent

    wrapped = SimpleNamespace(info=lambda **kw: emitted.append(kw))
    logger = make_logger(processors=[drop], logger=wrapped)

    assert logger._proxy_to_logger("info", "hi") is None
    assert emitted == []
