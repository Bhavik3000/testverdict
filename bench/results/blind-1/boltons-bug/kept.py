import sys
import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


def _raise_zero_division():
    return 1 / 0


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('args', [(), ('plain',), ('plain', 'extra')])
def test_no_cause_behaves_like_normal_exception(args):
    err = MathError(*args)

    assert err.cause is None
    assert err.args == args
    assert str(err) == str(ValueError(*args))


def test_wrapping_records_cause_and_root_cause():
    original = KeyError('k')

    err = MathError(original, 'lookup failed')

    assert isinstance(err, ExceptionCauseMixin)
    assert isinstance(err, ValueError)
    assert err.cause is original
    assert err.root_cause is original


def test_full_trace_captured_when_cause_is_current_exception():
    try:
        _raise_zero_division()
    except ZeroDivisionError as exc:
        err = MathError(exc, 'bad math')

    names = [item.name for item in err.full_trace]
    this_test = 'test_full_trace_captured_when_cause_is_current_exception'
    assert names[-2:] == [this_test, '_raise_zero_division']
    assert names.count(this_test) == 1


def test_rewrapping_keeps_root_cause_and_copies_trace():
    try:
        _raise_zero_division()
    except ZeroDivisionError as exc:
        original = exc
        inner = MathError(exc, 'inner')

    outer = MathError(inner, 'outer')

    assert outer.cause is inner
    assert outer.root_cause is original
    assert outer.full_trace == inner.full_trace
    assert outer.full_trace is not inner.full_trace


# Records what the code does now. Nothing in the project says it is right.
def test_trace_captured_when_root_cause_is_current_exception():
    original = KeyError('k')
    inner = MathError(original, 'inner')

    try:
        raise original
    except KeyError:
        outer = MathError(inner, 'outer')

    assert outer.root_cause is original
    assert outer.full_trace[-1].name == (
        'test_trace_captured_when_root_cause_is_current_exception')


# Records what the code does now. Nothing in the project says it is right.
def test_str_and_get_str_include_traceback_message_and_cause(monkeypatch):
    # Keep the runner's outer frames, some with no source, out of the trace.
    # Unavailable source is covered by its own test.
    monkeypatch.setattr(sys, 'tracebacklimit', 2, raising=False)
    try:
        _raise_zero_division()
    except ZeroDivisionError as exc:
        err = MathError(exc, 'bad math')

    summary = ('MathError: bad math (caused by '
               'ZeroDivisionError: division by zero)')
    text = str(err)
    assert text.startswith(
        'bad math --- Wrapped traceback (most recent call last):\n')
    assert text.endswith(summary)

    formatted = err.get_str()
    assert formatted.startswith('Traceback (most recent call last):\n')
    assert 'return 1 / 0' in formatted
    assert formatted.endswith(summary)


# Records what the code does now. Nothing in the project says it is right.
def test_wrapping_without_message_names_the_cause(monkeypatch):
    # Keep the runner's outer frames, some with no source, out of the trace.
    monkeypatch.setattr(sys, 'tracebacklimit', 2, raising=False)
    try:
        _raise_zero_division()
    except ZeroDivisionError as exc:
        err = MathError(exc)

    text = str(err)
    assert ' --- ' not in text
    assert text.endswith('caused by ZeroDivisionError: division by zero')


def test_example_main_preserves_original_root_cause(monkeypatch):
    # Keep the runner's outer frames, some with no source, out of the trace.
    monkeypatch.setattr(sys, 'tracebacklimit', 2, raising=False)
    with pytest.raises(MathError) as excinfo:
        main()

    err = excinfo.value
    assert isinstance(err.cause, MathError)
    assert isinstance(err.root_cause, ZeroDivisionError)
    assert err.root_cause is err.cause.cause
    assert err.full_trace[-1].name == 'whoops_math'
    assert str(err).endswith(
        'MathError: hi (caused by ZeroDivisionError: division by zero)')
