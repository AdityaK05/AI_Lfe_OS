import time
from concurrent.futures import ThreadPoolExecutor

from app.memory_manager import _Singleton


def test_concurrent_first_calls_build_once():
    calls = []

    def slow_factory():
        calls.append(1)
        time.sleep(0.05)
        return object()

    get = _Singleton(slow_factory)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: get(), range(8)))

    assert len(calls) == 1
    assert len({id(result) for result in results}) == 1
