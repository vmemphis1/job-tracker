"""Give back the memory that a scan needed. Linux holds on to it, which adds up on a Raspberry Pi that runs for weeks."""
from __future__ import annotations

import ctypes
import gc
import sys
from typing import Any

M_ARENA_MAX = -8  # From malloc.h


def allocator() -> Any:
    """The part of Linux that hands out memory. Other systems, such as macOS, need no help with this."""
    library = ctypes.CDLL(None) if sys.platform == "linux" else None
    return library if hasattr(library, "mallopt") and hasattr(library, "malloc_trim") else None


def share_memory() -> None:
    """Let all threads use the same two supplies of memory. By default, dozens of threads each build up their own."""
    if linux := allocator():
        linux.mallopt(M_ARENA_MAX, 2)


def release_memory() -> None:
    gc.collect()  # The parts of a finished scan refer to each other, which would keep all of its job lists for longer.
    if linux := allocator():
        linux.malloc_trim(0)
