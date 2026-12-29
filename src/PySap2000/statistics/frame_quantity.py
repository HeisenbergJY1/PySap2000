"""Frame quantities from native, unrounded geometry. No COM access in the integration kernel."""

from __future__ import annotations

from dataclasses import dataclass
from math import fsum

from PySap2000._quantities import fail, number
from PySap2000.com_helper import required_fields, valid_numbers
from PySap2000.contracts import model_operation
from PySap2000.frame.property import get_frame_section_nonprismatic

from .material_usage import MaterialQuantity


def material_overwrite(value):
    """Normalize SAP's default assignment markers, preserving real material names."""
    if value is None or (
        isinstance(value, str) and value.strip() in ("", "Default", "None")
    ):
        return None
    if not isinstance(value, str):
        raise TypeError("Invalid material overwrite")
    return value


def effective_frame_material(override, materials):
    """A member overwrite applies to the entire member, including all taper segments."""
    explicit = material_overwrite(override)
    if explicit:
        return explicit
    choices = set(materials)
    if len(choices) != 1:
        return None
    return choices.pop() or None


@dataclass(frozen=True)
class FrameSegment:
    """Endpoint areas and length in one consistent unit system. Relative lengths are ratios."""

    start_area: float
    end_area: float
    length: float
    relative: bool


@dataclass(frozen=True)
class FrameSpan:
    """Reference length zero means the member's own clear span."""

    total_length: float = 0.0
    relative_start: float = 0.0
    offset_i: float = 0.0
    offset_j: float = 0.0
    auto_offset: bool = False
    rigid_factor: float = 0.0


@model_operation(read_only=True)
def read_frame_span(model, name, section):
    """Read assignment range and end offsets in native display units."""
    assignment = get_frame_section_nonprismatic(model, name)
    if assignment.prop_name != section:
        raise fail(
            name,
            "FrameObj.GetSectionNonPrismatic",
            "Frame section mismatch",
            section=section,
        )
    auto, i, j, rigid = required_fields(
        "FrameObj.GetEndLengthOffset",
        name,
        lambda: model.FrameObj.GetEndLengthOffset(name, False, 0.0, 0.0, 0.0),
        4,
        validate=lambda flag, a, b, r: type(flag) is bool and valid_numbers(a, b, r),
    )
    return FrameSpan(
        assignment.total_length, assignment.rel_start_loc, i, j, auto, rigid
    )


def _integrate(length, segments, span, scale, name):
    """Integrate linear area over the occupied interval. EI exponents affect stiffness only."""
    i = scale.length_to_m(number(span.offset_i, name, "I offset"))
    j = scale.length_to_m(number(span.offset_j, name, "J offset"))
    clear = length - i - j
    total = (
        scale.length_to_m(number(span.total_length, name, "reference length")) or clear
    )
    start = number(span.relative_start, name, "relative start") * total
    end = start + clear
    tol = max(1.0, total) * 1e-9
    if clear <= 0 or start >= total or end > total + tol:
        raise fail(
            name, "nonprismatic span", "Invalid clear length or partial assignment"
        )
    fixed, ratios = [], []
    for seg in segments:
        value = number(seg.length, name, "segment length or ratio")
        if not value or type(seg.relative) is not bool:
            raise fail(name, "nonprismatic segment", "Invalid segment length or type")
        fixed.append(0.0 if seg.relative else scale.length_to_m(value))
        ratios.append(value if seg.relative else 0.0)
    absolute, weights = fsum(fixed), fsum(ratios)
    if not weights and absolute < total - tol:
        raise fail(
            name,
            "nonprismatic span",
            "Fixed segments do not cover the reference length",
        )
    factor = total / absolute if absolute > total else 1.0
    share = max(total - absolute, 0.0) / weights if weights else 0.0
    position, parts = 0.0, []
    for seg, base, ratio in zip(segments, fixed, ratios):
        width = base * factor + ratio * share
        left, position = position, position + width
        lo, hi = max(left, start), min(position, end)
        if hi <= lo:
            continue
        a = scale.area_to_m2(number(seg.start_area, name, "start area"))
        b = scale.area_to_m2(number(seg.end_area, name, "end area"))
        a0 = a + (b - a) * ((lo - left) / width)
        a1 = a + (b - a) * ((hi - left) / width)
        if not parts:
            parts.append(i * a0)
        parts.append((hi - lo) * (a0 + a1) * 0.5)
    if not parts:
        raise fail(name, "nonprismatic span", "No segment covers this member")
    return fsum(parts) + j * a1


def frame_quantity(
    name,
    scale,
    length,
    density,
    *,
    area=None,
    segments=(),
    span: FrameSpan | None = None,
):
    """Compute volume (m³) and mass (kg) using native lengths, areas and effective mass density.

    For a taper provide FrameSegment records and its FrameSpan instead of a uniform area.
    Use the same UnitConversion for all numeric inputs. Does not change model units.
    """
    length_m = scale.length_to_m(number(length, name, "length"))
    rho = scale.mass_density_to_kg_m3(number(density, name, "mass density"))
    if span is not None and area is None and segments:
        volume = _integrate(length_m, tuple(segments), span, scale, name)
    elif span is None and not segments and area is not None:
        volume = scale.area_to_m2(number(area, name, "section area")) * length_m
    else:
        raise fail(
            name,
            "frame quantity",
            "Specify either one area or segments with an assignment",
        )
    return MaterialQuantity(
        number(volume, name, "volume in m³"), number(volume * rho, name, "mass in kg")
    )
