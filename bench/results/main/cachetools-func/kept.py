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
def test_repeated_call_is_memoized(decorator):
    cached_func, calls = recording(decorator(maxsize=4))

    assert cached_func(1) == 1
    assert cached_func(1) == 1

    assert calls == [1]
    info = cached_func.cache_info()
    assert (info.hits, info.misses, info.maxsize, info.currsize) == (1, 1, 4, 1)


@pytest.mark.parametrize("decorator", DECORATORS)
@pytest.mark.parametrize("bare", [True, False])
def test_default_maxsize_is_128(decorator, bare):
    cached_func, _ = recording(decorator if bare else decorator())

    for i in range(129):
        assert cached_func(i) == i

    assert cached_func.cache_parameters() == {"maxsize": 128, "typed": False}
    assert cached_func.cache_info().maxsize == 128
    assert cached_func.cache_info().currsize == 128


@pytest.mark.parametrize("decorator", DECORATORS)
def test_maxsize_none_is_unbounded(decorator):
    cached_func, calls = recording(decorator(maxsize=None))

    for _ in range(2):
        for i in range(200):
            assert cached_func(i) == i

    assert calls == list(range(200))
    assert cached_func.cache_parameters() == {"maxsize": None, "typed": False}
    assert cached_func.cache_info().maxsize is None
    assert cached_func.cache_info().currsize == 200


@pytest.mark.parametrize("decorator", DECORATORS)
def test_maxsize_zero_stores_nothing(decorator):
    cached_func, calls = recording(decorator(maxsize=0))

    assert cached_func(1) == 1
    assert cached_func(1) == 1

    assert calls == [1, 1]
    assert cached_func.cache_info().currsize == 0


@pytest.mark.parametrize("decorator", DECORATORS)
def test_typed_true_separates_argument_types(decorator):
    cached_func, _ = recording(decorator(typed=True))

    assert type(cached_func(1)) is int
    assert type(cached_func(1.0)) is float
    assert cached_func.cache_info().misses == 2
    assert cached_func.cache_parameters() == {"maxsize": 128, "typed": True}


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("decorator", DECORATORS)
def test_untyped_shares_equal_arguments(decorator):
    cached_func, _ = recording(decorator())

    cached_func("x", 1)
    cached_func("x", 1.0)

    assert cached_func.cache_info().hits == 1
    assert cached_func.cache_info().misses == 1


@pytest.mark.parametrize("decorator", DECORATORS)
def test_cache_clear_discards_results_and_statistics(decorator):
    cached_func, calls = recording(decorator())
    cached_func(1)
    cached_func(1)

    cached_func.cache_clear()

    info = cached_func.cache_info()
    assert (info.hits, info.misses, info.currsize) == (0, 0, 0)
    cached_func(1)
    assert calls == [1, 1]


@pytest.mark.parametrize("decorator", DECORATORS)
def test_exceptions_are_not_cached(decorator):
    attempts = []

    @decorator()
    def flaky(x):
        attempts.append(x)
        if len(attempts) == 1:
            raise KeyError("first attempt")
        return x

    with pytest.raises(KeyError, match="first attempt"):
        flaky(1)

    assert flaky(1) == 1
    assert attempts == [1, 1]


@pytest.mark.parametrize("decorator", DECORATORS)
def test_unhashable_argument_raises_type_error(decorator):
    cached_func, calls = recording(decorator())

    with pytest.raises(TypeError):
        cached_func([1])

    assert calls == []


@pytest.mark.parametrize("decorator", DECORATORS)
def test_wrapper_preserves_function_metadata(decorator):
    def documented(x):
        """Documented function."""
        return x

    wrapper = decorator()(documented)

    assert wrapper.__name__ == "documented"
    assert wrapper.__doc__ == "Documented function."
    assert wrapper.__wrapped__ is documented


@pytest.mark.parametrize(
    "decorator, accesses, kept, evicted",
    [
        (func.fifo_cache, [1, 2, 1, 3], [2, 3], 1),
        (func.lru_cache, [1, 2, 1, 3], [1, 3], 2),
        (func.lfu_cache, [1, 1, 2, 3], [1, 3], 2),
        (func.ttl_cache, [1, 2, 1, 3], [1, 3], 2),
    ],
)
def test_eviction_policy(decorator, accesses, kept, evicted):
    cached_func, calls = recording(decorator(maxsize=2))
    for value in accesses:
        cached_func(value)

    calls.clear()
    for value in kept:
        cached_func(value)
    assert calls == []

    cached_func(evicted)
    assert calls == [evicted]


def test_rr_cache_evicts_the_key_returned_by_choice():
    def choose_two(candidates):
        keys = list(candidates)
        # (2,) is gone after the first eviction, so later evictions need a fallback
        return next((key for key in keys if key == (2,)), keys[0])

    cached_func, calls = recording(func.rr_cache(maxsize=2, choice=choose_two))
    for value in [1, 2, 3]:
        cached_func(value)

    calls.clear()
    cached_func(1)
    cached_func(3)
    assert calls == []

    cached_func(2)
    assert calls == [2]


@pytest.mark.parametrize("maxsize", [4, None])
def test_ttl_cache_expires_each_item_separately(maxsize):
    timer = FakeTimer()
    cached_func, calls = recording(
        func.ttl_cache(maxsize=maxsize, ttl=10, timer=timer)
    )
    cached_func(1)
    timer.now = 5
    cached_func(2)
    timer.now = 9
    cached_func(1)
    assert calls == [1, 2]

    timer.now = 11
    cached_func(2)
    cached_func(1)
    assert calls == [1, 2, 1]


def test_ttl_cache_default_ttl_is_600():
    timer = FakeTimer()
    cached_func, calls = recording(func.ttl_cache(timer=timer))
    cached_func(1)

    timer.now = 599
    cached_func(1)
    assert calls == [1]

    timer.now = 601
    cached_func(1)
    assert calls == [1, 1]
