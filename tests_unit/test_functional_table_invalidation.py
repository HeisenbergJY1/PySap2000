"""Functional mutations must expire scoped table metadata before native writes."""

from types import SimpleNamespace

import pytest

from PySap2000.analyze import analyze
from PySap2000.area.auto_mesh import set_area_auto_mesh
from PySap2000.cable.property import set_cable_section
from PySap2000.config import config
from PySap2000.constraints.constraints import set_diaphragm
from PySap2000.database_tables import DatabaseTables, TableData
from PySap2000.design.chinese_2018 import set_chinese_2018_preference
from PySap2000.design.steel import start_steel_design
from PySap2000.edit.edit_general import move_selected
from PySap2000.exceptions import PySap2000Error
from PySap2000.frame.property import get_frame_section, set_frame_section
from PySap2000.frame.selection import select_frames
from PySap2000.global_parameters.model_settings import ModelSettings
from PySap2000.global_parameters.project_info import ProjectInfo
from PySap2000.global_parameters.units import Units, UnitSystem
from PySap2000.group.group import Group
from PySap2000.link.property import set_link_property
from PySap2000.loading.functions.func_common import convert_func_to_user
from PySap2000.loading.load_combination import add_combo
from PySap2000.loading.load_case import LoadCaseLoad, set_static_nonlinear_loads, set_buckling_loads
from PySap2000.loading.load_pattern import LoadPattern
from PySap2000.loads.area_load import delete_area_load_uniform
from PySap2000.loads.cable_load import delete_cable_load_temperature
from PySap2000.loads.frame_load import delete_frame_load_point
from PySap2000.loads.link_load import delete_link_load_gravity
from PySap2000.loads.point_load import delete_point_load_force, set_point_load_force
from PySap2000.named_assigns.frame_modifier import NamedFrameModifier
from PySap2000.point.constraint import delete_point_constraint, set_point_constraint
from PySap2000.point.support import get_point_restraint, set_point_restraint
from PySap2000.selection.select import select_all


class Catalog:
    def __init__(self):
        self.keys = ["Existing", "Removed"]
        self.calls = 0

    def GetAvailableTables(self, *args):
        self.calls += 1
        return len(self.keys), self.keys[:], self.keys[:], [1] * len(self.keys), 0


def bind(model, path, operation):
    owner = model
    parts = path.split(".")
    for name in parts[:-1]:
        if not hasattr(owner, name):
            setattr(owner, name, SimpleNamespace())
        owner = getattr(owner, name)
    setattr(owner, parts[-1], operation)


# Explicit public call sites cover each owned package and indirect/deferred writes.
WRITES = [
    pytest.param("PointObj.SetRestraint", lambda m: set_point_restraint(m, "1", (True,) * 6), id="point-restraint"),
    pytest.param("PointObj.SetConstraint", lambda m: set_point_constraint(m, "1", "D1"), id="point-constraint"),
    pytest.param("PointObj.DeleteConstraint", lambda m: delete_point_constraint(m, "1"), id="delete-constraint"),
    pytest.param("FrameObj.SetSection", lambda m: set_frame_section(m, "1", "R"), id="frame-section"),
    pytest.param("FrameObj.SetSelected", lambda m: select_frames(m, ["1", "2"]), id="deferred-frame-selection"),
    pytest.param("AreaObj.SetAutoMesh", lambda m: set_area_auto_mesh(m, "1", 0), id="area-mesh"),
    pytest.param("CableObj.SetProperty", lambda m: set_cable_section(m, "1", "C"), id="cable-section"),
    pytest.param("LinkObj.SetProperty", lambda m: set_link_property(m, "1", "L"), id="link-property"),
    pytest.param("PointObj.SetLoadForce", lambda m: set_point_load_force(m, "1", "Dead", (0,) * 6), id="point-load"),
    pytest.param("PointObj.DeleteLoadForce", lambda m: delete_point_load_force(m, "1", "Dead"), id="delete-point-load"),
    pytest.param("FrameObj.DeleteLoadPoint", lambda m: delete_frame_load_point(m, "1", "Dead"), id="frame-load"),
    pytest.param("AreaObj.DeleteLoadUniform", lambda m: delete_area_load_uniform(m, "1", "Dead"), id="area-load"),
    pytest.param("CableObj.DeleteLoadTemperature", lambda m: delete_cable_load_temperature(m, "1", "Dead"), id="cable-load"),
    pytest.param("LinkObj.DeleteLoadGravity", lambda m: delete_link_load_gravity(m, "1", "Dead"), id="link-load"),
    pytest.param("LoadCases.StaticNonlinear.SetLoads", lambda m: set_static_nonlinear_loads(m, "Case", [LoadCaseLoad(load_name="Dead")]), id="aliased-nonlinear-loads"),
    pytest.param("LoadCases.Buckling.SetLoads", lambda m: set_buckling_loads(m, "Case", [LoadCaseLoad(load_name="Dead")]), id="aliased-buckling-loads"),
    pytest.param("LoadPatterns.SetSelfWTMultiplier", lambda m: LoadPattern("Dead").set_self_weight_multiplier(m, 1.0), id="load-pattern"),
    pytest.param("RespCombo.Add", lambda m: add_combo(m, "Combo"), id="load-combination"),
    pytest.param("Func.ConvertToUser", lambda m: convert_func_to_user(m, "F"), id="function-conversion"),
    pytest.param("ConstraintDef.SetDiaphragm", lambda m: set_diaphragm(m, "D1"), id="constraint-definition"),
    pytest.param("NamedAssign.ModifierFrame.SetModifiers", lambda m: NamedFrameModifier(name="M")._create(m), id="named-assignment"),
    pytest.param("DesignSteel.StartDesign", start_steel_design, id="design-start"),
    pytest.param("DesignSteel.Chinese_2018.SetPreference", lambda m: set_chinese_2018_preference(m, 2, 1.0), id="indirect-design-api"),
    pytest.param("EditGeneral.Move", lambda m: move_selected(m, 1.0, 0.0, 0.0), id="edit"),
    pytest.param("SelectObj.All", select_all, id="selection"),
    pytest.param("GroupDef.Clear", lambda m: Group(name="G").clear(m), id="group"),
    pytest.param("SetModelIsLocked", lambda m: ModelSettings.set_model_locked(m, False), id="model-settings"),
    pytest.param("SetPresentUnits", lambda m: Units.set_present_units(m, UnitSystem.KN_M_C), id="units"),
    pytest.param("SetProjectInfo", lambda m: ProjectInfo.set_item(m, "Company Name", "Company"), id="project-info"),
    pytest.param("Analyze.DeleteResults", lambda m: analyze.delete_results(m, "Dead"), id="analysis-results"),
    pytest.param("DatabaseTables.CancelTableEditing", DatabaseTables.cancel_table_editing, id="cancel-editing"),
    pytest.param("DatabaseTables.SetLoadPatternsSelectedForDisplay", lambda m: DatabaseTables.set_load_patterns_selected(m, ["Dead"]), id="display-patterns"),
    pytest.param("DatabaseTables.SetTableForEditingArray", lambda m: DatabaseTables.set_table_for_editing(m, TableData("T", 0, ["V"], 1, ["1"])), id="stage-table"),
    pytest.param("DatabaseTables.SetTableOutputOptionsForDisplay", DatabaseTables.set_table_output_options, id="display-options"),
]


@pytest.mark.parametrize("native_path,write", WRITES)
@pytest.mark.parametrize("outcome", ["success", "failure-code", "native-exception"])
def test_functional_write_expires_metadata_before_native_attempt(native_path, write, outcome, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", False)
    catalog = Catalog()
    model = SimpleNamespace(DatabaseTables=catalog)
    observations = []

    def native(*args, **kwargs):
        key = f"Added {len(observations) + 1}"
        catalog.keys = ["Existing", key]
        # A reentrant native callback reads metadata before returning/raising.
        # This also repopulates the cache between successive batch writes.
        observations.append((key, DatabaseTables.get_available_table_keys(model)))
        if outcome == "native-exception":
            raise RuntimeError("native write interrupted")
        return 7 if outcome == "failure-code" else 0

    bind(model, native_path, native)
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.resolve_table_key(model, "Removed") == "Removed"
        if outcome == "native-exception":
            with pytest.raises((RuntimeError, PySap2000Error)):
                write(model)
        else:
            write(model)
        assert observations, "the fixture must exercise the native mutation"
        for key, observed in observations:
            assert observed == ["Existing", key]
        assert DatabaseTables.resolve_table_key(model, observations[-1][0]) == observations[-1][0]
        assert DatabaseTables.resolve_table_key(model, "Removed") == ""


def test_functional_write_preserves_native_failure_and_strict_mode(monkeypatch):
    model = SimpleNamespace(DatabaseTables=Catalog(), PointObj=SimpleNamespace(SetRestraint=lambda *a: 7))
    monkeypatch.setattr(config, "strict_mode", False)
    with DatabaseTables.read_scope(model):
        DatabaseTables.get_available_tables(model)
        assert set_point_restraint(model, "1", (True,) * 6) == 7
        assert model.DatabaseTables.calls == 1
        DatabaseTables.get_available_tables(model)
        assert model.DatabaseTables.calls == 2
    monkeypatch.setattr(config, "strict_mode", True)
    with DatabaseTables.read_scope(model):
        DatabaseTables.get_available_tables(model)
        with pytest.raises(PySap2000Error):
            set_point_restraint(model, "1", (True,) * 6)
        DatabaseTables.get_available_tables(model)
        assert model.DatabaseTables.calls == 4


def test_project_info_deferred_writes_each_expire_repopulated_metadata():
    catalog = Catalog()
    model = SimpleNamespace(DatabaseTables=catalog)
    observations = []

    def native(*args):
        key = str(len(observations))
        catalog.keys = [key]
        observations.append(DatabaseTables.get_available_table_keys(model))
        return 0

    model.SetProjectInfo = model.SetUserComment = native
    info = ProjectInfo(company_name="C", project_name="P", custom_fields={"custom": "V"}, user_comment="comment")
    with DatabaseTables.read_scope(model):
        DatabaseTables.get_available_tables(model)
        assert info.save(model) == 0
    assert observations == [["0"], ["1"], ["2"], ["3"]]


def test_dynamic_database_selection_only_invalidates_before_setter():
    catalog = Catalog()
    model = SimpleNamespace(DatabaseTables=catalog)
    observations = []

    def getter(*args):
        assert DatabaseTables.get_available_table_keys(model) == ["Existing", "Removed"]
        return 0, [], 0

    def setter(*args):
        catalog.keys = ["Added"]
        observations.append(DatabaseTables.get_available_table_keys(model))
        return 0

    catalog.GetSectionCutsSelectedForDisplay = getter
    catalog.SetSectionCutsSelectedForDisplay = setter
    with DatabaseTables.read_scope(model):
        DatabaseTables.get_available_tables(model)
        assert DatabaseTables.set_section_cuts_selected(model, ["Cut"]) == 0
        assert observations == [["Added"]]
    assert catalog.calls == 2


def test_read_only_getters_and_rejected_inputs_keep_scope_metadata():
    catalog = Catalog()
    model = SimpleNamespace(DatabaseTables=catalog,
        PointObj=SimpleNamespace(GetRestraint=lambda *a: ((True,) * 6, 0)),
        FrameObj=SimpleNamespace(GetSection=lambda *a: ("R", "", 0)))
    with DatabaseTables.read_scope(model):
        DatabaseTables.get_available_tables(model)
        assert get_point_restraint(model, "1") == (True,) * 6
        assert get_frame_section(model, "1") == "R"
        assert DatabaseTables.set_load_cases_selected(model, [], selected=False) == -1
        DatabaseTables.get_available_tables(model)
        assert catalog.calls == 1


@pytest.mark.parametrize("native_path,write", [
    pytest.param("EditGeneral.Move", lambda m: move_selected(m, 1, 0, 0), id="geometry-edit"),
    pytest.param("GroupDef.ChangeName", lambda m: Group(name="G").change_name(m, "New"), id="group-rename"),
    pytest.param("LoadPatterns.Delete", lambda m: LoadPattern("Dead")._delete(m), id="load-pattern-delete"),
    pytest.param("RespCombo.Add", lambda m: add_combo(m, "New"), id="combination-add"),
])
@pytest.mark.parametrize("outcome", ["success", "failure-code", "native-exception"])
def test_entity_mutations_invalidate_creation_names_before_native_attempt(native_path, write, outcome, monkeypatch):
    from PySap2000._creation import creation_names, creation_scope

    monkeypatch.setattr(config, "strict_mode", False)
    names = ["Before"]
    observations = []
    model = SimpleNamespace(DatabaseTables=Catalog(),
        PointObj=SimpleNamespace(GetNameList=lambda *a: (len(names), names[:], 0)))

    def native(*args):
        names[:] = ["After"]
        observations.append(creation_names(model, "PointObj"))
        if outcome == "native-exception":
            raise RuntimeError("native entity mutation interrupted")
        return 7 if outcome == "failure-code" else 0

    bind(model, native_path, native)
    with creation_scope(model):
        assert creation_names(model, "PointObj") == {"Before"}
        if outcome == "native-exception":
            with pytest.raises((RuntimeError, PySap2000Error)):
                write(model)
        else:
            write(model)
        assert observations == [{"After"}]


def test_property_and_selection_writes_preserve_creation_name_snapshot():
    from PySap2000._creation import creation_names, creation_scope

    calls = []
    def get_names(*args):
        calls.append(True)
        return 1, ["1"], 0

    model = SimpleNamespace(DatabaseTables=Catalog(),
        FrameObj=SimpleNamespace(GetNameList=get_names, SetSection=lambda *a: 0, SetSelected=lambda *a: 0))
    with creation_scope(model):
        assert creation_names(model, "FrameObj") == {"1"}
        for _ in range(10):
            set_frame_section(model, "1", "R")
            select_frames(model, ["1"])
            assert creation_names(model, "FrameObj") == {"1"}
    assert len(calls) == 1
