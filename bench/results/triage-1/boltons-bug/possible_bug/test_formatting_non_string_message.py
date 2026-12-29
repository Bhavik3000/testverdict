import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


def _raise_zero_division():
    return 1 / 0


def test_formatting_non_string_message():
    try:
        _raise_zero_division()
    except ZeroDivisionError as exc:
        err = MathError(exc, 404)

    for text in (str(err), err.get_str()):
        assert '404' in text
        assert 'ZeroDivisionError: division by zero' in text
