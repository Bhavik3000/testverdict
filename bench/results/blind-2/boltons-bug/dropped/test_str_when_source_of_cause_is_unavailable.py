import sys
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


def test_str_when_source_of_cause_is_unavailable():
    # Fails due to a module bug: _DeferredLine.__str__ returns None when the
    # source line cannot be read, so str() raises TypeError.
    code = compile("raise ValueError('boom')", '<no-source>', 'exec')
    try:
        exec(code, {})
    except ValueError as exc:
        wrapped = MathError(exc, 'msg')

    result = str(wrapped)

    assert '<no-source>' in result
    assert result.endswith('MathError: msg (caused by ValueError: boom)')
