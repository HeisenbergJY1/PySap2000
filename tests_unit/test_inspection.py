"""Offline, exact COM fixtures for the independent inspection API."""

from types import SimpleNamespace as NS

import pytest

from PySap2000 import config, get_operation_contract
from PySap2000.exceptions import COMError
from PySap2000.inspection import Check, ModelInspector, reads


def catalog(names, **kw):
    return NS(GetNameList=lambda *_: (len(names), list(names), 0), **kw)


def model(points=None, frames=None, areas=None, units=6):
    points = {"A": (0, 0, 0), "B": (1, 0, 0)} if points is None else points
    frames = {"F": ("A", "B")} if frames is None else frames
    areas = areas or {}
    return NS(
        GetPresentUnits=lambda: units,
        PointObj=catalog(
            points, GetCoordCartesian=lambda p, *_: (*points[p], 0), GetRestraint=lambda p: ([False] * 6, 0)
        ),
        FrameObj=catalog(frames, GetPoints=lambda n: (*frames[n], 0)),
        AreaObj=catalog(areas, GetPoints=lambda n, *_: (len(areas[n]), areas[n], 0)),
        SelectObj=NS(GetSelected=lambda *_: (1, [1], ["A"], 0)),
        GroupDef=catalog(["G"], GetAssignments=lambda *_: (1, [2], ["F"], 0)),
        CableObj=catalog([]),
        LinkObj=catalog([]),
        SolidObj=catalog([]),
        TendonObj=catalog([]),
    )


def test_diagnostic_reads_preserve_defects_not_malformed_transport():
    m = model(areas={"a": ["A", "A"], "b": []})
    assert reads.read_connectivity(m, "area", "a") == ("A", "A")
    assert reads.read_connectivity(m, "area", "b") == ()
    m.FrameObj.GetSection = lambda n: ("", "auto", 0)
    assert reads.read_assignment(m, "frame", "F") == ("", "auto")
    m.AreaObj.GetPoints = lambda *_: (3, ["A"], 0)
    with pytest.raises(COMError) as exc:
        reads.read_connectivity(m, "area", "a")
    assert exc.value.details["operation"] == "AreaObj.GetPoints"
    assert exc.value.details["malformed"] and exc.value.details["native_return_code"] == 0


@pytest.mark.parametrize("strict", [False, True])
def test_nonzero_errors_are_not_empty_and_preserve_the_api(monkeypatch, strict):
    monkeypatch.setattr(config, "strict_mode", strict)
    m = model()
    m.FrameObj.GetPoints = lambda *_: ("A", "B", 7)
    result = ModelInspector(m).inspect([Check.SHORT_FRAMES, Check.ISOLATED_POINTS])
    assert result.partial
    for assessment in result.checks.values():
        assert not assessment.findings and not assessment.assessed_count
        error = assessment.gaps[0]
        assert (error.operation, error.object_name, error.native_return_code) == (
            "FrameObj.GetPoints",
            "F",
            7,
        )
    m.SelectObj.GetSelected = lambda *_: (0, [], [], 5)
    with pytest.raises(COMError, match="SelectObj.GetSelected"):
        ModelInspector(m, scope="selection").find_isolated_points()


def test_strict_flags_and_analysis_maps():
    m = model()
    m.Analyze = NS(
        GetCaseStatus=lambda *_: (2, ["D", "D"], [4, 1], 0), GetRunCaseFlag=lambda *_: (1, ["D"], [True], 0)
    )
    assert reads.read_run_flags(m, {"D"}) == {"D": True}
    with pytest.raises(COMError, match="Analyze.GetRunCaseFlag"):
        reads.read_run_flags(m, {"D", "L"})
    with pytest.raises(COMError, match="Analyze.GetCaseStatus"):
        reads.read_case_status(m, {"D"})
    m.FrameObj.GetReleases = lambda n: ([False] * 6, [0] * 6, [0.0] * 6, [0.0] * 6, 0)
    with pytest.raises(COMError, match="FrameObj.GetReleases"):
        reads.read_frame_releases(m, "F")
    m.PointObj.GetRestraint = lambda *_: ([False], 0)
    with pytest.raises(COMError, match="PointObj.GetRestraint"):
        reads.read_point_restraints(m, "A")


@pytest.mark.parametrize("units,mm", [(1, 25.4), (4, 304.8), (6, 1000.0), (9, 1.0), (16, 10.0)])
def test_units_without_mutation_and_fresh_reads(units, mm):
    m = model(units=units)
    inspector = ModelInspector(m)
    assert get_operation_contract(inspector.inspect).read_only
    a = inspector.find_short_frames(min_length_mm=mm + 1)
    assert a.complete and a.findings[0].evidence["length_mm"] == pytest.approx(mm)
    m.PointObj.GetCoordCartesian = lambda *_: (1.0, 0.0, 0.0, 0)
    b = inspector.inspect([Check.ZERO_LENGTH_FRAMES, Check.SHORT_FRAMES])
    assert not b.partial and not b.checks[Check.SHORT_FRAMES].findings
    assert b.checks[Check.ZERO_LENGTH_FRAMES].findings[0].object_names == ("F",)


def test_all_spatial_checks_one_read_per_point_and_no_solver():
    points = {"A": (0, 0, 0), "B": (2, 0, 0), "C": (1, 0, 0), "D": (1, 1, 0), "E": (0, 0, 0), "I": (0, 0, 5)}
    m = model(points, {"F": ("A", "B"), "R": ("B", "A"), "T": ("D", "C")}, {"line": ["A", "C", "B"]})
    calls = []

    def coords(n, *_):
        calls.append(n)
        return (*points[n], 0)

    m.PointObj.GetCoordCartesian = coords
    result = ModelInspector(m).inspect()
    assert calls == sorted(points)
    assert not result.partial
    assert result.checks[Check.COINCIDENT_POINTS].findings[0].object_names == ("A", "E")
    assert result.checks[Check.OVERLAPPING_FRAMES].findings[0].evidence["overlap_mm"] == 2000
    assert len(result.checks[Check.UNCONNECTED_INTERSECTIONS].findings) == 2
    assert [f.object_names for f in result.checks[Check.ISOLATED_POINTS].findings] == [("E",), ("I",)]
    assert result.checks[Check.DEGENERATE_AREAS].findings[0].evidence["area_mm2"] == 0


def test_topology_full_graph_local_targets_and_missing_data():
    m = model()
    m.GetPresentUnits = lambda: pytest.fail("topology needs no units")
    assert ModelInspector(m, scope="selection").find_isolated_points().complete
    m.SolidObj = catalog(["S"])
    a = ModelInspector(m, scope="group", group="G").find_isolated_points()
    assert not a.complete and a.gaps and not a.findings
    m.GroupDef.GetAssignments = lambda *_: (0, [], [], 0)
    with pytest.raises(ValueError, match="Empty"):
        ModelInspector(m, scope="group", group="G").find_isolated_points()


def test_budget_never_counts_as_success():
    m = model(dict.fromkeys(("a", "b", "c", "d"), (0, 0, 0)), {})
    a = ModelInspector(m).find_coincident_points(tolerance_mm=1, pair_budget=2)
    assert len(a.findings) == 2 and not a.complete and "budget" in a.gaps[0].reason


@pytest.mark.parametrize(
    "kw",
    [
        {"tolerance_mm": 0},
        {"tolerance_mm": float("nan")},
        {"pair_budget": True},
        {"min_frame_length_mm": -1},
        {"checks": ["unknown"]},
        {"checks": ""},
        {"scope": "group"},
    ],
)
def test_invalid_options_before_any_reads(kw):
    with pytest.raises(ValueError):
        ModelInspector(None, scope=kw.pop("scope", "all")).inspect(**kw)


def test_public_readers_and_diagnostics_share_strict_contracts(monkeypatch):
    from PySap2000.analyze import get_case_status, get_run_case_flag
    from PySap2000.frame import get_frame_release, get_frame_section
    from PySap2000.group import Group
    from PySap2000.point import get_point_restraint
    from PySap2000.selection import (
        get_selected,
        get_selected_count,
        get_selected_objects,
        get_selected_raw,
    )

    monkeypatch.setattr(config, "strict_mode", False)
    m = model()
    m.Analyze = NS(GetRunCaseFlag=lambda *_: (0, [], [], 7), GetCaseStatus=lambda *_: (1, ["D"], [True], 0))
    m.SelectObj.GetSelected = lambda *_: (1, [1], ["A"], 7)
    m.GroupDef.GetAssignments = lambda *_: (2, [1], ["A"], 0)
    m.FrameObj.GetSection = lambda *_: ("", "", 7)
    m.FrameObj.GetReleases = lambda *_: ([False] * 6, [False] * 6, [0.0] * 5, [0.0] * 6, 0)
    m.PointObj.GetRestraint = lambda *_: ([0] * 6, 0)
    g = Group(name="G")
    readers = [
        get_selected,
        get_selected_count,
        get_selected_objects,
        get_selected_raw,
        g.get_assignments,
        g.get_member_count,
        g.get_assignments_raw,
        get_run_case_flag,
        get_case_status,
        lambda m: get_frame_section(m, "F"),
        lambda m: get_frame_release(m, "F"),
        lambda m: get_point_restraint(m, "A"),
    ]
    for read in readers:
        with pytest.raises(COMError):
            read(m)
    m.SelectObj.GetSelected = lambda *_: (0, [], [], 0)
    assert get_selected(m) == [] and get_selected_count(m) == 0
    m.GroupDef.GetAssignments = lambda *_: (2, [1, 2], ["1", "1"], 0)
    assert g.get_member_count(m) == 2 and g.get_assignments_raw(m) == [(1, "1"), (2, "1")]


def test_assignment_damage_and_missing_material_are_observable():
    from PySap2000.section.frame_section import read_shape

    m = model()
    m.PropFrame = catalog(
        ["R"], GetTypeOAPI=lambda n: (8, 0), GetRectangle=lambda n: ("", "", 100.0, 200.0, 0, "", "", 0)
    )
    material, dims = reads.read_section(m, "frame", "R")
    assert material == "" and dims["width"] == 200
    with pytest.raises(COMError):
        read_shape(m, "R", 8)


def test_typed_load_evidence_keeps_zero_scale_and_requires_mode_array():
    from PySap2000.loading import ComboCaseType

    m = model()
    m.LoadCases = NS(
        GetTypeOAPI_2=lambda *_: (1, 0, 0, 0, False, 0),
        StaticLinear=NS(GetLoads=lambda *_: (1, ["Accel"], ["UX"], [0.0], 0)),
    )
    (entry,) = reads.read_case_loads(m, "S")
    assert (entry.load_type, entry.load_name, entry.scale_factor) == ("Accel", "UX", 0.0)
    m.RespCombo = NS(GetCaseList_1=lambda *_: (1, [1], ["C"], [4], [0.25], 0))
    (member,) = reads.read_combo_members(m, "E")
    assert member.case_type == ComboCaseType.LOAD_COMBO
    assert (member.case_name, member.mode_number, member.scale_factor) == ("C", 4, 0.25)
    m.RespCombo.GetCaseList_1 = lambda *_: (1, [0], ["C"], [1.0], 0)
    with pytest.raises(COMError, match="RespCombo.GetCaseList_1"):
        reads.read_combo_members(m, "E")


def test_partial_geometry_only_affects_dependent_checks():
    m = model(areas={"short": ["A", "B"], "repeat": ["A", "B", "A"]})
    m.FrameObj.GetPoints = lambda *_: ("A", "MISSING", 0)
    result = ModelInspector(m).inspect(
        [
            Check.TOO_FEW_VERTICES,
            Check.REPEATED_VERTICES,
            Check.MISSING_ENDPOINTS,
            Check.SHORT_FRAMES,
            Check.ISOLATED_POINTS,
        ]
    )
    assert result.checks[Check.MISSING_ENDPOINTS].findings[0].evidence["missing_points"] == ["MISSING"]
    assert result.checks[Check.TOO_FEW_VERTICES].findings[0].object_names == ("short",)
    assert result.checks[Check.REPEATED_VERTICES].findings[0].evidence["repeated_points"] == ["A"]
    for key in (Check.SHORT_FRAMES, Check.ISOLATED_POINTS):
        assert result.checks[key].gaps and not result.checks[key].findings


def test_overlaps_do_not_confuse_grade_separation_and_common_endpoints():
    m = model(
        {"A": (0, 0, 0), "B": (2, 0, 0), "C": (1, -1, 0.2), "D": (1, 1, 0.2), "E": (0, 1, 0)},
        {"F": ("A", "B"), "other": ("C", "D"), "end": ("A", "E")},
    )
    a = ModelInspector(m).inspect(Check.UNCONNECTED_INTERSECTIONS).checks[Check.UNCONNECTED_INTERSECTIONS]
    assert a.complete and not a.findings


def test_axisymmetric_section_uses_native_eight_output_layout():
    m = model()
    m.PropArea = NS(
        GetTypeOAPI=lambda name: (3, 0),
        GetAsolid=lambda name: ("M", 0.0, 10.0, False, "Global", 0, "", "guid", 0),
    )
    assert reads.read_section(m, "area", "axisymmetric") == ("M", {})


def test_host_cannot_treat_invalid_unit_enum_as_inch():
    from PySap2000 import Application

    app = object.__new__(Application)
    app._model = model(units=True)
    with pytest.raises(COMError, match="GetPresentUnits"):
        app.get_units()


def test_property_checks_share_units_follow_only_local_references_and_keep_read_failures():
    m = model()
    calls = []
    m.GetPresentUnits = lambda: calls.append("units") or 6
    m.FrameObj.GetSection = lambda n: ("R", "", 0)
    m.PropFrame = catalog(
        ["R", "unrelated"],
        GetTypeOAPI=lambda n: (8, 0),
        GetRectangle=lambda n: (calls.append(n) or "", "Steel", -0.5, 0.25, 0, "", "", 0),
    )
    m.PropArea = catalog([])
    m.PropMaterial = catalog(
        ["Steel", "other"],
        GetTypeOAPI=lambda n: (1, 0, 0),
        GetMPIsotropic=lambda n: (-2e8, 0.3, 0.0, 8e7, 0),
        GetWeightAndMass=lambda n: (78.0, 7.8, 0),
    )
    checks = [Check.SECTION_DIMENSIONS, Check.MATERIAL_PROPERTIES, Check.SHORT_FRAMES]
    result = ModelInspector(m, scope="group", group="G").inspect(checks)
    assert not result.partial and calls == ["units", "R"]
    assert result.checks[checks[0]].findings[0].evidence["dimensions_mm"]["height"] == -500
    (item,) = result.checks[checks[1]].findings
    assert item.object_names == ("Steel",)
    assert item.evidence["values"]["elastic_modulus"] == -200000
    assert item.evidence["values"]["mass_density"] == 7800
    m.FrameObj.GetSection = lambda n: ("", "", 8)
    a = ModelInspector(m).inspect(Check.UNASSIGNED_SECTIONS).checks[Check.UNASSIGNED_SECTIONS]
    assert not a.complete and not a.findings and a.gaps[0].native_return_code == 8


def test_load_checks_do_not_infer_unused_from_an_incomplete_case_catalog():
    m = model()
    m.GetPresentUnits = lambda: pytest.fail("unitless checks")
    m.LoadPatterns = catalog(["UX", "D"])
    m.LoadCases = NS(
        GetNameList_1=lambda *_: (1, ["C"], 0),
        GetTypeOAPI_2=lambda *_: (1, 0, 0, 0, False, 0),
        StaticLinear=NS(GetLoads=lambda *_: (2, ["Accel", "Load"], ["UX", "D"], [1.0, 0.0], 0)),
    )
    m.RespCombo = catalog(["U"], GetCaseList_1=lambda *_: (2, [0, 1], ["C", "C"], [0, 0], [1.0, 1.0], 0))
    inspector = ModelInspector(m)
    unused, members = Check.UNREFERENCED_PATTERNS, Check.COMBINATION_REFERENCES
    result = inspector.inspect([unused, members])
    assert [x.object_names for x in result.checks[unused].findings] == [("UX",)]
    assert [x.evidence["reference_type"] for x in result.checks[members].findings] == ["combination"]
    m.LoadCases.GetTypeOAPI_2 = lambda *_: (3, 0, 0, 0, False, 0)
    a = inspector.inspect(unused).checks[unused]
    assert not a.complete and a.gaps and not a.findings
    assert ModelInspector(m, scope="selection").inspect(members).checks[members].gaps
