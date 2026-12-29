import sys
import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


def _raise_zero_division():
    return 1 / 0


def test_formatting_traceback_with_unavailable_source(monkeypatch):
    # Module bug: _DeferredLine.__str__ returns None when the source line is
    # unavailable. The limit leaves the '<no-source>' frame as the only one
    # without source.
    monkeypatch.setattr(sys, 'tracebacklimit', 2, raising=False)
    code = compile('raise KeyError("k")', '<no-source>', 'exec')
    try:
        exec(code, {})
    except KeyError as exc:
        err = MathError(exc, 'generated code failed')

    for text in (str(err), err.get_str()):
        assert '<no-source>' in text
        assert "KeyError: 'k'" in text
