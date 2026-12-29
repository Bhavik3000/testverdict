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


def test_cause_and_root_cause_are_recorded():
    original = ValueError('boom')

    wrapped = MathError(original, 'wrapper')

    assert wrapped.cause is original
    assert wrapped.root_cause is original


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('args', [(), ('msg',), ('msg', 2)])
def test_without_cause_behaves_like_plain_exception(args):
    err = class_under_test(*args)

    assert err.cause is None
    assert err.args == args
    assert str(err) == str(Exception(*args))


# Records what the code does now. Nothing in the project says it is right.
def test_nested_wrapping_keeps_original_root_cause_and_trace():
    inner, original = _wrap_handled('inner')

    outer = MathError(inner, 'outer')

    assert outer.cause is inner
    assert outer.root_cause is original
    assert outer.full_trace == inner.full_trace
    assert outer.full_trace is not inner.full_trace


def test_trace_runs_from_caller_to_raise_site():
    wrapped, _ = _wrap_handled('msg')

    names = [item.name for item in wrapped.full_trace]

    assert names[-3:] == ['test_trace_runs_from_caller_to_raise_site',
                          '_wrap_handled',
                          '_fail']


# Records what the code does now. Nothing in the project says it is right.
def test_str_of_wrapped_handled_exception_includes_trace(monkeypatch):
    # keep outer test-runner frames, which may lack source, out of the trace
    monkeypatch.setattr(sys, 'tracebacklimit', 2, raising=False)
    wrapped, _ = _wrap_handled('msg')

    result = str(wrapped)

    assert result.startswith(
        'msg --- Wrapped traceback (most recent call last):\n')
    assert "raise ValueError('boom')" in result
    assert result.endswith('MathError: msg (caused by ValueError: boom)')


def test_get_str_of_wrapped_exception_has_traceback_and_message(monkeypatch):
    # keep outer test-runner frames, which may lack source, out of the trace
    monkeypatch.setattr(sys, 'tracebacklimit', 2, raising=False)
    wrapped, _ = _wrap_handled('msg')

    result = wrapped.get_str()

    assert result.startswith('Traceback (most recent call last):\n')
    assert "raise ValueError('boom')" in result
    assert result.endswith('MathError: msg (caused by ValueError: boom)')


def test_example_main_chains_back_to_zero_division(monkeypatch):
    # keep outer test-runner frames, which may lack source, out of the trace
    monkeypatch.setattr(sys, 'tracebacklimit', 2, raising=False)
    with pytest.raises(MathError) as excinfo:
        main()

    err = excinfo.value
    assert isinstance(err.cause, MathError)
    assert isinstance(err.root_cause, ZeroDivisionError)
    assert err.full_trace[-1].name == 'whoops_math'
    assert traceback.format_list(err.full_trace)
