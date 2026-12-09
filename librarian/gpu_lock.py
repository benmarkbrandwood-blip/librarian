"""Process-level GPU lock shared with free-workers.

Lock path: ~/.cache/llm-gpu.lock
Both projects must use this exact path for the lock to work cross-process.
"""
from __future__ import annotations

import sys
import time
from contextlib import contextmanager
from pathlib import Path

LOCK_PATH = Path.home() / ".cache" / "llm-gpu.lock"


@contextmanager
def gpu_lock(timeout_s: float = 120.0):
    """Acquire the shared GPU lock. Yields when held; raises TimeoutError on timeout."""
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    fh = open(LOCK_PATH, "w")
    try:
        _acquire(fh, timeout_s)
        try:
            yield
        finally:
            _release(fh)
    finally:
        fh.close()


def _acquire(fh, timeout_s: float) -> None:
    deadline = time.monotonic() + timeout_s
    if sys.platform == "win32":
        import msvcrt
        while True:
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"GPU lock not acquired within {timeout_s}s")
                time.sleep(1)
    else:
        import fcntl
        while True:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"GPU lock not acquired within {timeout_s}s")
                time.sleep(1)


def _release(fh) -> None:
    if sys.platform == "win32":
        import msvcrt
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
