from types import SimpleNamespace as NS

import pytest

from PySap2000.area import get_area_auto_mesh, get_area_thickness
from PySap2000.exceptions import COMError
from PySap2000.inspection.members import read_frame_section, read_frames


def test_zero_mesh_and_thickness_are_preserved_failed_reads_are_never_defaults():
    m = NS(
        AreaObj=NS(
            GetThickness=lambda *_: (2, "", 0.0, [0.0, 0.1, 0.2], 0),
            GetAutoMesh=lambda *_: (
                0,
                0,
                0,
                0.0,
                0.0,
                False,
                False,
                False,
                0.0,
                0.0,
                False,
                False,
                False,
                False,
                "",
                False,
                0.0,
                0,
            ),
        )
    )
    assert get_area_thickness(m, "A").thickness_pattern_sf == 0
    mesh = get_area_auto_mesh(m, "A")
    assert mesh.n1 == mesh.n2 == 0 and mesh.group == ""
    m.AreaObj.GetThickness = lambda *_: (2, "", 0.0, [], 7)
    with pytest.raises(COMError) as exc:
        get_area_thickness(m, "A")
    assert exc.value.details["native_return_code"] == 7
    m.AreaObj.GetAutoMesh = lambda *_: (0, 0, 0, 0)
    with pytest.raises(COMError, match="GetAutoMesh"):
        get_area_auto_mesh(m, "A")


def test_section_evidence_without_implicit_weight_and_unknown_values():
    m = NS(
        PropFrame=NS(
            GetTypeOAPI=lambda n: (8, 0),
            GetRectangle=lambda n: ("", "S", 0.2, 0.3, 7, "", "", 0),
            GetSectProps=lambda n: (0.02, *([0.0] * 11), 0),
        )
    )
    section = read_frame_section(m, "R")
    assert section.area == 0.02 and section.i22 == 0 and section.outer_diameter is None
    assert section.weight_per_meter is None
    m.PropMaterial = NS(GetWeightAndMass=lambda n: (77.0, 7.85, 0))
    assert read_frame_section(
        m, "R", calculate_weight=True, source_units=6
    ).weight_per_meter == pytest.approx(157)
    m.PropFrame.GetTypeOAPI = lambda n: (99, 0)
    unknown = read_frame_section(m, "R", calculate_weight=True, source_units=6)
    assert unknown.material is None and unknown.weight_per_meter is None and unknown.unavailable_fields


def test_frame_chords_share_only_one_call_worth_of_coordinates():
    calls = []
    m = NS(
        FrameObj=NS(
            GetNameList=lambda *_: (2, ["F", "G"], 0),
            GetPoints=lambda n: ("A", "B", 0),
            GetSection=lambda n: ("", "", 0),
        ),
        PointObj=NS(GetCoordCartesian=lambda n, *_: (calls.append(n) or int(n == "B"), 0, 0, 0)),
    )
    assert [r.length for r in read_frames(m)] == [1, 1]
    assert calls == ["A", "B"]
    m.PointObj.GetCoordCartesian = lambda *_: (0, 0, 0, 9)
    with pytest.raises(COMError, match="GetCoordCartesian"):
        read_frames(m)


@pytest.mark.parametrize("api", ["StaticLinear", "StaticNonlinear", "Buckling"])
def test_case_readers_share_strict_columns_no_synthesized_unit_factor(api):
    from PySap2000.loading.load_case import (
        get_buckling_loads,
        get_static_linear_loads,
        get_static_nonlinear_loads,
    )

    reader = {
        "StaticLinear": get_static_linear_loads,
        "StaticNonlinear": get_static_nonlinear_loads,
        "Buckling": get_buckling_loads,
    }[api]
    native = NS(GetLoads=lambda *_: (1, ["Load"], ["D"], [], 0))
    m = NS(LoadCases=NS(**{api: native}))
    with pytest.raises(COMError, match=api + ".GetLoads"):
        reader(m, "C")
    native.GetLoads = lambda *_: (0, [], [], [], 0)
    assert reader(m, "C") == ([], 0)
    native.GetLoads = lambda *_: (0, [], [], [], 11)
    with pytest.raises(COMError) as error:
        reader(m, "C")
    assert error.value.details["native_return_code"] == 11


def test_failed_or_unknown_case_type_cannot_become_linear_static():
    from PySap2000.loading.load_case import LoadCase

    for reply in [(1, 0, 1, 0, 0, 7), (99, 0, 1, 0, 0, 0)]:
        m = NS(LoadCases=NS(GetTypeOAPI_2=lambda *_, reply=reply: reply))
        with pytest.raises(COMError, match="LoadCases.GetTypeOAPI_2"):
            LoadCase.get_by_name(m, "C")
