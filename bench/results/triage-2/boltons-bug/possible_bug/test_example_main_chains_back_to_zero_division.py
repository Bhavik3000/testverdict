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


def test_example_main_chains_back_to_zero_division():
    with pytest.raises(MathError) as excinfo:
        main()

    err = excinfo.value
    assert isinstance(err.cause, MathError)
    assert isinstance(err.root_cause, ZeroDivisionError)
    assert err.full_trace[-1].name == 'whoops_math'
    assert traceback.format_list(err.full_trace)
