import traceback

import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


class_under_test = ExceptionCauseMixin


def _fail():
    raise ValueError('boom')


def _wrap_handled(*args):
    try:
        _fail()
    except ValueError as exc:
        return MathError(exc, *args), exc


def test_str_of_wrapped_handled_exception_includes_trace():
    wrapped, _ = _wrap_handled('msg')

    result = str(wrapped)

    assert result.startswith(
        'msg --- Wrapped traceback (most recent call last):\n')
    assert "raise ValueError('boom')" in result
    assert result.endswith('MathError: msg (caused by ValueError: boom)')
