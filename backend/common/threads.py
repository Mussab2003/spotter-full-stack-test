from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context


def map_in_threads[T, R](function: Callable[[T], R], items: Iterable[T], workers: int) -> list[R]:
    """Like `map`, but parallel, and log lines from the threads keep their request ID."""
    with ThreadPoolExecutor(workers) as pool:
        jobs = [pool.submit(copy_context().run, function, item) for item in items]
        return [job.result() for job in jobs]
