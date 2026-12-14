"""Pure statistics for supplied result rows, never a solver run or a safety verdict.

All input lengths must use the same unit. Forces and moments must respectively
match their applied resultants; the moment unit need not use the coordinate unit.
The caller establishes analysis type, output selection and completeness.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import isclose
from operator import attrgetter
from typing import Generic, Optional, TypeVar

from ..com_helper import valid_name, valid_numbers

Row = TypeVar("Row")
_COMPONENTS = ("fx", "fy", "fz", "mx", "my", "mz")
_TRANSLATIONS = ("u1", "u2", "u3")


def _finite(*values):
    if not valid_numbers(*values):
        raise ValueError("Expected finite result values")


def is_static_row(row, case: str) -> bool:
    """True for one matching unstepped row; this alone cannot establish linearity."""
    return (
        valid_name(case)
        and row.load_case == case
        and row.step_type.strip().casefold() in ("", "static")
        and valid_numbers(row.step_num)
        and row.step_num == 0
    )


@dataclass(frozen=True)
class Residual:
    applied: float
    reaction: float
    signed: float
    absolute: float
    relative: Optional[float]


def equilibrium_residuals(
    reaction,
    applied: Sequence[float],
    *,
    case: str,
    origin: Sequence[float],
    origin_tolerance: float = 0.0,
    denominator_epsilon: float = 0.0,
) -> dict[str, Residual]:
    """Global load plus reaction, ordered Fx, Fy, Fz, Mx, My, Mz at a common origin."""
    if len(applied) != 6 or len(origin) != 3 or not is_static_row(reaction, case):
        raise ValueError("Require six components, a 3D origin and one matching static row")
    actual = (reaction.gx, reaction.gy, reaction.gz)
    _finite(*applied, *origin, *actual, origin_tolerance, denominator_epsilon)
    if min(origin_tolerance, denominator_epsilon) < 0:
        raise ValueError("Numerical tolerances must be nonnegative")
    if not all(isclose(a, b, abs_tol=origin_tolerance, rel_tol=0) for a, b in zip(origin, actual)):
        raise ValueError("Applied and reaction moments must use the same global origin.")
    result = {}
    for key, load in zip(_COMPONENTS, applied):
        value = getattr(reaction, key)
        _finite(value)
        signed = value + load
        _finite(signed)
        relative = abs(signed / load) if abs(load) > denominator_epsilon else None
        if relative is not None:
            _finite(relative)
        result[key] = Residual(load, value, signed, abs(signed), relative)
    return result


@dataclass(frozen=True)
class Extrema(Generic[Row]):
    minimum: Row
    maximum: Row
    abs_max: Row


def translation_extrema(rows: Iterable[Row]) -> dict[str, Extrema[Row]]:
    """Local signed controls, with provenance. First row wins exact ties."""
    rows = tuple(rows)
    if not rows:
        return {}
    for row in rows:
        _finite(row.u1, row.u2, row.u3)
    result = {}
    for key in _TRANSLATIONS:
        value = attrgetter(key)
        result[key] = Extrema(
            min(rows, key=value), max(rows, key=value), max(rows, key=lambda r: abs(value(r)))
        )
    return result


def relative_translation(
    rows: Iterable,
    point: str,
    reference: str,
    component: str,
    length: float,
    *,
    case: str,
    axes_aligned: bool,
) -> tuple[float, float]:
    """Signed point minus reference displacement and absolute ratio for a static pair."""
    _finite(length)
    if (
        axes_aligned is not True
        or component not in _TRANSLATIONS
        or length <= 0
        or point == reference
        or not all(map(valid_name, (point, reference)))
    ):
        raise ValueError("Require distinct points, aligned axes, local translation and positive length")
    pair = [r for r in rows if r.point in (point, reference)]
    by_point = {r.point: r for r in pair}
    if len(pair) != 2 or len(by_point) != 2 or not all(is_static_row(r, case) for r in pair):
        raise ValueError("Require exactly one matching static row per point")
    a, b = (getattr(by_point[p], component) for p in (point, reference))
    _finite(a, b)
    delta = a - b
    ratio = abs(delta) / length
    _finite(delta, ratio)
    return delta, ratio


@dataclass(frozen=True)
class ModalStatistics:
    last_mode: int
    first_period_s: float
    nonpositive_period_modes: tuple[int, ...]
    cumulative_mass: dict[str, Optional[float]]


def summarize_modes(rows: Iterable, *, case: str) -> Optional[ModalStatistics]:
    """Use only the final cumulative fractions of a consecutive prefix, never their sum."""
    rows = tuple(rows)
    if not rows:
        return None
    for i, row in enumerate(rows, 1):
        _finite(row.step_num, row.period)
        if (
            not valid_name(case)
            or row.load_case != case
            or row.step_type.casefold() != "mode"
            or row.step_num != i
            or getattr(row, "mode", i) != i
        ):
            raise ValueError("Expected unique consecutive modes starting at 1 for this case.")
    mass = {key: getattr(rows[-1], "sum_" + key, None) for key in ("ux", "uy", "uz")}
    _finite(*(v for v in mass.values() if v is not None))
    return ModalStatistics(
        len(rows), rows[0].period, tuple(i for i, r in enumerate(rows, 1) if r.period <= 0), mass
    )


@dataclass(frozen=True)
class BucklingStatistics(Generic[Row]):
    positive_count: int
    negative_count: int
    zero_count: int
    smallest_positive: Optional[Row]
    closest_negative: Optional[Row]


def summarize_buckling(rows: Iterable[Row], *, case: str) -> BucklingStatistics[Row]:
    """Separate reverse-direction and zero factors; return the original controlling rows."""
    positive = negative = zero = 0
    low = high = None
    for row in rows:
        if not valid_name(case) or row.load_case != case:
            raise ValueError("Buckling rows are not scoped to the requested case.")
        _finite(row.factor)
        if row.factor > 0:
            positive += 1
            if low is None or row.factor < low.factor:
                low = row
        elif row.factor < 0:
            negative += 1
            if high is None or row.factor > high.factor:
                high = row
        else:
            zero += 1
    return BucklingStatistics(positive, negative, zero, low, high)
