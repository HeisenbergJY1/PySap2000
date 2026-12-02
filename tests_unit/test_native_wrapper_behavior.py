"""Behavioral tests use strict signatures and real COM return layouts."""

import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.smoke
from PySap2000 import file as model_file
from PySap2000.edit import edit_frame
from PySap2000.loads import cable_load
from PySap2000.results import setup, misc_results
from PySap2000.database_tables import DatabaseTables

CONTRACTS = json.loads(
    (Path(__file__).parent / "fixtures/sap2000_26_contracts.json").read_text(
        encoding="utf-8"
    )
)["interfaces"]


def native_model(path, response=0):
    params = []
    for item in CONTRACTS[path]:
        if "in" not in item["flags"]:
            continue
        default = (
            None
            if "optional" in item["flags"] or "out" in item["flags"]
            else inspect.Parameter.empty
        )
        params.append(
            inspect.Parameter(
                item["name"], inspect.Parameter.POSITIONAL_OR_KEYWORD, default=default
            )
        )
    signature = inspect.Signature(params)
    calls = []

    def method(*args, **kwargs):
        signature.bind(*args, **kwargs)
        calls.append((args, kwargs))
        return response

    root = SimpleNamespace()
    branch = root
    for part in path.split(".")[:-1]:
        child = SimpleNamespace()
        setattr(branch, part, child)
        branch = child
    setattr(branch, path.split(".")[-1], method)
    return root, calls


@pytest.mark.parametrize(
    "name,args,native,expected",
    [
        ("new_blank", (), "NewBlank", ()),
        ("new_beam", (2, 5.0), "NewBeam", (2, 5.0, True, "Default")),
        (
            "new_2d_frame",
            (0, 2, 3.0, 4, 5.0),
            "New2DFrame",
            (0, 2, 3.0, 4, 5.0, True, "Default", "Default", "Default"),
        ),
        ("new_wall", (2, 3, 6.0, 9.0), "NewWall", (2, 3.0, 3, 3.0, True, "Default")),
    ],
)
def test_templates_initialize_units_separately(name, args, native, expected):
    model, calls = native_model("File." + native)
    initialized = []
    model.InitializeNewModel = lambda unit: initialized.append(unit) or 0
    assert getattr(model_file, name)(model, *args) == 0
    assert initialized == [6]
    assert calls == [(expected, {})]


def test_template_initialization_failure_stops_creation():
    model, calls = native_model("File.NewBeam")
    model.InitializeNewModel = lambda unit: 7
    assert model_file.new_beam(model, 2, 5.0) == 7
    assert calls == []


@pytest.mark.parametrize("operation", ["extend", "trim"])
def test_frame_end_choice_is_expanded_to_two_native_flags(operation):
    model, calls = native_model("EditFrame." + operation.title())
    assert getattr(edit_frame, operation + "_frame")(model, "F1", False, "F2") == 0
    assert calls == [(("F1", False, True, "F2"), {})]


def test_divide_frame_reads_returned_name_array():
    model, _ = native_model("EditFrame.DivideAtDistance", (["F1-1", "F1-2"], 0))
    assert edit_frame.divide_frame_at_distance(model, "F1", 2.0) == ("F1-1", "F1-2")


@pytest.mark.parametrize("kind,value", [("temperature", 12.5), ("strain", 0.002)])
def test_cable_load_arrays_have_no_type_column(kind, value):
    method = "GetLoad" + kind.title()
    model, _ = native_model(
        "CableObj." + method, (1, ["C1"], ["DEAD"], [value], [""], 0)
    )
    rows = getattr(cable_load, "get_cable_load_" + kind)(model, "C1")
    assert len(rows) == 1
    assert rows[0].value == value
    assert rows[0].load_pattern == "DEAD"
    assert rows[0].pattern_name == ""


def test_cable_deformation_normalizes_inout_return_to_status():
    model, calls = native_model("CableObj.SetLoadDeformation", (0.01, 0))
    assert cable_load.set_cable_load_deformation(model, "C1", "DEAD", 0.01) == 0
    assert calls == [(("C1", "DEAD", 0.01, 0), {})]


def test_result_setup_supplies_complete_native_options():
    model, calls = native_model("Results.Setup.SetOptionBucklingMode")
    assert setup.set_option_buckling_mode(model, 2) == 0
    assert calls == [((2, 2, False), {})]
    model, calls = native_model("Results.Setup.SetOptionSteadyState")
    assert setup.set_option_steady_state(model, 1) == 0
    assert calls == [((1, 1), {})]


def test_step_label_is_scalar_inout_not_a_table():
    model, calls = native_model("Results.StepLabel", ("Step 3", 0))
    rows = misc_results.get_step_label(model, "STAGED", 3.0)
    assert len(rows) == 1
    assert (rows[0].load_case, rows[0].step_num, rows[0].label) == (
        "STAGED",
        3.0,
        "Step 3",
    )
    assert calls == [(("STAGED", 3.0, ""), {})]


def test_table_options_preserve_full_output_contract():
    values = (0.0, 1.0, 2.0, True, 1, 4, False, 2, 3, 1, 2, 1, 2, 1, 1, 1, 2, 1)
    model, _ = native_model(
        "DatabaseTables.GetTableOutputOptionsForDisplay", (*values, 0)
    )
    options, code = DatabaseTables.get_table_output_options(model)
    assert code == 0 and len(options) == 18
    assert options["base_reaction_gy"] == 1.0
    assert options["end_mode"] == 4
    model, calls = native_model("DatabaseTables.SetTableOutputOptionsForDisplay")
    assert DatabaseTables.set_table_output_options(model, **options) == 0
    assert calls == [(values, {})]


def test_cable_results_use_line_force_api_and_preserve_output_selection():
    from PySap2000.results.cable_results import CableResults

    response = [
        1,
        ["C1"],
        [0.5],
        ["E1"],
        [0.5],
        ["DEAD"],
        [""],
        [0.0],
        [12.5],
        [0.0],
        [0.0],
        [0.0],
        [0.0],
        [0.0],
        0,
    ]
    model, calls = native_model("Results.FrameForce", response)
    model.GetPresentUnits = lambda: 6
    rows = CableResults(model).get_forces("C1")
    assert len(rows) == 1
    assert (rows[0].cable, rows[0].station, rows[0].load_case, rows[0].tension) == (
        "C1",
        0.5,
        "DEAD",
        12.5,
    )
    assert calls


def test_spectrum_file_passes_damping_not_prefix_count():
    from PySap2000.loading.functions.response_spectrum import set_func_rs_from_file

    # This native API is called Get/SetFromFile (no _1 suffix).
    calls = []

    def set_file(name, filename, lines, damping, value_type=2):
        calls.append((name, filename, lines, damping, value_type))
        return 0

    model = SimpleNamespace(
        Func=SimpleNamespace(FuncRS=SimpleNamespace(SetFromFile=set_file))
    )
    assert set_func_rs_from_file(model, "RS", "spectrum.txt", damping_ratio=0.04) == 0
    assert calls == [("RS", "spectrum.txt", 0, 0.04, 2)]


@pytest.mark.parametrize("strict", [False, True])
def test_extrusion_failure_reports_objects_already_created(strict, monkeypatch):
    from PySap2000 import config
    from PySap2000.edit.edit_general import extrude_point_to_frame_linear
    from PySap2000.exceptions import COMError

    monkeypatch.setattr(config, "strict_mode", strict)
    model, _ = native_model("EditGeneral.ExtrudePointToFrameLinear", (["F1", "F2"], 1))
    with pytest.raises(COMError) as raised:
        extrude_point_to_frame_linear(model, 2, 0, 0, 1, names=["A"])
    assert raised.value.details["return_code"] == 1
    assert raised.value.details["created_names"] == ["F1", "F2"]
