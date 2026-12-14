"""Detached snapshots, scoped reads and explicit analysis with evidence."""

from .capture import build_snapshot, capture_snapshot
from .fingerprint import capture_fingerprint, check_result_evidence, run_analysis_with_evidence
from .diff import SnapshotDiff, compare_snapshots

__all__ = ["capture_fingerprint", "check_result_evidence", "run_analysis_with_evidence",
           "SnapshotDiff", "build_snapshot", "capture_snapshot", "compare_snapshots"]
