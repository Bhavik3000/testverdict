import sys
import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


def _raise_zero_division():
    return 1 / 0


@pytest.mark.parametrize('handling_other', [False, True])
def test_formatting_cause_without_captured_traceback(handling_other):
    # Module bug: full_trace is never set when the cause has no captured
    # traceback, so formatting raises AttributeError.
    cause = KeyError('missing')
    if handling_other:
        try:
            raise RuntimeError('unrelated')
        except RuntimeError:
            err = MathError(cause, 'lookup failed')
    else:
        err = MathError(cause, 'lookup failed')

    for text in (str(err), err.get_str()):
        assert 'lookup failed' in text
        assert "KeyError: 'missing'" in text
        assert 'unrelated' not in text
