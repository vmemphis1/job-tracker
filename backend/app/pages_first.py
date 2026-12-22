"""Let pages load at once while a scan is running.

Python runs one thread at a time, and a scan keeps dozens of them busy. A page would wait behind them for every
step it takes, which adds up to seconds on a Raspberry Pi. So a scan pauses for the moment that a page needs.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

# A request that takes longer than this is waiting for something else, such as an AI service.
LONGEST_PAUSE = 1.0

# Whether this thread works for a page itself, for example to read the ad of a job that was opened.
for_page: ContextVar[bool] = ContextVar("for_page", default=False)

_loading = 0
_pause_ends = 0.0
_all_loaded = threading.Event()


@contextmanager
def page_loading() -> Iterator[None]:
    """Only for the thread that receives the requests."""
    global _loading, _pause_ends
    _loading += 1
    _all_loaded.clear()
    _pause_ends = time.monotonic() + LONGEST_PAUSE
    mark = for_page.set(True)
    try:
        yield
    finally:
        for_page.reset(mark)
        _loading -= 1
        if not _loading:
            _pause_ends = 0.0
            _all_loaded.set()


def step_aside() -> None:
    """Pause while a page is loading. The threads of a scan call this between small pieces of work."""
    if for_page.get():
        return
    while (left := _pause_ends - time.monotonic()) > 0:
        _all_loaded.wait(left)
