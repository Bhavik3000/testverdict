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


def test_get_str_of_wrapped_exception_has_traceback_and_message():
    wrapped, _ = _wrap_handled('msg')

    result = wrapped.get_str()

    assert result.startswith('Traceback (most recent call last):\n')
    assert "raise ValueError('boom')" in result
    assert result.endswith('MathError: msg (caused by ValueError: boom)')
