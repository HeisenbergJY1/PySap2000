# -*- coding: utf-8 -*-
"""Helpers for long blocking SAP2000 operations.

Heartbeat callbacks receive elapsed seconds only. They must not call SAP2000
or touch COM objects from the background thread.
"""

from __future__ import annotations

import threading
import time
from typing import Callable, TypeVar, Union


T = TypeVar("T")


def print_elapsed_heartbeat(label: str) -> Callable[[float], None]:
    """Return a heartbeat callback that prints elapsed time."""

    def _heartbeat(elapsed_s: float) -> None:
        print(f"{label} is still running ({elapsed_s:.0f}s elapsed).", flush=True)

    return _heartbeat


def run_with_heartbeat(
    operation: Callable[[], T],
    *,
    interval_seconds: float = 5.0,
    heartbeat: Union[Callable[[float], None], None] = None,
) -> T:
    """Run a blocking operation while emitting elapsed-time heartbeats."""

    if interval_seconds <= 0:
        raise ValueError("interval_seconds must be greater than 0.")

    stop = threading.Event()
    started = time.monotonic()

    def _loop() -> None:
        while not stop.wait(interval_seconds):
            if heartbeat is not None:
                heartbeat(time.monotonic() - started)

    thread = threading.Thread(
        target=_loop,
        name="pysap2000-long-task-heartbeat",
        daemon=True,
    )
    thread.start()
    try:
        return operation()
    finally:
        stop.set()
        thread.join(timeout=min(interval_seconds, 1.0))
