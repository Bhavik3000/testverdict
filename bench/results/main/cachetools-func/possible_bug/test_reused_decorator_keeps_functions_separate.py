import pytest

from cachetools import func

DECORATORS = [
    func.fifo_cache,
    func.lfu_cache,
    func.lru_cache,
    func.rr_cache,
    func.ttl_cache,
]


def recording(decorator):
    """Return a decorated identity function and the list of real calls."""
    calls = []

    @decorator
    def identity(*args, **kwargs):
        calls.append(args[0] if args else kwargs)
        return args[0] if args else kwargs

    return identity, calls


class FakeTimer:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now


@pytest.mark.parametrize("decorator", DECORATORS)
@pytest.mark.parametrize("maxsize", [4, None])
def test_reused_decorator_keeps_functions_separate(decorator, maxsize):
    memoize = decorator(maxsize=maxsize)

    @memoize
    def double(x):
        return x * 2

    @memoize
    def negate(x):
        return -x

    assert double(3) == 6
    assert negate(3) == -3
