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


def test_get_str_without_cause_returns_message():
    # Fails due to a module bug: root_cause is never set when there is no
    # cause, so get_str() raises AttributeError.
    err = MathError('plain message')

    result = err.get_str()

    assert 'plain message' in result
    assert 'caused by' not in result
