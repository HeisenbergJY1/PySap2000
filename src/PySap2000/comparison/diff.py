"""Conservative matching. Missing coverage and uncertain identities are not deletions."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

from ..com_helper import valid_numbers
from .capture import DOMAINS


@dataclass(frozen=True)
class SnapshotDiff:
    counts: dict[str, int]
    changes: list[dict]
    indicators: list[dict]
    warnings: list[str]


def _guid(row):
    value = (row.get("guid") or "").strip().strip("{}").lower()
    return value if value.replace("-", "").strip("0") else None


def _position(point):
    if not point or point.get("coordinate_system", "").lower() != "global":
        return None
    return tuple(round(point[k], 6) for k in "xyz")


def _geometry(kind, row, points):
    if kind == "point":
        return _position(row)
    if kind not in ("frame", "area"):
        return None
    names = (row.get("start_point"), row.get("end_point")) if kind == "frame" else row["points"]
    positions = [_position(points.get(n)) for n in names]
    if not positions or None in positions or len(set(positions)) != len(positions):
        return None
    # Undirected edge sets allow reversal and cyclic shifts for identity only.
    # The comparison still reports changes to ordered connectivity.
    return tuple(sorted(tuple(sorted((p, positions[i - 1]))) for i, p in enumerate(positions)))


def _match(kind, left, right, same_lineage):
    sides = left.get(kind, {}), right.get(kind, {})
    available = [set(side) for side in sides]
    pairs, ambiguous = {}, []
    for method in ("guid", "name", "geometry"):
        if method == "name" and not same_lineage:
            continue
        index = defaultdict(lambda: [[], []])
        for i, source in enumerate((left, right)):
            for name in sorted(available[i]):
                row = sides[i][name]
                if method == "guid":
                    key = _guid(row)
                elif method == "name":
                    key = name
                else:
                    key = _geometry(kind, row, source.get("point", {}))
                if key is not None:
                    index[key][i].append(name)
        for old, new in index.values():
            if (not old or not new) and (method != "guid" or max(len(old), len(new)) < 2):
                continue
            if len(old) == len(new) == 1:
                a, b = old[0], new[0]
                ga, gb = _guid(sides[0][a]), _guid(sides[1][b])
                if ga and gb and ga != gb:
                    continue
                pairs[a] = (b, method)
            else:
                ambiguous.append((old, new))
            available[0].difference_update(old)
            available[1].difference_update(new)
    return pairs, ambiguous, sorted(available[0]), sorted(available[1])


def _equal(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b))
    if type(a) in (float, int) and type(b) in (float, int):
        return math.isclose(a, b, rel_tol=1e-10, abs_tol=0.0)
    return type(a) is type(b) and a == b


def _changed(a, b, point_pairs):
    for key in sorted(a.keys() | b.keys()):
        if key == "loads" and (key not in a or key not in b):
            continue
        old, new = a.get(key), b.get(key)
        if key in ("start_point", "end_point") and old:
            old = point_pairs.get(old, (None,))[0]
        elif key == "points":
            old = [point_pairs.get(n, (None,))[0] for n in old]
        elif key == "guid":
            old, new = _guid(a), _guid(b)
        if (key in a) != (key in b) or not _equal(old, new):
            yield key


def _changes(left, right, same_lineage):
    point_pairs = {}
    for kind in sorted(left.keys() & right.keys(), key=lambda k: (k != "point", k)):
        pairs, ambiguous, removed, added = _match(kind, left, right, same_lineage)
        if kind == "point":
            point_pairs = pairs
        for old, new in ambiguous:
            yield {
                "object_type": kind,
                "kind": "ambiguous",
                "before_name": old[0] if len(old) == 1 else None,
                "after_name": new[0] if len(new) == 1 else None,
                "before": {"names": old},
                "after": {"names": new},
            }
        for name in removed:
            yield {
                "object_type": kind,
                "kind": "removed",
                "before_name": name,
                "before": left[kind][name],
            }
        for name in added:
            yield {"object_type": kind, "kind": "added", "after_name": name, "after": right[kind][name]}
        for old, (new, method) in sorted(pairs.items()):
            a, b = dict(left[kind][old], name=old), dict(right[kind][new], name=new)
            fields = list(_changed(a, b, point_pairs))
            if fields:
                yield {
                    "object_type": kind,
                    "kind": "modified",
                    "matched_by": method,
                    "before_name": old,
                    "after_name": new,
                    "fields": fields,
                    "before": {k: a.get(k) for k in fields},
                    "after": {k: b.get(k) for k in fields},
                }


def _indicator(name, unit, x, y):
    if not valid_numbers(x, y, y - x):
        raise ValueError(f"Invalid values for {name}")
    return {
        "name": name,
        "unit": unit,
        "before": x,
        "after": y,
        "delta": y - x,
        "percent_change": None if x == 0 else (y - x) / abs(x) * 100.0,
    }


def _indicators(a, b, warnings, complete):
    left, right = a["results"], b["results"]
    mass = "steel_mass_kg"
    if {"point", "frame", "material"} <= complete and all(
        d["coverage"].get("steel_mass") == "complete" and mass in d["results"] for d in (a, b)
    ):
        yield _indicator(mass, "kg", left[mass], right[mass])
    old = left.get("reactions", {})
    new = right.get("reactions", {})
    if old.keys() != new.keys():
        warnings.append("Only common, fully captured reaction cases can be compared.")
    for name in sorted(old.keys() & new.keys()):
        case = a["records"].get("load_case", {}).get(name, {})

        def scope(rows):
            # An absent coordinate must not compare equal to a measured zero.
            return sorted(
                tuple((k in r, r.get(k)) for k in ("step_type", "step_num", "gx", "gy", "gz")) for r in rows
            )

        if (
            "load_case" not in complete
            or not old[name]
            or not new[name]
            or not case.get("definition_complete")
            or not _equal(case, b["records"].get("load_case", {}).get(name))
            or not _equal(scope(old[name]), scope(new[name]))
        ):
            warnings.append(f"Incompatible case definition or result scope: {name}.")
            continue
        for component in ("fx", "fy", "fz", "mx", "my", "mz"):
            if not all(component in row for row in old[name] + new[name]):
                continue
            unit = a["units"]["force" if component.startswith("f") else "moment"]
            yield _indicator(
                f"base_reaction_max_abs.{name}.{component}",
                unit,
                max(abs(r[component]) for r in old[name]),
                max(abs(r[component]) for r in new[name]),
            )
    for kind in ("steel", "concrete"):
        key = kind + "_design"
        if not all(d["coverage"].get(key) == "complete" for d in (a, b)):
            continue
        x, y = left[key], right[key]
        same = a is b or (bool(a["lineage"]) and a["lineage"] == b["lineage"])
        frames, _, _, _ = _match("frame", a["records"], b["records"], same)

        def members(result):
            return sorted((r["frame_name"], r["result_kind"]) for r in result["items"])

        if (
            not {"frame", "load_combination", "load_case"} <= complete
            or not x["items"]
            or not y["items"]
            or not x["settings_complete"]
            or not y["settings_complete"]
            or not x["settings"].get(kind + "_code")
            or x["settings"] != y["settings"]
            or members(x) != members(y)
            or any(frames.get(n, (None,))[0] != n for n, _ in members(x))
            or not _equal(a["records"]["load_combination"], b["records"]["load_combination"])
            or not _equal(a["records"]["load_case"], b["records"]["load_case"])
            or not all(
                valid_numbers(r.get("ratio")) and r["ratio"] >= 0 and not r.get("error_summary")
                for r in x["items"] + y["items"]
            )
        ):
            warnings.append(f"{kind} design ratios lack comparable scope, code or result evidence.")
            continue
        yield _indicator(
            key + "_max_ratio",
            "1",
            max(r["ratio"] for r in x["items"]),
            max(r["ratio"] for r in y["items"]),
        )


def compare_snapshots(a: dict, b: dict) -> SnapshotDiff:
    """Compare normalized evidence by GUID, same-source name, then unique geometry.

    Missing domains are never interpreted as empty. Explicit partial coverage
    suppresses changes for that domain. Results are never used to infer freshness.
    """
    if not a["units"] or a["units"] != b["units"]:
        raise ValueError("Incompatible snapshot units.")
    same = a is b or (bool(a["lineage"]) and a["lineage"] == b["lineage"])
    warnings = list(dict.fromkeys(a["warnings"] + b["warnings"]))
    if not same:
        warnings.append("No common saved-model lineage; name-only matching is disabled.")
    if a["records"].keys() != b["records"].keys():
        warnings.append("Only domains present on both sides are compared.")
    common = set(a["records"]) & set(b["records"])
    skipped = {
        kind
        for kind in common
        if any(
            d["coverage"].get(DOMAINS[kind], "complete") != "complete"
            or d.get("counts", {}).get(kind, len(d["records"][kind])) != len(d["records"][kind])
            for d in (a, b)
        )
    }
    if "point" not in common - skipped:
        skipped.update(common & {"frame", "area"})
    if skipped:
        warnings.append("Incomplete domains not compared: " + ", ".join(sorted(skipped)))
    include_loads = all(d["coverage"].get("assignments", "complete") == "complete" for d in (a, b))

    def comparable(d):
        records = {kind: d["records"][kind] for kind in common - skipped}
        if not include_loads:
            for kind in ("point", "frame", "area"):
                if kind in records:
                    records[kind] = {
                        name: {k: v for k, v in row.items() if k != "loads"}
                        for name, row in records[kind].items()
                    }
        return records

    counts = {"added": 0, "removed": 0, "modified": 0, "ambiguous": 0}
    changes = [] if a is b else list(_changes(comparable(a), comparable(b), same))
    for row in changes:
        counts[row["kind"]] += 1
    if counts["ambiguous"]:
        warnings.append("Ambiguous identity groups are not auto-matched or counted as additions/removals.")
    indicators = list(_indicators(a, b, warnings, common - skipped))
    return SnapshotDiff(counts, changes, indicators, warnings)
