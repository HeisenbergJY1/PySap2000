"""3D spatial screening in millimetres. Never enumerate the Cartesian product of objects."""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import product
from math import ceil, dist, floor, fsum, hypot
from statistics import median

from .types import Check


# Bound dense pathological buckets too. Exhaustion is reported, never a pass.
class BudgetExhausted(Exception):
    """No inference can be made for unvisited pairs."""


NEIGHBORS = tuple(product((-1, 0, 1), repeat=3))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    x, y, z = a
    i, j, k = b
    return y * k - z * j, z * i - x * k, x * j - y * i


def along(a, v, t):
    return tuple(x + t * y for x, y in zip(a, v))


def cell(p, width):
    return tuple(floor(x / width) for x in p)


def pairs(items, budget):
    buckets = defaultdict(list)
    remaining = budget
    for name, cells in items:
        seen = set()
        for x, y, z in sorted(cells):
            for i, j, k in NEIGHBORS:
                for other in buckets.get((x + i, y + j, z + k), ()):
                    if other in seen:
                        continue
                    if not remaining:
                        raise BudgetExhausted(
                            "Spatial candidate budget exhausted; remaining pairs not assessed."
                        )
                    remaining -= 1
                    seen.add(other)
                    yield other, name
        for key in cells:
            buckets[key].append(name)


def frame_cells(segments, tol):
    lengths = [dist(a, b) for a, b in segments.values()]
    # Sampling at <= half a cell guarantees that two locations within tol
    # have samples in the same or adjacent cells (two quarter cells + tol).
    width = max(2 * tol, median(lengths), max(lengths) / 256)
    for name, (a, b) in segments.items():
        u = sub(b, a)
        n = max(1, ceil(2 * dist(a, b) / width))
        yield name, {cell(along(a, u, i / n), width) for i in range(n + 1)}


def intersection(a, b, c, d, tol):
    """Classify collinear overlap or a closest approach interior to at least one segment."""
    u, v, w = sub(b, a), sub(d, c), sub(c, a)
    uu, vv = dot(u, u), dot(v, v)
    normal = cross(u, v)
    denom = dot(normal, normal)
    if denom <= 1e-20 * uu * vv:
        distance = hypot(*cross(u, w)) / hypot(*u)
        lo, hi = sorted((dot(w, u) / uu, dot(sub(d, a), u) / uu))
        overlap = (min(hi, 1.0) - max(lo, 0.0)) * hypot(*u)
        if distance <= tol and overlap > 0:
            return Check.OVERLAPPING_FRAMES, {"overlap_mm": overlap, "distance_mm": distance}
        return None
    t, s = dot(cross(w, v), normal) / denom, dot(cross(w, u), normal) / denom
    # Interior crossing or T-junction. Project endpoints too when the closest
    # points of the infinite lines lie beyond the finite spans.
    candidates = [
        (t, s),
        (0.0, -dot(w, v) / vv),
        (1.0, dot(sub(b, c), v) / vv),
        (dot(w, u) / uu, 0.0),
        (dot(sub(d, a), u) / uu, 1.0),
    ]
    distances = [
        dist(along(a, u, t), along(c, v, s))
        for t, s in candidates
        if 0 <= t <= 1 and 0 <= s <= 1 and (0 < t < 1 or 0 < s < 1)
    ]
    if distances and min(distances) <= tol:
        return Check.UNCONNECTED_INTERSECTIONS, {"distance_mm": min(distances)}
    return None


POINTS = (Check.COINCIDENT_POINTS,)
PAIR_CHECKS = (Check.OVERLAPPING_FRAMES, Check.UNCONNECTED_INTERSECTIONS)
FRAME_CHECKS = (Check.ZERO_LENGTH_FRAMES, Check.SHORT_FRAMES, *PAIR_CHECKS)
AREA_CHECKS = (Check.TOO_FEW_VERTICES, Check.DEGENERATE_AREAS, Check.REPEATED_VERTICES)


def check_geometry(run, xyz, tol, minimum, budget):
    """Consume one snapshot; no COM calls or policy/report identifiers."""
    if run.wants(*POINTS):
        run.assessed(Check.COINCIDENT_POINTS, len(xyz))
        items = ((name, {cell(p, tol)}) for name, p in xyz.items())
        try:
            for left, right in pairs(items, budget):
                distance = dist(xyz[left], xyz[right])
                if distance <= tol:
                    run.found(
                        Check.COINCIDENT_POINTS,
                        "point",
                        [left, right],
                        distance_mm=distance,
                        tolerance_mm=tol,
                    )
        except BudgetExhausted as exc:
            run.gap(POINTS, str(exc))
    segments = {}
    for (kind, name), pts in run.edges.items():
        if name not in run.targets[kind]:
            continue
        if kind == "area" and run.wants(*AREA_CHECKS):
            check_area(run, name, pts, xyz, tol)
        if kind != "frame" or not run.wants(*FRAME_CHECKS):
            continue
        if not all(p in xyz for p in pts):
            continue  # missing vertices and coordinate failures recorded at source
        a, b = (xyz[p] for p in pts)
        length = dist(a, b)
        run.assessed(Check.ZERO_LENGTH_FRAMES)
        run.assessed(Check.SHORT_FRAMES)
        if length == 0:
            run.found(Check.ZERO_LENGTH_FRAMES, kind, [name], length_mm=length, endpoints=list(pts))
            continue
        if length < minimum:
            run.found(Check.SHORT_FRAMES, kind, [name], length_mm=length, minimum_mm=minimum)
        if run.wants(*PAIR_CHECKS):
            segments[name] = (a, b)
    if segments:
        for check in PAIR_CHECKS:
            run.assessed(check, len(segments))
        try:
            for left, right in pairs(frame_cells(segments, tol), budget):
                hit = intersection(*segments[left], *segments[right], tol)
                if hit:
                    check, evidence = hit
                    if check == Check.UNCONNECTED_INTERSECTIONS and set(
                        run.edges["frame", left]
                    ).intersection(run.edges["frame", right]):
                        continue
                    run.found(check, "frame", [left, right], **evidence)
        except BudgetExhausted as exc:
            run.gap(PAIR_CHECKS, str(exc))


def check_area(run, name, pts, xyz, tol):
    run.assessed(Check.TOO_FEW_VERTICES)
    run.assessed(Check.REPEATED_VERTICES)
    if len(pts) < 3:
        run.found(Check.TOO_FEW_VERTICES, "area", [name], vertex_count=len(pts))
    repeated = sorted(p for p, n in Counter(pts).items() if n > 1)
    if repeated:
        run.found(Check.REPEATED_VERTICES, "area", [name], repeated_points=repeated)
    if not run.wants(Check.DEGENERATE_AREAS) or len(pts) < 3 or any(p not in xyz for p in pts):
        return
    # Shift the origin before summation to limit cancellation at remote origins.
    vs = [sub(xyz[p], xyz[pts[0]]) for p in pts]
    vector = zip(*(cross(a, b) for a, b in zip(vs, vs[1:])))
    area = 0.5 * hypot(*(fsum(component) for component in vector))
    run.assessed(Check.DEGENERATE_AREAS)
    if area <= tol * tol:
        run.found(Check.DEGENERATE_AREAS, "area", [name], area_mm2=area, threshold_mm2=tol * tol)
