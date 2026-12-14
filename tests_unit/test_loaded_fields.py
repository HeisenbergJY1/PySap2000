"""Only values populated by model reads belong in an object snapshot."""

import json
from dataclasses import asdict
from fractions import Fraction
from types import SimpleNamespace

import pytest

from PySap2000 import COMError, get_operation_contract
from PySap2000.global_parameters import UnitSystem
from PySap2000.section import FrameSection
from PySap2000.structure_core import Area, Cable, Frame, Link, Material, Point


@pytest.fixture
def model():
    tables = {
        "Joint Coordinates": (["Joint", "XorR", "Y", "Z"], ["A", "0", "0", "0", "B", "3", "4", "0"]),
        "Connectivity - Frame": (["Frame", "JointI", "JointJ", "Length"], ["F", "A", "B", "5"]),
        "Frame Section Assignments": (["Frame", "AnalSect", "MatProp"], ["F", "S", "Default"]),
    }

    def read_table(key, *args):
        columns, data = tables[key]
        return 1, columns, len(data) // len(columns), data, 0

    return SimpleNamespace(
        tables=tables,
        DatabaseTables=SimpleNamespace(
            GetAvailableTables=lambda *a: (3, list(tables), list(tables), [1] * 3, 0),
            GetTableForDisplayArray=read_table,
        ),
        GetPresentUnits=lambda: int(UnitSystem.KN_M_C),
        PointObj=SimpleNamespace(
            GetCoordCartesian=lambda name, *a: (0., 0., 0., 0) if name == "A" else (3., 4., 0., 0),
            GetSelected=lambda *a: (False, 0),
            GetGUID=lambda *a: ("GUID", 0),
        ),
        FrameObj=SimpleNamespace(
            GetNameList=lambda *a: (1, ["F"], 0),
            GetPoints=lambda *a: ("A", "B", 0),
            GetSection=lambda *a: ("S", "", 0),
            GetLocalAxes=lambda *a: (0., False, 0),
            GetReleases=lambda *a: ([False] * 6, [False] * 6, [0.] * 6, [0.] * 6, 0),
            GetGUID=lambda *a: ("GUID", 0),
        ),
        PropFrame=SimpleNamespace(
            GetNameList=lambda *a: (2, ["S", "NP"], 0),
            GetTypeOAPI=lambda name: (14 if name == "NP" else 8, 0),
            GetRectangle=lambda name: ("", "M", 0.1, 0.2, -1, "", "", 0),
            GetNonPrismatic=lambda *a: (1, ["S"], ["S"], [1.], [1], [3], [3], 0, "", "", 0),
            GetSectProps=lambda name: (0.02,) + (0.,) * 11 + (0,),
        ),
        PropMaterial=SimpleNamespace(
            GetNameList=lambda *a: (1, ["M"], 0),
            GetTypeOAPI=lambda name: (1, 0, 0),
            GetMPIsotropic=lambda name: (200., 0., 0., 100., 0),
            GetMPUniaxial=lambda name: (200., 0., 0),
            GetWeightAndMass=lambda name: (0., 0., 0),
        ),
        AreaObj=SimpleNamespace(
            GetPoints=lambda *a: (3, ["A", "B", "C"], 0),
            GetProperty=lambda *a: ("SLAB", 0),
            GetLocalAxes=lambda *a: (0., False, 0),
            GetAutoMesh=lambda *a: (0, 2, 2, 0., 0., False, False, False, 0., 0., False,
                                    False, False, False, "ALL", False, 0., 0),
            GetModifiers=lambda *a: ([1.] * 10, 0),
            GetMass=lambda *a: (0., 0),
            GetGroupAssign=lambda *a: (0, [], 0),
            GetSelected=lambda *a: (False, 0),
            GetGUID=lambda *a: ("GUID", 0),
        ),
        CableObj=SimpleNamespace(
            GetPoints=lambda *a: ("A", "B", 0),
            GetProperty=lambda *a: ("WIRE", 0),
            GetCableData=lambda *a: (1, 1, 0., 0., False, False, [1.] * 11, 0),
            GetGUID=lambda *a: ("GUID", 0),
        ),
        LinkObj=SimpleNamespace(
            GetPoints=lambda *a: ("A", "A", 0),
            GetProperty=lambda *a: ("SPRING", 0),
            GetLocalAxes=lambda *a: (0., False, 0),
            GetPropertyFD=lambda *a: ("None", 0),
            GetGUID=lambda *a: ("GUID", 0),
        ),
    )


@pytest.mark.parametrize("cls", [Point, Frame, Area, Cable, Link, Material, FrameSection])
def test_constructor_values_are_not_readbacks(cls):
    obj = cls("ID")
    assert obj.loaded_fields == frozenset()
    assert obj.to_dict() == {}
    assert not obj.is_loaded("unknown")
    all_values = obj.to_dict(loaded_only=False)
    assert "ID" in all_values.values()
    assert not any(name.startswith("_") for name in all_values)
    assert "loaded_fields" not in all_values
    assert json.loads(json.dumps(all_values)) == all_values
    if cls is FrameSection:
        assert all_values["weight_per_meter"] is None


@pytest.mark.parametrize("cls, expected", [
    (Point, dict(no="A", x=0., y=0., z=0.)),
    (Frame, dict(no="A", start_point="A", end_point="B", section="S", s_auto="")),
    (Area, dict(no="A", points=["A", "B", "C"], section="SLAB")),
    (Cable, dict(no="A", start_point="A", end_point="B", section="WIRE")),
    (Link, dict(no="A", start_point="A", end_point=None, is_single_joint=True, property_name="SPRING")),
])
def test_basic_reads_only_expose_supplied_fields(model, cls, expected):
    obj = cls.get_basic(model, "A")
    assert obj.loaded_fields == frozenset(expected)
    assert isinstance(obj.loaded_fields, frozenset)
    assert all(obj.is_loaded(name) for name in expected)
    assert obj.to_dict() == obj.to_dict(loaded_only=True) == expected
    assert "comment" not in obj.to_dict() and obj.to_dict(loaded_only=False)["comment"] == ""
    assert asdict(obj) == asdict(cls(**expected))


def test_point_refresh_and_failed_read_preserve_consistent_values(model):
    point = Point.get_by_name(model, "A")
    previous = dict(no="A", x=0., y=0., z=0., selected=False, guid="GUID")
    assert point.to_dict() == previous
    model.PointObj.GetCoordCartesian = lambda *a: (2., 3., 4., 0)
    model.PointObj.GetGUID = lambda *a: ("", 7)
    with pytest.raises(COMError):
        point._get(model)
    assert point.to_dict() == previous
    assert point._get(model, include_details=False) is point
    assert point.to_dict() == dict(no="A", x=2., y=3., z=4.)
    assert point.get_selected(model) is False
    assert point.is_loaded("selected") and not point.is_loaded("guid")
    point.no = "B"
    assert point.to_dict() == {}
    point.get_selected(model)
    assert point.to_dict() == dict(no="B", selected=False)


def test_overlapping_coordinate_reads_do_not_pair_angles_with_the_wrong_radius(model):
    model.PointObj.GetCoordCylindrical = lambda *a: (3., 90., 4., 0)
    model.PointObj.GetCoordSpherical = lambda *a: (5., 90., 53., 0)
    point = Point(no="A")
    point.get_coord_cylindrical(model)
    point.get_coord_spherical(model)
    assert point.is_loaded("a") and point.is_loaded("b")
    assert not point.is_loaded("theta")
    point.get_coord_cylindrical(model)
    assert point.to_dict() == dict(no="A", r=3., theta=90., z=4.)


def test_json_normalizes_non_builtin_real_values_accepted_by_reads(model):
    model.PointObj.GetCoordCartesian = lambda *a: (Fraction(1, 2), 0., 0., 0)
    data = Point.get_basic(model, "A").to_dict()
    assert json.loads(json.dumps(data)) == dict(no="A", x=0.5, y=0., z=0.)


def test_only_complete_write_readbacks_add_loaded_fields(model):
    point = Point.get_basic(model, "A")
    model.PointObj.SetGUID = lambda *a: 0
    model.PointObj.GetGUID = lambda *a: ("", 9)
    with pytest.raises(COMError):
        point.set_guid(model, "")
    assert not point.is_loaded("guid")
    model.PointObj.GetGUID = lambda *a: ("generated", 0)
    assert point.set_guid(model, "") == 0
    assert point.to_dict() == dict(no="A", x=0., y=0., z=0., guid="generated")


def test_bulk_reads_only_mark_present_optional_columns_and_requested_length(model):
    point, = Point.get_all(model, ["A"])
    assert point.to_dict() == dict(no="A", x=0., y=0., z=0.)
    frame, = Frame.get_all(model, ["F"], include_length=False)
    assert frame.to_dict() == dict(no="F", start_point="A", end_point="B", section="S")
    model.tables["Joint Coordinates"] = (
        ["Joint", "XorR", "Y", "Z", "CoordSys"], ["A", "0", "0", "0", "Global", "B", "3", "4", "0", ""],
    )
    model.tables["Frame Section Assignments"] = (["Frame", "AnalSect", "AutoSelect"], ["F", "S", ""])
    a, b = Point.get_all(model, ["A", "B"])
    assert a.to_dict()["coordinate_system"] == "Global"
    assert not b.is_loaded("coordinate_system")
    frame, = Frame.get_all(model, ["F"])
    assert frame.to_dict() == dict(no="F", start_point="A", end_point="B", section="S", s_auto="", length=5.)


@pytest.mark.parametrize("details", [False, True])
@pytest.mark.parametrize("weight", [False, True])
def test_frame_calculations_are_independent_of_detail_reads(model, details, weight):
    frame = Frame.get_by_name(model, "F", include_details=details, calculate_weight=weight)
    expected = dict(no="F", start_point="A", end_point="B", section="S", s_auto="")
    if details:
        expected.update(section_type=8, section_type_name="Rectangle", local_axis_angle=0.,
                        advanced_axes=False, release_i=[False] * 6, release_j=[False] * 6, guid="GUID", length=5.)
    if weight:
        expected["weight"] = 0.
    assert frame.to_dict() == expected
    assert json.loads(json.dumps(frame.to_dict())) == expected
    frame._get(model, include_details=False, calculate_weight=False)
    assert frame.to_dict() == Frame.get_basic(model, "F").to_dict()


def test_batch_mass_only_publishes_after_all_calculations_succeed(model):
    frame = Frame(no="F", section="manual", weight=10.)
    model.PropMaterial.GetWeightAndMass = lambda _: (0., 0., 7)
    with pytest.raises(COMError):
        Frame.calculate_weights_batch(model, [frame])
    assert frame.to_dict() == {}
    model.PropMaterial.GetWeightAndMass = lambda _: (0., 0., 0)
    Frame.calculate_weights_batch(model, [frame])
    assert frame.to_dict() == {"no": "F", "weight": 0.}


def test_section_fields_depend_on_shape_and_mass_request(model):
    basic = FrameSection.get_basic(model, "S")
    props = {"area", "as2", "as3", "torsion", "i22", "i33", "s22", "s33", "z22", "z33", "r22", "r33"}
    common = {"name", "property_type", "type_name", "color", "notes", "guid", "material"} | props
    rectangle = common | {"height", "width", "file_name"}
    assert basic.loaded_fields == rectangle
    assert basic.to_dict()["guid"] is None
    assert type(basic.to_dict()["property_type"]) is int
    uniform, tapered = FrameSection.get_all(model)
    assert uniform.loaded_fields == rectangle | {"weight_per_meter"}
    assert uniform.to_dict()["weight_per_meter"] == 0.
    assert tapered.loaded_fields == common | {
        "np_num_segments", "np_start_secs", "np_end_secs", "np_lengths", "np_length_types", "np_ei33", "np_ei22",
    }
    uniform.name = "NP"
    uniform._get(model)
    assert uniform.to_dict() == tapered.to_dict()
    assert "weight_per_meter" not in uniform.to_dict()


@pytest.mark.parametrize("symmetry, mechanics", [(0, {"e", "u", "a", "g"}), (3, {"e", "a"}), (1, set()), (2, set())])
def test_material_includes_only_mechanical_values_read_for_symmetry(model, symmetry, mechanics):
    material, = Material.get_all(model)
    assert material.is_loaded("u")
    model.PropMaterial.GetTypeOAPI = lambda _: (1, symmetry, 0)
    material._get(model)
    assert material.loaded_fields == {"name", "type", "symmetry_type", "w", "m"} | mechanics
    assert material.to_dict() == Material.get_by_name(model, "M").to_dict()
    assert type(material.to_dict()["type"]) is int


def test_area_details_and_follow_up_reads_are_detached_json(model):
    area, = Area.get_all(model, ["A"])
    data = area.to_dict()
    assert data == Area.get_by_name(model, "A").to_dict()
    assert set(data) == {"no", "points", "section", "local_axis_angle", "local_axes_advanced", "auto_mesh",
                         "modifiers", "mass_per_area", "groups", "selected", "guid"}
    assert data["local_axes_advanced"] is None and data["groups"] == []
    assert type(data["auto_mesh"]["mesh_type"]) is int
    assert json.loads(json.dumps(data)) == data
    data["points"].clear()
    data["auto_mesh"]["n1"] = 7
    assert area.points == ["A", "B", "C"] and area.auto_mesh.n1 == 2
    model.AreaObj.GetThickness = lambda *a: (2, "", 0., [0.2] * 3, 0)
    area.get_thickness(model)
    assert area.to_dict()["thickness_pattern_sf"] == 0.
    assert area.to_dict()["thickness"] == [0.2] * 3


def test_area_axis_state_updates_when_advanced_settings_change(model):
    area = Area.get_by_name(model, "A")
    assert area.to_dict()["local_axes_advanced"] is None
    model.AreaObj.GetLocalAxes = lambda *a: (10., True, 0)
    area.get_local_axes(model)
    assert not area.is_loaded("local_axes_advanced")
    model.AreaObj.GetLocalAxesAdvanced = lambda *a: (True, 31, 1, "Global", [1, 2], ["", ""], [0.] * 3, 0)
    area.get_local_axes_advanced(model)
    assert area.to_dict()["local_axes_advanced"]["pl_dir"] == [1, 2]
    model.AreaObj.GetLocalAxes = lambda *a: (0., False, 0)
    area.get_local_axes(model)
    assert area.to_dict()["local_axes_advanced"] is None


def test_link_known_absence_differs_from_missing_read(model):
    link, = Link.get_all(model, ["L"])
    data = link.to_dict()
    assert data == Link.get_by_name(model, "L").to_dict()
    assert data == dict(no="L", start_point="A", end_point=None, is_single_joint=True, property_name="SPRING",
                        fd_property_name=None, local_axis_angle=0., advanced_axes=False, guid="GUID")
    link._get(model, include_details=False)
    assert not link.is_loaded("fd_property_name")
    assert link.get_property_fd(model) is None
    assert link.is_loaded("fd_property_name")


def test_cable_details_serialize_parameters_but_omit_unread_creation_inputs(model):
    cable, = Cable.get_all(model, ["C"])
    data = cable.to_dict()
    assert set(data) == {"no", "start_point", "end_point", "section", "cable_type", "num_segs",
                         "added_weight", "projected_load", "use_deformed_geom", "model_using_frames",
                         "parameters", "guid", "length"}
    assert data["length"] == 5.
    assert data["parameters"]["tension_i_end"] == 1.
    assert json.loads(json.dumps(data)) == data


def test_cable_by_name_matches_bulk_read_and_declares_length(model):
    cable = Cable.get_by_name(model, "C")
    assert cable.to_dict() == Cable.get_all(model, ["C"])[0].to_dict()
    contract = get_operation_contract(Cable.get_by_name)
    assert contract.read_only and contract.calculations == ("length",)


def test_explicit_enrichment_adds_only_the_fields_computed(model):
    frame = Frame.get_basic(model, "F")
    frame._get_local_axes(model)
    assert frame.is_loaded("advanced_axes") and not frame.is_loaded("section_type")
    frame._get_section_type(model)
    frame._get_releases(model)
    frame._get_guid(model)
    frame._calculate_length(model)
    assert frame.to_dict() == Frame.get_by_name(model, "F", calculate_weight=False).to_dict()
    cable = Cable.get_basic(model, "C")
    cable._calculate_length(model)
    assert cable.to_dict()["length"] == 5.
    assert not cable.is_loaded("cable_type")


def test_cable_data_refresh_drops_previous_write_parameter(model):
    cable = Cable(no="C")
    model.CableObj.SetCableData = lambda *a: 0
    cable.set_cable_data(model, num_segs=1)
    assert cable.to_dict()["cable_value"] == 1.
    model.CableObj.GetCableData = lambda *a: (1, 1, 0., 0., False, False, [2.] * 11, 0)
    cable.get_cable_data(model)
    assert "cable_value" not in cable.to_dict()
    assert cable.to_dict()["parameters"]["tension_i_end"] == 2.
