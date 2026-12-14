"""Optional, throttled progress callbacks independent of any UI or host."""
from time import perf_counter


class ProgressReporter:
    """Report real stage/count changes without letting a UI failure abort work.

    Callbacks receive ``(stage, completed, total)``. Unknown counts are ``None``;
    counts belong to the current stage, not the overall operation. Intermediate
    updates are limited to once per second; stage starts and ends are immediate.
    """

    def __init__(self, callback=None):
        self.callback = callback
        self._last_event = None
        self._last_time = 0.0

    def __call__(self, stage, completed=None, total=None):
        if self.callback is None:
            return
        event = (stage, completed, total)
        if event == self._last_event:
            return
        now = perf_counter()
        same_stage = self._last_event is not None and self._last_event[0] == stage
        boundary = completed == 0 or (total is not None and completed == total)
        if same_stage and not boundary and now - self._last_time < 1.0:
            return
        self._last_event, self._last_time = event, now
        try:
            self.callback(*event)
        except Exception:
            pass  # Reporting is observational, never part of the model operation.

    def items(self, stage, values):
        """Count completed work after each item is consumed, including skips."""
        if self.callback is None:
            yield from values
            return
        total = len(values)
        self(stage, 0, total)
        for completed, value in enumerate(values, 1):
            yield value
            self(stage, completed, total)


def progress_reporter(callback=None):
    """Share throttling across layers of one operation, never globally."""
    return callback if isinstance(callback, ProgressReporter) else ProgressReporter(callback)
