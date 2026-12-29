import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


def _raise_zero_division():
    return 1 / 0


def test_wrapping_without_message_names_the_cause():
    try:
        _raise_zero_division()
    except ZeroDivisionError as exc:
        err = MathError(exc)

    text = str(err)
    assert ' --- ' not in text
    assert text.endswith('caused by ZeroDivisionError: division by zero')
