from copy import deepcopy
from types import SimpleNamespace as NS

import pytest

from PySap2000.comparison import build_snapshot, capture_snapshot, compare_snapshots
from PySap2000.exceptions import COMError


def objects(names, **calls):
    return NS(GetNameList=lambda *_: (len(names), list(names), 0), GetGUID=lambda n, *_: (n, 0), **calls)


def model(unit=6, length=1.0):
    return NS(
        GetPresentUnits=lambda: unit,
        PointObj=objects(
            ["B", "A"],
            GetCoordCartesian=lambda n, *_: (length if n == "B" else 0.0, 0.0, 0.0, 0),
            GetRestraint=lambda *_: ([False] * 6, 0),
        ),
        FrameObj=objects(
            ["F"],
            GetPoints=lambda *_: ("A", "B", 0),
            GetSection=lambda *_: ("S", "", 0),
            GetReleases=lambda *_: ([False] * 6, [False] * 6, [0.0] * 6, [0.0] * 6, 0),
        ),
        AreaObj=objects([]),
    )


def test_captured_coordinates_normalize_and_guid_survives_rename():
    before = capture_snapshot(model())
    after = capture_snapshot(model(9, 1000.0))
    assert not compare_snapshots(before, after).changes
    assert before["records"]["point"]["B"]["x"] == 1000
    after["records"]["point"]["C"] = after["records"]["point"].pop("B")
    after["records"]["frame"]["F"]["end_point"] = "C"
    diff = compare_snapshots(before, after)
    assert diff.counts["modified"] == 1 and diff.changes[0]["matched_by"] == "guid"
    assert diff.changes[0]["fields"] == ["name"]
    assert "C" not in before["records"]["point"]


def test_capture_rejects_missing_endpoints_and_failed_reads():
    m = model()
    m.FrameObj.GetPoints = lambda *_: ("A", "missing", 0)
    with pytest.raises(ValueError, match="connectivity"):
        capture_snapshot(m)
    m.PointObj.GetGUID = lambda *_: ("", 9)
    with pytest.raises(COMError, match="GetGUID"):
        capture_snapshot(m)
    with pytest.raises(ValueError, match="inventory"):
        build_snapshot({"point": ["A", "A"]}, lambda *_: None, units={"length": "mm"})


def test_incomplete_domains_never_imply_removals_or_zero_deltas():
    a = capture_snapshot(model(), lineage="X")
    b = deepcopy(a)
    b["coverage"]["geometry"] = "partial"
    b["records"]["frame"].clear()
    diff = compare_snapshots(a, b)
    assert not diff.changes and diff.warnings
    b["units"]["length"] = "m"
    with pytest.raises(ValueError, match="unit"):
        compare_snapshots(a, b)


def test_cross_source_geometry_conflicting_ids_and_nonunique_guids():
    a = capture_snapshot(model(), lineage="left")
    b = capture_snapshot(model(), lineage="right")
    b["records"]["point"]["B"]["guid"] = "A"
    diff = compare_snapshots(a, b)
    assert diff.counts["ambiguous"] == 1
    assert not any(c["kind"] == "modified" and c["object_type"] == "point" for c in diff.changes)
