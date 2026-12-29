import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


def _raise_zero_division():
    return 1 / 0


def test_formatting_traceback_with_unavailable_source():
    code = compile('raise KeyError("k")', '<no-source>', 'exec')
    try:
        exec(code, {})
    except KeyError as exc:
        err = MathError(exc, 'generated code failed')

    for text in (str(err), err.get_str()):
        assert '<no-source>' in text
        assert "KeyError: 'k'" in text
