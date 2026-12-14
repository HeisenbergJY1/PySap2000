"""Connectivity of named objects; not a solver or a stability assessment."""

from collections import defaultdict

from .types import Check


def components(edges):
    neighbors = defaultdict(set)
    for pts in edges.values():
        for p in pts[1:]:
            neighbors[pts[0]].add(p)
            neighbors[p].add(pts[0])
    seen = set()
    for seed in sorted(neighbors):
        if seed in seen:
            continue
        stack, component = [seed], set()
        while stack:
            p = stack.pop()
            if p not in seen:
                seen.add(p)
                component.add(p)
                stack.extend(neighbors[p] - seen)
        yield component


GRAPH = (Check.ISOLATED_POINTS, Check.DETACHED_RESTRAINTS, Check.DISCONNECTED_COMPONENTS)
SUPPORTS = (Check.NO_POINT_RESTRAINTS, Check.DETACHED_RESTRAINTS)


def check_topology(run, supports):
    points = run.targets["point"]
    if (
        run.wants(Check.NO_POINT_RESTRAINTS)
        and points
        and len(supports) == len(points)
        and not run.checks[Check.NO_POINT_RESTRAINTS].gaps
    ):
        run.assessed(Check.NO_POINT_RESTRAINTS, len(points))
        if not any(any(flags) for flags in supports.values()):
            run.found(
                Check.NO_POINT_RESTRAINTS,
                "point",
                sorted(points),
                scoped_point_count=len(points),
                restrained_points=0,
            )
    if not run.graph_complete or not run.wants(*GRAPH):
        return
    if run.wants(Check.DISCONNECTED_COMPONENTS):
        parts = [part & points for part in components(run.edges) if not part.isdisjoint(points)]
        run.assessed(Check.DISCONNECTED_COMPONENTS, len(parts))
        if len(parts) > 1:
            for part in parts:
                run.found(
                    Check.DISCONNECTED_COMPONENTS,
                    "point",
                    sorted(part),
                    component_count=len(parts),
                    scoped_point_count=len(part),
                )
    attached = {p for pts in run.edges.values() for p in pts}
    if run.wants(Check.ISOLATED_POINTS):
        run.assessed(Check.ISOLATED_POINTS, len(points))
        for name in sorted(points - attached):
            run.found(Check.ISOLATED_POINTS, "point", [name], connected_objects=0)
    if run.wants(Check.DETACHED_RESTRAINTS):
        run.assessed(Check.DETACHED_RESTRAINTS, len(supports))
        for name, flags in supports.items():
            if any(flags) and name not in attached:
                run.found(
                    Check.DETACHED_RESTRAINTS, "point", [name], restraints=list(flags), connected_objects=0
                )
