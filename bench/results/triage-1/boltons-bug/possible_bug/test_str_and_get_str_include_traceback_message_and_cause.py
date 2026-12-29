import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


def _raise_zero_division():
    return 1 / 0


def test_str_and_get_str_include_traceback_message_and_cause():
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
