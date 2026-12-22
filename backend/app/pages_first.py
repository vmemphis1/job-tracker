"""Let pages load at once while a scan is running.

Python runs one thread at a time, and a scan keeps dozens of them busy. A page would wait behind them for every
step it takes, which adds up to seconds on a Raspberry Pi. So a scan pauses for the moment that a page needs.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar

# A request that takes longer than this is waiting for something else, such as an AI service.
LONGEST_PAUSE = 3.0

# Whether this thread works for a page itself, for example to read the ad of a job that was opened.
for_page: ContextVar[bool] = ContextVar("for_page", default=False)

_loading: list[float] = []  # For each page, the time by which a scan goes on without waiting for it.
_pause_ends = 0.0
_pause_over = threading.Event()


@contextmanager
def page_loading() -> Iterator[None]:
    """Only for the thread that receives the requests."""
    global _pause_ends
    limit = time.monotonic() + LONGEST_PAUSE
    _loading.append(limit)
    _pause_over.clear()
    _pause_ends = limit
    mark = for_page.set(True)
    try:
        yield
    finally:
        for_page.reset(mark)
        _loading.remove(limit)
        _pause_ends = max(_loading, default=0.0)
        if _pause_ends <= time.monotonic():
            _pause_over.set()


def helpers(count: int) -> ThreadPoolExecutor:
    """Threads that share the work of this one. If a page is waiting for it, they do not wait for that page."""
    return ThreadPoolExecutor(count, initializer=for_page.set, initargs=(for_page.get(),))


def step_aside() -> None:
    """Pause while a page is loading. The threads of a scan call this between small pieces of work."""
    if for_page.get():
        return
    while (left := _pause_ends - time.monotonic()) > 0:
        _pause_over.wait(left)
