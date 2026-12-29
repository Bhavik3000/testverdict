import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


def _raise_zero_division():
    return 1 / 0


def test_example_main_preserves_original_root_cause():
    with pytest.raises(MathError) as excinfo:
        main()

    err = excinfo.value
    assert isinstance(err.cause, MathError)
    assert isinstance(err.root_cause, ZeroDivisionError)
    assert err.root_cause is err.cause.cause
    assert err.full_trace[-1].name == 'whoops_math'
    assert str(err).endswith(
        'MathError: hi (caused by ZeroDivisionError: division by zero)')
