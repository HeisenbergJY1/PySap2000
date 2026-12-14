"""Design record statistics; counts are rows, not distinct or verified members."""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Generic, Optional, TypeVar

from ..com_helper import valid_numbers
from ..design.data_classes import (
    ConcreteBeamResult,
    ConcreteColumnResult,
    ConcreteJointResult,
)

Row = TypeVar("Row")
_BINS = ("[0,0.5)", "[0.5,0.8)", "[0.8,0.9)", "[0.9,1]", ">1")
_CONCRETE = {ConcreteBeamResult: "beam", ConcreteColumnResult: "column", ConcreteJointResult: "joint"}


@dataclass(frozen=True)
class SteelRatioStatistics(Generic[Row]):
    histogram: dict[str, int]
    valid_count: int
    invalid_count: int
    control: Optional[Row]


def _usable(row):
    if getattr(row, "design_type", "steel") != "steel":
        raise ValueError("Steel ratios require steel summary rows")
    return valid_numbers(row.ratio) and row.ratio >= 0


def summarize_steel_ratios(rows: Iterable[Row]) -> SteelRatioStatistics[Row]:
    """Return the original controlling row (first tie), including its native station and combo."""
    histogram = dict.fromkeys(_BINS, 0)
    control = None
    invalid = 0
    for row in rows:
        if not _usable(row):
            invalid += 1
            continue
        index = 4 if row.ratio > 1 else bisect_right((0.5, 0.8, 0.9), row.ratio)
        histogram[_BINS[index]] += 1
        if control is None or row.ratio > control.ratio:
            control = row
    return SteelRatioStatistics(histogram, sum(histogram.values()), invalid, control)


def filter_steel_ratios(
    rows: Iterable[Row], *, minimum: Optional[float] = None, maximum: Optional[float] = None
) -> list[Row]:
    """Keep usable ratios within inclusive optional bounds in input order."""
    for bound in (minimum, maximum):
        if bound is not None and (not valid_numbers(bound) or bound < 0):
            raise ValueError("Expected finite nonnegative ratio bounds")
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ValueError("Minimum ratio exceeds maximum")
    return [
        r
        for r in rows
        if _usable(r) and (minimum is None or r.ratio >= minimum) and (maximum is None or r.ratio <= maximum)
    ]


def count_concrete_results(rows: Iterable) -> dict[str, int]:
    """Keep beam, column and joint record counts separate from steel utilization."""
    counts = Counter()
    for row in rows:
        kind = _CONCRETE.get(type(row), getattr(row, "result_kind", None))
        if kind not in _CONCRETE.values():
            raise ValueError("Unknown concrete design record")
        counts[kind] += 1
    return dict(counts)
