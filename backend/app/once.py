"""Share one slow result between threads."""
from __future__ import annotations

import threading
from collections.abc import Callable
from functools import wraps
from typing import TypeVar

Result = TypeVar("Result")


def once(function: Callable[[], Result]) -> Callable[[], Result]:
    """Run a function the first time its result is needed. Threads that ask meanwhile wait instead of repeating the work."""
    lock = threading.Lock()
    results: list[Result] = []

    @wraps(function)
    def shared() -> Result:
        if not results:
            with lock:
                if not results:
                    results.append(function())
        return results[0]

    return shared
