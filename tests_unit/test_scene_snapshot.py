"""Offline contracts for operation-local geometry/scene extraction."""
from collections import Counter
from dataclasses import asdict, replace
import math
from types import SimpleNamespace

import pytest

from PySap2000.database_tables import DatabaseTables, TableData
from PySap2000.geometry import CableElement3D, FrameElement3D, Model3D, ModelExtractor, Point3D
from PySap2000.global_parameters.units import UnitSystem
from PySap2000.visualization import extract_scene, extract_scene_from_database_tables
from PySap2000.visualization.legacy_extract import extract_model_data
from PySap2000.visualization.adapters import model3d_to_scene, model_data_to_scene
from PySap2000.visualization.testing import FrameData, ModelData
from PySap2000.visualization.scene import Scene3D, SceneMetadata


class FakeModel:
    """Count reads and return the same small model in current display units."""

    def __init__(self):
        self.units = int(UnitSystem.N_MM_C)
        self.calls = Counter()
        self.offset = 0.0
        self.failures = {}
        self.rows = {
            "Joint Coordinates": [
                {"Joint": "1", "XorR": 0.123456789, "Y": 0, "Z": 0},
                {"Joint": "2", "XorR": 4.123456789, "Y": 0, "Z": 0},
                {"Joint": "3", "XorR": 4.123456789, "Y": 3, "Z": 0},
            ],
            "Connectivity - Frame": [
                {"Frame": "f1", "JointI": "1", "JointJ": "2"},
                {"Frame": "f2", "JointI": "2", "JointJ": "3"},
            ],
            "Frame Section Assignments": [
                {"Frame": "f1", "AnalSect": "R"},
                {"Frame": "f2", "AnalSect": "R"},
            ],
            "Connectivity - Cable": [
                {"Cable": "c1", "JointI": "1", "JointJ": "3"},
                {"Cable": "c2", "JointI": "2", "JointJ": "3"},
            ],
            "Cable Section Assignments": [
                {"Cable": "c1", "CableSect": "C"},
                {"Cable": "c2", "CableSect": "C"},
            ],
            "Connectivity - Area": [{"Area": "a1", "Joint1": "1", "Joint2": "2", "Joint3": "3"}],
            "Area Section Assignments": [{"Area": "a1", "Section": "S"}],
        }
        self.PointObj = SimpleNamespace(
            GetRestraint=lambda name: self.read("support", name, ([True, True, True, False, False, False] if name == "1" else [False] * 6, 0)),
            GetGroupAssign=lambda name, *args: self.read("point_groups", name, (3, ["ALL", "~system", "G"], 0)),
            GetCoordCartesian=self.point_coords,
            GetTransformationMatrix=lambda name,*args: self.read("point_matrix",name,([1.,0.,0.,0.,1.,0.,0.,0.,1.],0)),
        )
        self.FrameObj = SimpleNamespace(
            GetNameList=lambda *args: (2, ["f1", "f2"], 0),
            GetPoints=lambda name, *args: self.read("frame_endpoints", name, ("1", "2", 0) if name == "f1" else ("2", "3", 0)),
            GetSection=lambda name: ("R", "", 0),
            GetGroupAssign=lambda name, *args: self.read("frame_groups", name, (2, ["ALL", "G"], 0)),
            GetMaterialOverwrite=lambda name: self.read("material", name, ("Override" if name == "f2" else "None", 0)),
            GetLocalAxes=lambda name, *args: self.read("frame_axes", name, (12.5, False, 0)),
            GetTransformationMatrix=lambda name,*args: self.read("frame_matrix",name,([1.,0.,0.,0.,0.,-1.,0.,1.,0.],0)),
        )
        self.CableObj = SimpleNamespace(
            GetNameList=lambda *args: (2, ["c1", "c2"], 0),
            GetPoints=lambda name, *args: self.read("cable_endpoints", name, ("1", "3", 0) if name == "c1" else ("2", "3", 0)),
            GetProperty=lambda name, *args: ("C", 0),
            GetGroupAssign=lambda name, *args: self.read("cable_groups", name, (2, ["ALL", "G"], 0)),
        )
        self.AreaObj = SimpleNamespace(
            GetGroupAssign=lambda name, *args: self.read("area_groups", name, (2, ["ALL", "G"], 0)),
            GetLocalAxes=lambda name, *args: self.read("area_axes", name, (7.5, False, 0)),
        )
        self.PropFrame = SimpleNamespace(
            GetTypeOAPI=lambda name: self.read("section_type", name, (8, 0)),
            GetRectangle=lambda name: self.read("section", name, ("", "Steel", .6 * self.scale, .3 * self.scale, 0, "", "", 0)),
        )
        self.PropCable = SimpleNamespace(
            GetProp=lambda name: self.read("cable_section", name, ("CableSteel", math.pi * (.02 * self.scale) ** 2 / 4, -1, "", "", 0)),
            GetModifiers=lambda name, *args: self.read("cable_modifiers", name, ([1, 1, 1], 0)),
        )

    @property
    def scale(self):
        return 1000 if self.units == int(UnitSystem.N_MM_C) else 1

    def read(self, kind, name, result):
        self.calls[kind, name] += 1
        failure = self.failures.get((kind, name))
        if isinstance(failure, Exception):
            raise failure
        return result if failure is None else failure

    def GetPresentUnits(self):
        return self.units

    def SetPresentUnits(self, value):
        self.units = value
        self.calls["units", value] += 1
        return 0

    def point_coords(self, name, *args):
        row = next(row for row in self.rows["Joint Coordinates"] if row["Joint"] == name)
        xyz = tuple(float(row[key]) * self.scale for key in ("XorR", "Y", "Z"))
        return self.read("point_coordinates", name, (*xyz, 0))

    def table(self, model, key, *, group_name="", **kwargs):
        assert model is self
        self.calls["table", key] += 1
        failure = self.failures.get(("table", key))
        if isinstance(failure, Exception):
            raise failure
        if failure is not None:
            return failure
        rows = [dict(row) for row in self.rows.get(key, [])]
        if key == "Joint Coordinates":
            for row in rows:
                for axis in ("XorR", "Y", "Z"):
                    if isinstance(row[axis], (int, float)):
                        row[axis] = (row[axis] + (self.offset if axis == "XorR" else 0)) * self.scale
        if group_name == "G" and key == "Connectivity - Frame":
            rows = rows[:1]
        fields = list(dict.fromkeys(key for row in rows for key in row))
        return TableData(key, 1, fields, len(rows), [str(row.get(field, "")) for row in rows for field in fields])


@pytest.fixture
def model(monkeypatch):
    model = FakeModel()
    monkeypatch.setattr(DatabaseTables, "get_table_for_display", model.table)
    return model


def test_scene_reads_shared_data_once_and_keeps_geometry(model):
    scene = extract_scene(model)
    assert isinstance(scene, Scene3D) and isinstance(scene.metadata, SceneMetadata)
    assert model.calls["table", "Joint Coordinates"] == 1
    assert not any(count for (kind, _), count in model.calls.items() if kind in {"frame_endpoints", "cable_endpoints", "point_coordinates"})
    assert model.calls["section", "R"] == 1
    assert model.calls["cable_section", "C"] == 1
    assert model.calls["section_type", "C"] == 0
    assert all(model.calls["support", name] == 1 for name in ("1", "2", "3"))
    assert scene.node_map["1"] == (0.123456789, 0, 0)
    assert [f.start_node for f in scene.frames] == ["1", "2", "1", "2"]
    assert [f.material for f in scene.frames] == ["Steel", "Override", "CableSteel", "CableSteel"]
    assert scene.frames[0].section_parameters == {"height": .6, "width": .3}
    assert scene.section_catalog["C"].parameters["diameter"] == pytest.approx(.02)
    assert scene.section_catalog["C"].material == "CableSteel"
    assert scene.areas[0].points == ("1", "2", "3")
    assert scene.areas[0].local_axis_angle == 7.5
    assert scene.nodes[0].groups == ("G",)
    assert asdict(scene.restraints[0]) == dict(node="1", ux=True, uy=True, uz=True, rx=False, ry=False, rz=False, local_axes=((1.,0.,0.),(0.,1.,0.),(0.,0.,1.)))
    assert scene.metadata.complete and scene.metadata.issues == ()
    assert model.units == int(UnitSystem.N_MM_C)


def test_all_batch_uses_one_joint_table_and_preserves_scale(model):
    geometry = ModelExtractor(model).extract_all_elements_batch()
    assert isinstance(geometry, Model3D)
    assert model.calls["table", "Joint Coordinates"] == 1
    assert isinstance(geometry.elements[2], CableElement3D)
    assert geometry.elements[0].point_i == Point3D(.123456789, 0, 0)
    assert geometry.elements[0].section_params == {"height": .6, "width": .3}
    assert geometry.elements[2].diameter == pytest.approx(.02)
    assert geometry.elements[2].area == pytest.approx(math.pi * .02 ** 2 / 4)
    assert geometry.issues == ()


def test_scene_and_legacy_projection_equal_and_refresh_between_extractions(model):
    scene = extract_scene(model)
    model.calls.clear()
    legacy = extract_model_data(model)
    assert legacy.nodes == dict(scene.node_map)
    assert [(f.name, f.start_node, f.end_node, f.section) for f in legacy.frames] == [(f.name, f.start_node, f.end_node, f.section_name) for f in scene.frames]
    assert [asdict(r) for r in legacy.restraints] == [asdict(r) for r in scene.restraints]
    assert legacy.section_cache["C"]["diameter"] == pytest.approx(.02)
    assert model.calls["table", "Joint Coordinates"] == 1
    model.offset = 2
    updated = extract_scene(model)
    assert updated.node_map["1"][0] == pytest.approx(scene.node_map["1"][0] + 2)
    assert model.calls["table", "Joint Coordinates"] == 2


def test_group_filter_shares_full_point_map_and_filters_connectivity(model):
    scene = extract_scene(model, group="G")
    assert [f.name for f in scene.frames] == ["f1", "c1", "c2"]
    assert len(scene.nodes) == 3
    assert model.calls["table", "Joint Coordinates"] == 1


def test_invalid_joint_and_connected_elements_have_named_diagnostics(model, caplog):
    model.rows["Joint Coordinates"][1]["XorR"] = "bad coordinate"
    scene = extract_scene(model)
    assert set(scene.node_map) == {"1", "3"}
    assert [frame.name for frame in scene.frames] == ["c1"]
    assert scene.areas == ()
    assert not scene.metadata.complete
    assert {(issue.kind, issue.name) for issue in scene.metadata.issues} >= {("point", "2"), ("frame", "f1"), ("frame", "f2"), ("cable", "c2"), ("area", "a1")}
    assert all(issue.reason for issue in scene.metadata.issues)
    assert "f1" in caplog.text and "2" in caplog.text


@pytest.mark.parametrize("failure", [RuntimeError("support disconnected"), ([True] * 6, 7)])
def test_support_failures_are_visible_and_do_not_fabricate_fixity(model, failure):
    model.failures["support", "1"] = failure
    scene = extract_scene(model)
    assert scene.restraints == ()
    assert not scene.metadata.complete
    assert any(issue.kind == "restraint" and issue.name == "1" and issue.reason for issue in scene.metadata.issues)
    assert model.calls["support", "1"] == 1
    assert model.units == int(UnitSystem.N_MM_C)


def test_table_failure_restores_units_and_is_not_an_empty_success(model):
    model.failures["table", "Connectivity - Frame"] = RuntimeError("table unavailable")
    scene = extract_scene(model)
    assert [frame.name for frame in scene.frames] == ["c1", "c2"]
    assert not scene.metadata.complete
    assert any(issue.name == "Connectivity - Frame" and "table unavailable" in issue.reason for issue in scene.metadata.issues)
    assert model.units == int(UnitSystem.N_MM_C)


def test_database_preview_uses_snapshot_validation_without_object_reads(model):
    model.rows["Connectivity - Frame"].append({"Frame": "broken", "JointI": "missing", "JointJ": "2"})
    scene = extract_scene_from_database_tables(model, model_name="Preview", units="N-mm-C")
    assert [frame.name for frame in scene.frames] == ["f1", "f2"]
    assert scene.metadata.model_name == "Preview" and scene.metadata.units == "N-mm-C"
    assert not scene.metadata.complete
    assert any(issue.kind == "frame" and issue.name == "broken" and "missing" in issue.reason for issue in scene.metadata.issues)
    assert all(kind == "table" for kind, _ in model.calls)
    assert model.calls["table", "Joint Coordinates"] == 1


def test_geometry_and_scene_imports_do_not_load_optional_renderers():
    import subprocess
    import sys
    result = subprocess.run([sys.executable, "-c", "import sys; from PySap2000.geometry import ModelExtractor, Point3D; from PySap2000.visualization import Scene3D, extract_scene; assert not ({'pyvista', 'vtk', 'rhino3dm'} & sys.modules.keys())"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_direct_geometry_reuses_coordinates_and_matches_batch(model):
    extractor = ModelExtractor(model)
    direct = extractor.extract_all_elements()
    direct_calls = model.calls.copy()
    model.calls.clear()
    batch = extractor.extract_all_elements_batch()
    assert direct.to_dict() == batch.to_dict()
    assert all(direct_calls["point_coordinates", name] == 1 for name in ("1", "2", "3"))
    assert direct_calls["section", "R"] == 1
    assert direct_calls["cable_section", "C"] == 1
    assert all(direct_calls["frame_endpoints", name] == 1 for name in ("f1", "f2"))
    assert direct.issues == ()


def test_explicit_geometry_names_stay_supported(model):
    geometry = ModelExtractor(model).extract_frame_elements(frame_names=["f2"])
    assert [frame.name for frame in geometry.elements] == ["f2"]
    assert geometry.elements[0].material == "Override"
    assert model.calls["frame_endpoints", "f1"] == 0


def test_geometry_refreshes_sections_on_each_call(model):
    extractor = ModelExtractor(model)
    first = extractor.extract_all_elements_batch()
    model.PropFrame.GetRectangle = lambda name: model.read("section", name, ("", "Steel", .8 * model.scale, .3 * model.scale, 0, "", "", 0))
    second = extractor.extract_all_elements_batch()
    assert first.elements[0].section_params["height"] == .6
    assert second.elements[0].section_params["height"] == .8
    assert model.calls["section", "R"] == 2


@pytest.mark.parametrize("operation, name, failure", [
    ("section_type", "R", (8, 6)),
    ("section", "R", RuntimeError("profile disconnected")),
    ("cable_section", "C", ("CableSteel", 1.0, -1, "", "", 9)),
    ("frame_axes", "f1", (99, False, 5)),
    ("material", "f2", ("wrong material", 3)),
    ("point_groups", "1", (2, ["ALL", "false group"], 4)),
])
def test_failed_properties_are_explicit_and_never_use_failed_outputs(model, operation, name, failure):
    model.failures[operation, name] = failure
    scene = extract_scene(model)
    assert not scene.metadata.complete
    assert any(issue.name == name and issue.reason for issue in scene.metadata.issues)
    assert scene.frames[0].local_axis_angle != 99
    assert scene.frames[1].material != "wrong material"
    assert "false group" not in scene.nodes[0].groups


@pytest.mark.parametrize("operation, name", [("support", "1"), ("section_type", "R"), ("section", "R"), ("cable_section", "C")])
def test_strict_read_failures_propagate_and_restore_units(model, monkeypatch, operation, name):
    from PySap2000.config import config
    monkeypatch.setattr(config, "strict_mode", True)
    model.failures[operation, name] = RuntimeError("read disconnected")
    with pytest.raises(Exception, match="read disconnected"):
        extract_scene(model)
    assert model.units == int(UnitSystem.N_MM_C)


@pytest.mark.parametrize("value", ["NaN", "inf", "-inf", ""])
def test_invalid_coordinates_are_reported_without_fabricating_zero(model, value):
    model.rows["Joint Coordinates"][0]["XorR"] = value
    scene = extract_scene(model)
    assert "1" not in scene.node_map
    assert any(issue.kind == "point" and issue.name == "1" and issue.skipped for issue in scene.metadata.issues)


def test_read_scope_spans_all_reads_and_exits_on_strict_failure(model, monkeypatch):
    from contextlib import contextmanager
    from PySap2000.config import config
    state = []
    original = model.table

    @contextmanager
    def scope(sap_model):
        assert sap_model is model
        state.append("enter")
        try:
            yield
        finally:
            state.append("exit")

    def table(*args, **kwargs):
        assert state == ["enter"]
        return original(*args, **kwargs)

    monkeypatch.setattr(DatabaseTables, "read_scope", scope)
    monkeypatch.setattr(DatabaseTables, "get_table_for_display", table)
    monkeypatch.setattr(config, "strict_mode", True)
    model.failures["support", "1"] = RuntimeError("read disconnected")
    with pytest.raises(RuntimeError):
        extract_scene(model)
    assert state == ["enter", "exit"]


def test_snapshot_uses_lazy_rows_without_copying_or_materializing(model, monkeypatch):
    from PySap2000.geometry._snapshot import ModelSnapshot
    row = {"Joint": "1", "XorR": "1", "Y": "2", "Z": "3"}
    calls = []

    class LazyTable:
        def iter_dicts(self):
            calls.append("iterate")
            yield row

        def to_dict_list(self):
            pytest.fail("lazy table was unnecessarily materialized")

    monkeypatch.setattr(DatabaseTables, "get_table_for_display", lambda *args, **kwargs: LazyTable())
    with ModelSnapshot(model) as snapshot:
        assert next(iter(snapshot.table_rows("Joint Coordinates"))) is row
        assert snapshot.points == {"1": (1, 2, 3)}
        assert snapshot.points == {"1": (1, 2, 3)}
    assert calls == ["iterate", "iterate"]


def test_snapshot_does_not_copy_legacy_table_rows(model, monkeypatch):
    from PySap2000.geometry._snapshot import ModelSnapshot
    row = {"Joint": "1", "XorR": "1", "Y": "2", "Z": "3"}
    monkeypatch.setattr(DatabaseTables, "get_table_for_display", lambda *args, **kwargs: SimpleNamespace(to_dict_list=lambda: [row]))
    with ModelSnapshot(model) as snapshot:
        assert next(iter(snapshot.table_rows("Joint Coordinates"))) is row


def test_partial_sd_profile_reports_skipped_shape(model):
    model.PropFrame.GetTypeOAPI = lambda name: (13, 0)
    model.PropFrame.GetSDSection = lambda *args: ("Steel", 2, ["outer", "lost"], [102, 201], 0, 0, "", "", 0)
    model.PropFrame.SDShape = SimpleNamespace(
        GetSolidCircle=lambda *args: ("Steel", "", 0, 0, 0, 1.0 * model.scale, False, 0, 0., 0., "", "", 0),
        GetPolygon=lambda *args: ("", "", 3, [0, 1, 0], [0, 0, 1], [0.] * 3, 0, False, "", 8),
    )
    scene = extract_scene(model)
    assert scene.frames[0].section_type == "SD"
    assert not scene.metadata.complete
    assert any("lost" in issue.name and issue.reason for issue in scene.metadata.issues)


def test_table_length_is_not_used_as_full_precision_geometry(model):
    model.rows["Joint Coordinates"][0].update(XorR=0, Y=0, Z=0)
    model.rows["Joint Coordinates"][1].update(XorR=1, Y=1, Z=0)
    model.rows["Connectivity - Frame"][0]["Length"] = "1.41421"
    frame = ModelExtractor(model).extract_frame_elements_batch().elements[0]
    assert frame.length() == math.sqrt(2)


def _hide_connectivity_tables(model, monkeypatch, *kinds, failure=None):
    original = DatabaseTables.get_table_for_display
    hidden = {f"Connectivity - {kind.title()}" for kind in kinds}

    def unavailable(sap_model, key, **kwargs):
        if key in hidden:
            model.calls["table", key] += 1
            if failure is not None:
                raise failure
            return None
        return original(sap_model, key, **kwargs)

    monkeypatch.setattr(DatabaseTables, "get_table_for_display", unavailable)


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("verify_with", ["count", "names"])
def test_missing_empty_cable_and_area_tables_do_not_make_scene_incomplete(model, monkeypatch, strict, verify_with):
    from PySap2000.config import config
    monkeypatch.setattr(config, "strict_mode", strict)
    model.rows["Connectivity - Frame"] = model.rows["Connectivity - Frame"][:1]
    for kind, api in (("cable", model.CableObj), ("area", model.AreaObj)):
        if verify_with == "count":
            api.Count = lambda kind=kind: model.read("count", kind, 0)
        api.GetNameList = lambda *args, kind=kind: model.read("names", kind, (0, [], 0))
    _hide_connectivity_tables(model, monkeypatch, "cable", "area")

    scene = extract_scene(model)

    assert [frame.name for frame in scene.frames] == ["f1"]
    assert scene.areas == ()
    assert scene.metadata.complete and scene.metadata.issues == ()
    for kind in ("cable", "area"):
        assert model.calls["table", f"Connectivity - {kind.title()}"] == 1
        assert model.calls["names", kind] == (1 if verify_with == "names" else 0)
        assert model.calls["count", kind] == (1 if verify_with == "count" else 0)
    assert model.units == int(UnitSystem.N_MM_C)


@pytest.mark.parametrize("kind", ["frame", "cable", "area"])
def test_missing_nonempty_connectivity_table_stays_incomplete(model, monkeypatch, kind):
    api = getattr(model, kind.title() + "Obj")
    api.Count = lambda: model.read("count", kind, 1)
    # A verified positive count must never be treated as a COM status code,
    # nor overridden by another enumeration claiming that no objects exist.
    api.GetNameList = lambda *args: model.read("names", kind, (0, [], 0))
    _hide_connectivity_tables(model, monkeypatch, kind)

    scene = extract_scene(model)

    assert not scene.metadata.complete
    assert any(issue.name == f"Connectivity - {kind.title()}" and "table unavailable" in issue.reason for issue in scene.metadata.issues)
    assert model.calls["count", kind] == 1
    assert model.calls["names", kind] == 0


@pytest.mark.parametrize("count_failure", [RuntimeError("count disconnected"), None, False, -1, "0", (0, 0)])
def test_failed_or_invalid_count_never_verifies_empty_connectivity(model, monkeypatch, count_failure):
    def count():
        model.calls["count", "cable"] += 1
        if isinstance(count_failure, Exception):
            raise count_failure
        return count_failure
    model.CableObj.Count = count
    model.CableObj.GetNameList = lambda *args: model.read("names", "cable", (0, [], 7))
    _hide_connectivity_tables(model, monkeypatch, "cable")

    scene = extract_scene(model)

    assert not scene.metadata.complete
    issue = next(issue for issue in scene.metadata.issues if issue.name == "Connectivity - Cable")
    assert "Count" in issue.reason and "GetNameList" in issue.reason
    assert model.calls["count", "cable"] == 1
    assert model.calls["names", "cable"] == 1


def test_successful_empty_name_list_can_verify_after_count_raises(model, monkeypatch):
    def count():
        raise RuntimeError("count unavailable")
    model.CableObj.Count = count
    model.CableObj.GetNameList = lambda *args: model.read("names", "cable", (0, [], 0))
    _hide_connectivity_tables(model, monkeypatch, "cable")

    scene = extract_scene(model)

    assert scene.metadata.complete
    assert not any(frame.name.startswith("c") for frame in scene.frames)
    assert model.calls["names", "cable"] == 1


@pytest.mark.parametrize("name_result", [(1, ["c1"], 0), (0, ["c1"], 0), (False, [], 0), (0, [], 1)])
def test_missing_table_requires_valid_successful_empty_name_list(model, monkeypatch, name_result):
    model.CableObj.GetNameList = lambda *args: model.read("names", "cable", name_result)
    _hide_connectivity_tables(model, monkeypatch, "cable")

    scene = extract_scene(model)

    assert not scene.metadata.complete
    assert any(issue.name == "Connectivity - Cable" for issue in scene.metadata.issues)


def test_strict_table_ret1_for_verified_empty_class_is_not_failure(model, monkeypatch):
    from PySap2000.config import config
    from PySap2000.exceptions import COMError
    monkeypatch.setattr(config, "strict_mode", True)
    model.CableObj.Count = lambda: model.read("count", "cable", 0)
    _hide_connectivity_tables(model, monkeypatch, "cable", failure=COMError("table absent", details={"return_code": 1}))

    assert extract_scene(model).metadata.complete


def test_available_connectivity_tables_need_no_count_fallback(model):
    def unexpected_count():
        pytest.fail("Count fallback is only for unavailable connectivity tables")
    model.FrameObj.Count = model.CableObj.Count = model.AreaObj.Count = unexpected_count
    assert extract_scene(model).metadata.complete


def _collide_cable_names(model):
    for key in ("Connectivity - Cable", "Cable Section Assignments"):
        for row in model.rows[key]:
            row["Cable"] = row["Cable"].replace("c", "f", 1)


def _collide_section_names(model, name="R"):
    for row in model.rows["Frame Section Assignments"]:
        row["AnalSect"] = name
    for row in model.rows["Cable Section Assignments"]:
        row["CableSect"] = name
    model.FrameObj.GetLocalAxes = lambda *args: (0.0, False, 0)


def test_scene_retains_same_native_frame_and_cable_names(model):
    _collide_cable_names(model)

    scene = extract_scene(model)

    assert [frame.name for frame in scene.frames] == ["f1", "f2", "f1", "f2"]
    assert [frame.object_kind for frame in scene.frames] == ["frame", "frame", "cable", "cable"]
    assert [frame.object_identity for frame in scene.frames] == [
        ("frame", "f1"), ("frame", "f2"), ("cable", "f1"), ("cable", "f2"),
    ]
    assert [(frame.start_node, frame.end_node) for frame in scene.frames] == [
        ("1", "2"), ("2", "3"), ("1", "3"), ("2", "3"),
    ]
    assert scene.metadata.complete
    assert model.calls["table", "Joint Coordinates"] == 1
    assert not any(count for (kind, _), count in model.calls.items() if kind.endswith("endpoints"))


@pytest.mark.parametrize("name", ["R", "cable:R"])
def test_scene_catalog_keeps_same_native_property_names_separate(model, name):
    _collide_section_names(model, name)

    scene = extract_scene(model)

    assert [frame.section_name for frame in scene.frames] == [name] * 4
    assert len(scene.section_catalog) == 2
    rectangle = scene.section_for_frame(scene.frames[0])
    cable = scene.section_for_frame(scene.frames[2])
    assert rectangle.name == cable.name == name
    assert rectangle.section_type == "Rect"
    assert rectangle.parameters == {"height": .6, "width": .3}
    assert rectangle.material == "Steel"
    assert cable.section_type == "Circle"
    assert cable.parameters["diameter"] == pytest.approx(.02)
    assert cable.material == "CableSteel"
    assert scene.section_for_frame(scene.frames[1]) is rectangle
    assert scene.section_for_frame(scene.frames[3]) is cable
    assert model.calls["section", name] == model.calls["cable_section", name] == 1
    assert all(model.calls["support", node] == 1 for node in scene.node_map)


def _assert_collision_profiles(profiles):
    assert [len(points) for points in profiles] == [4, 4, 16, 16]
    for points in profiles[:2]:
        assert max(abs(y) for y, z in points) == pytest.approx(.15)
        assert max(abs(z) for y, z in points) == pytest.approx(.3)
    for points in profiles[2:]:
        assert all(math.hypot(y, z) == pytest.approx(.01) for y, z in points)


def test_shared_profiles_resolve_same_named_properties_by_object_kind(model):
    pytest.importorskip("numpy")
    from PySap2000.visualization.shared_geometry import frame_profile_shapes
    _collide_section_names(model)
    scene = extract_scene(model)

    profiles = [frame_profile_shapes(frame, scene.section_for_frame(frame))[0]["outer"] for frame in scene.frames]

    _assert_collision_profiles(profiles)


def test_rhino_keeps_native_names_and_resolves_typed_profiles(model):
    pytest.importorskip("numpy")
    from PySap2000.visualization.rhino import scene_builder
    from PySap2000.visualization.rhino.host import _object_name, _placement_parts

    _collide_cable_names(model)
    _collide_section_names(model)
    scene = replace(extract_scene(model), areas=())
    names, layers, profiles = [], [], []

    def add(item, prepared, layer_name, **routing):
        names.append(_object_name(item, routing["organize_by_geometry"]))
        layers.append("::".join(_placement_parts(item, layer_name, **routing)))
        profiles.append(item.outer)
        return f"guid-{len(profiles)}"

    host = SimpleNamespace(add=add, begin_edit=lambda: 1, end_edit=lambda token: None,
                           zoom_extents=lambda: None, owned_objects=lambda *args, **kwargs: {})
    builder = scene_builder.RhinoSceneBuilder(_host=host)
    options = scene_builder.DisplayOptions(solid=True, kinds=frozenset({"frame", "cable"}))
    result = builder.build_scene(scene, num_segments=16, options=options)

    assert result["stats"]["success"] == 4 and result["stats"]["failed"] == 0
    assert names == ["f1", "f2", "f1", "f2"]
    assert [layer.split("::")[-1] for layer in layers] == ["Frame", "Frame", "Cable", "Cable"]
    _assert_collision_profiles(profiles)


def test_model3d_and_legacy_adapters_preserve_frame_cable_name_collisions():
    model3d = Model3D(elements=[
        FrameElement3D("same", Point3D(0, 0, 0), Point3D(1, 0, 0), "R",
                       section_type="Rect", section_params={"width": .2, "height": .3}),
        CableElement3D("same", Point3D(1, 0, 0), Point3D(2, 0, 0), "R",
                       section_type="Circle", section_params={"diameter": .1}),
    ])
    scene = model3d_to_scene(model3d)
    assert [(item.name, item.object_kind) for item in scene.frames] == [("same", "frame"), ("same", "cable")]
    assert scene.section_for_frame(scene.frames[0]).section_type == "Rect"
    assert scene.section_for_frame(scene.frames[1]).section_type == "Circle"

    legacy = ModelData(
        nodes={"a": (0, 0, 0), "b": (1, 0, 0), "c": (2, 0, 0)},
        frames=[
            FrameData("same", "a", "b", "R", object_kind="frame"),
            FrameData("same", "b", "c", "R", object_kind="cable"),
        ],
        section_cache={
            ("frame", "R"): {"type": "Rect", "width": .2, "height": .3},
            ("cable", "R"): {"type": "Circle", "diameter": .1},
        },
    )
    adapted = model_data_to_scene(legacy)
    assert adapted.section_for_frame(adapted.frames[0]).section_type == "Rect"
    assert adapted.section_for_frame(adapted.frames[1]).section_type == "Circle"


def test_scene_preserves_native_restraint_and_member_directions(model):
    model.PointObj.GetTransformationMatrix=lambda *args: ([0.,-1.,0.,1.,0.,0.,0.,0.,1.],0)
    scene=extract_scene(model)
    assert scene.restraints[0].local_axes[0] == (0.,1.,0.)
    assert scene.frames[0].local_axes[1] == (0.,0.,1.)


def test_scene_direction_failure_is_visible_without_inventing_global_axes(model):
    model.failures["point_matrix","1"] = RuntimeError("unavailable")
    scene=extract_scene(model)
    assert scene.restraints[0].local_axes is None
    assert any(i.name == "1" and i.kind == "point" for i in scene.metadata.issues)


def test_recorded_native_local_to_global_matrices(model):
    import json
    from pathlib import Path
    samples=json.loads((Path(__file__).parent/"fixtures/sap2000_26_scene_axes.json").read_text())
    model.PointObj.GetTransformationMatrix=lambda *args: samples["point_rotated_z_90"]
    model.FrameObj.GetTransformationMatrix=lambda *args: samples["frame_global_x_default"]
    scene=extract_scene(model)
    assert scene.restraints[0].local_axes[0] == pytest.approx((0.,1.,0.),abs=1e-8)
    assert scene.frames[0].local_axes[1] == pytest.approx((0.,0.,1.))


def test_database_scene_units_are_real_not_just_a_metadata_label(model):
    scene=extract_scene_from_database_tables(model)
    assert scene.metadata.units == "N-m-C"
    assert scene.node_map["1"][0] == pytest.approx(.123456789)
    assert model.units == int(UnitSystem.N_MM_C)



def test_point_only_scene_extraction_does_not_read_unrelated_members_or_supports(model):
    value = extract_scene(model, kinds={"point"})
    assert len(value.nodes) == 3
    assert not value.frames and not value.areas and not value.restraints
    assert value.metadata.scope == ""
    assert value.metadata.object_kinds == frozenset({"point"})
    assert set(key[0] for key in model.calls) <= {"table", "point_groups", "units"}
    assert {key[1] for key in model.calls if key[0] == "table"} == {"Joint Coordinates"}
    assert model.units == int(UnitSystem.N_MM_C)


def test_area_only_scene_extraction_does_not_read_frame_properties(model):
    value = extract_scene(model, kinds={"area"})
    assert len(value.areas) == 1
    assert not value.frames and not value.restraints
    assert model.calls["section", "R"] == 0
    assert not any(key[0] in {"support", "point_groups", "frame_matrix"} for key in model.calls)


def test_selective_scene_rejects_unknown_object_kinds_before_model_access():
    with pytest.raises(ValueError, match="kind"):
        extract_scene(object(), kinds={"typo"})


@pytest.mark.parametrize("count", [6, 8, 10])
def test_scene_preserves_all_area_vertices_across_ordered_continuation_rows(model, count):
    # SAP2000 exports at most four joint columns per row, even for n-gons.
    vertices = [str(i) for i in range(1, count + 1)]
    for i in range(4, count + 1):
        model.rows["Joint Coordinates"].append({"Joint": str(i), "XorR": i, "Y": 2, "Z": 0})
    chunks = []
    for index in range(0, count, 4):
        row = {"Area": "a1", "NumJoints": str(count) if index == 0 else "", "Order": str(index // 4 + 1)}
        row.update({"Joint" + str(j + 1): value for j, value in enumerate(vertices[index:index + 4])})
        chunks.append(row)
    # Row order is explicit; sorting the exported table must not alter topology.
    model.rows["Connectivity - Area"] = list(reversed(chunks))
    scene = extract_scene(model)
    assert scene.metadata.complete, scene.metadata.issues
    assert len(scene.areas) == 1
    assert scene.areas[0].points == tuple(vertices)
    assert model.calls["table", "Connectivity - Area"] == 1


@pytest.mark.parametrize("rows", [
    [{"Area": "bad", "Joint1": "1", "Joint2": "2", "Joint3": "3"}] * 2,
    [{"Area": "bad", "NumJoints": "6", "Order": "1", "Joint1": "1", "Joint2": "2", "Joint3": "3", "Joint4": "1"}],
    [{"Area": "bad", "NumJoints": "6", "Order": "1", "Joint1": "1", "Joint2": "2", "Joint3": "3", "Joint4": "1"},
     {"Area": "bad", "NumJoints": "", "Order": "3", "Joint1": "2", "Joint2": "3"}],
    [{"Area": "bad", "NumJoints": "6", "Order": "1", "Joint1": "1", "Joint2": "2", "Joint3": "3", "Joint4": "1"},
     {"Area": "bad", "NumJoints": "6", "Order": "2", "Joint1": "2", "Joint2": "3"}],
    [{"Area": "bad", "NumJoints": "3", "Order": "2", "Joint1": "1", "Joint2": "2", "Joint3": "3"}],
    [{"Area": "bad", "NumJoints": "invalid", "Order": "1", "Joint1": "1", "Joint2": "2", "Joint3": "3"}],
])
def test_invalid_area_chunks_are_rejected_without_truncating_or_dropping_other_areas(model, rows):
    from PySap2000.geometry._snapshot import ModelSnapshot
    model.rows["Connectivity - Area"] = rows + [{"Area": "good", "Joint1": "1", "Joint2": "2", "Joint3": "3"}]
    with ModelSnapshot(model) as snapshot:
        assert snapshot.connectivity("area") == {"good": ("1", "2", "3")}
        assert any(issue.kind == "area" and issue.name == "bad" and issue.skipped for issue in snapshot.issues)


def test_explicit_unassigned_area_property_is_preserved_as_valid_reference(model):
    model.rows["Area Section Assignments"][0]["Section"] = "None"
    scene = extract_scene(model)
    assert scene.metadata.complete, scene.metadata.issues
    assert scene.areas[0].section_name == "None"


@pytest.mark.parametrize("kind, field", [("Area", "Section"), ("Frame", "AnalSect"), ("Cable", "CableSect")])
def test_missing_section_rows_are_still_reported(model, kind, field):
    model.rows[kind + " Section Assignments"] = []
    scene = extract_scene(model)
    assert not scene.metadata.complete
    assert any(issue.kind == kind.lower() and issue.reason == "missing section assignment" for issue in scene.metadata.issues)
