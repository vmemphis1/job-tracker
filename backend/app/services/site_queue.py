"""Work on many sites at the same time, but only on a few pages from each."""
from __future__ import annotations

import concurrent.futures as cf
import threading
from collections import Counter, defaultdict, deque
from collections.abc import Callable, Hashable
from typing import Any

from app.pages_first import step_aside


class SiteQueue:
    """Each site has its own line, so a slow site never holds up the others.

    After every task the site goes to the back of the pool, which lets a site with
    one page finish long before a site with hundreds.
    """

    def __init__(self, workers: int):
        self._pool = cf.ThreadPoolExecutor(max_workers=workers)
        self._lock = threading.Lock()
        self._waiting: dict[Hashable, deque] = defaultdict(deque)
        self._active: Counter = Counter()

    def submit(self, site: Hashable, limit: int, task: Callable, *args: Any) -> cf.Future:
        future: cf.Future = cf.Future()
        with self._lock:
            self._waiting[site].append((future, task, args))
            if self._active[site] >= limit:
                return future
            self._active[site] += 1
        self._pool.submit(self._next, site)
        return future

    def _next(self, site: Hashable) -> None:
        with self._lock:
            if not self._waiting[site]:
                self._active[site] -= 1
                return
            future, task, args = self._waiting[site].popleft()
        step_aside()
        try:
            future.set_result(task(*args))
        except BaseException as exc:  # noqa: BLE001
            future.set_exception(exc)
        try:
            self._pool.submit(self._next, site)
        except RuntimeError:
            pass  # The scan stopped early and nobody is waiting for the rest.

    def __enter__(self) -> SiteQueue:
        return self

    def __exit__(self, kind, *_: Any) -> None:
        self._pool.shutdown(wait=True, cancel_futures=kind is not None)
