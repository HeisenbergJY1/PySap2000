# -*- coding: utf-8 -*-
"""Tests for long SAP2000 task heartbeat helpers."""

from __future__ import annotations

import threading
import time

import pytest

from PySap2000.utils.long_task import run_with_heartbeat


def test_run_with_heartbeat_returns_result_and_emits_elapsed_callback():
    release = threading.Event()
    messages: list[float] = []

    def blocking_operation():
        release.wait(timeout=1.0)
        return 42

    def heartbeat(elapsed_s: float) -> None:
        messages.append(elapsed_s)
        release.set()

    result = run_with_heartbeat(
        blocking_operation,
        interval_seconds=0.01,
        heartbeat=heartbeat,
    )

    assert result == 42
    assert messages
    assert all(value >= 0 for value in messages)


def test_run_with_heartbeat_propagates_operation_errors():
    def failing_operation():
        raise RuntimeError("design failed")

    with pytest.raises(RuntimeError, match="design failed"):
        run_with_heartbeat(
            failing_operation,
            interval_seconds=0.01,
            heartbeat=lambda elapsed_s: None,
        )

