import sys
import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


def _raise_zero_division():
    return 1 / 0


def test_formatting_non_string_message(monkeypatch):
    # Module bug: a non-string message is passed to ''.join() unconverted,
    # so formatting raises TypeError.
    # Keep the runner's outer frames, some with no source, out of the trace,
    # so that this test exercises only the non-string message.
    monkeypatch.setattr(sys, 'tracebacklimit', 2, raising=False)
    try:
        _raise_zero_division()
    except ZeroDivisionError as exc:
        err = MathError(exc, 404)

    for text in (str(err), err.get_str()):
        assert '404' in text
        assert 'ZeroDivisionError: division by zero' in text
