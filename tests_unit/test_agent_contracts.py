"""Public contracts for an MCP host; no COM server or transport required."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PySap2000 import Application, COMError, config
from PySap2000.section import FrameSection
from PySap2000.statistics import CableUsage, SteelUsage
from PySap2000.structure_core import Area, Frame, Material, Point


def app_for(*replies):
    app = object.__new__(Application)
    app._in_modification = False
    app._model = SimpleNamespace(
        View=SimpleNamespace(RefreshView=lambda *args: 0),
        PointObj=SimpleNamespace(
            GetNameList=lambda *args: (1, ["old"], 0), AddCartesian=Mock(side_effect=replies)
        ),
    )
    return app


def test_single_result_uses_actual_name_and_legacy_api_remains_integer():
    app = app_for(("actual", 0), ("auto", 0))
    point = Point(no="requested")
    result = app.create_object_result(point)
    data = json.loads(json.dumps(result.to_dict()))
    assert data["success"] and data["status"] == "created"
    assert data["requested_name"] == "requested" and data["actual_name"] == point.no == "actual"
    assert data["operation"] == "PointObj.AddCartesian" and data["native_return_code"] == 0
    assert data["return_code"] == 0 and data["write_completed"]
    assert type(app.create_object(Point())) is int
    skipped = app.create_object_result(Point(no="old"))
    assert skipped.status == "skipped" and not skipped.write_completed
    assert skipped.native_return_code is None and skipped.actual_name is None
    assert app.model.PointObj.AddCartesian.call_count == 2


def test_native_array_echo_and_generated_name():
    app = app_for()
    app.model.AreaObj = SimpleNamespace(AddByPoint=lambda *args: (["p1", "p2", "p3"], "A97", 0))
    result = app.create_object_result(Area(points=["p1", "p2", "p3"]))
    assert result.requested_name is None and result.actual_name == "A97"
    assert result.operation == "AreaObj.AddByPoint"


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("reply,native", [(("junk", 7), 7), (("", -1), -1), ((), None)])
def test_failed_item_metadata_survives_strict_and_normal_calls(strict, reply, native, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", strict)
    app = app_for(("P91", 0), reply)
    points = [Point(no="first"), Point(no="second"), Point(no="unattempted")]
    if strict:
        with pytest.raises(COMError) as error:
            app.create_objects(points)
        result = error.value.batch_result
        assert result.items[1] == error.value.creation_result
        assert error.value.details["operation"] == "PointObj.AddCartesian"
    else:
        result = app.create_objects(points)
    data = json.loads(json.dumps(result.to_dict()))
    assert data["partial_success"] and data["failed_indices"] == [1]
    assert data["attempted"] == 2 and not data["success"]
    assert data["items"][0]["actual_name"] == "P91"
    item = data["items"][1]
    assert item["requested_name"] == points[1].no == "second"
    assert item["actual_name"] is None and not item["success"] and item["message"]
    assert item["native_return_code"] == native and item["operation"] == "PointObj.AddCartesian"
    assert item["return_code"] != 0


def test_preflight_failure_is_not_the_write_and_code_zero_still_can_be_invalid():
    app = app_for()
    app.model.PointObj.GetNameList = lambda *args: (2, ["one"], 0)
    with pytest.raises(COMError) as error:
        app.create_object_result(Point(no="A"))
    failure = error.value.creation_result
    assert failure.operation == "PointObj.GetNameList" and failure.native_return_code == 0
    assert not failure.success and not failure.write_completed and failure.return_code != 0
    app.model.PointObj.AddCartesian.assert_not_called()


def test_partial_material_write_retains_exact_failing_step():
    app = app_for()
    app.model.PropMaterial = SimpleNamespace(SetMaterial=lambda *a: 0, SetMPIsotropic=lambda *a: 5)
    outcome = app.create_objects([Material(name="M", e=200.0, u=0.3, a=0.01)])
    assert not outcome.success and outcome.partial_success
    row = outcome.items[0]
    assert row.operation == "PropMaterial.SetMPIsotropic" and row.native_return_code == 5
    assert row.completed_steps == ("PropMaterial.SetMaterial",) and row.write_completed


def test_aborted_input_stream_does_not_report_overall_success():
    def source():
        yield Point()
        raise RuntimeError("interrupted")

    with pytest.raises(RuntimeError) as error:
        app_for(("P", 0)).create_objects(source())
    batch = error.value.batch_result
    assert batch.interrupted and batch.partial_success and not batch.success and batch.return_code != 0
    assert batch.created == 1 and batch.failed == 0


def test_basic_section_skips_density_even_for_nonprismatic_material_lookup():
    prop = SimpleNamespace(
        GetTypeOAPI=lambda name: (14 if name == "NP" else 8, 0),
        GetRectangle=lambda name: ("", "MAT", 0.1, 0.2, 0, "", "", 0),
        GetNonPrismatic=lambda *a: (1, ["S"], ["T"], [1.0], [1], [3], [3], 0, "", "", 0),
        GetSectProps=Mock(return_value=(0.02,) + (0.0,) * 11 + (0,)),
        GetNameList=lambda *args: (2, ["S", "NP"], 0),
    )
    model = SimpleNamespace(PropFrame=prop)
    basic = FrameSection.get_basic(model, "NP")
    assert basic.material == "MAT" and basic.weight_per_meter is None
    prop.GetSectProps.assert_called_once_with("NP")
    # A tapered section has no single representative mass per metre.
    assert FrameSection.get_by_name(model, "NP").weight_per_meter is None
    assert all(s.weight_per_meter is None for s in FrameSection.get_all(model, calculate_weight=False))


def test_contracts_are_explicit_and_unknown_calls_are_not_read_only():
    from PySap2000 import get_operation_contract

    for read in (Frame.get_basic, FrameSection.get_basic, FrameSection.get_name_list):
        contract = get_operation_contract(read)
        assert contract.read_only and not contract.calculations
    for compute in (
        SteelUsage.calculate,
        CableUsage.calculate,
        Frame.calculate_weights_batch,
        FrameSection.get_by_name,
        Frame.get_by_name,
    ):
        contract = get_operation_contract(compute)
        assert contract.read_only and contract.calculations
    for write in (Application.create_object, Application.create_objects, app_for().create_object_result):
        assert not get_operation_contract(write).read_only
    assert get_operation_contract(lambda: None) is None


def test_basic_object_reads_do_not_need_optional_com_apis():
    from PySap2000 import get_operation_contract
    from PySap2000.structure_core import Cable, Link

    model = SimpleNamespace(
        PointObj=SimpleNamespace(GetCoordCartesian=lambda *a: (1.0, 2.0, 3.0, 0)),
        AreaObj=SimpleNamespace(
            GetPoints=lambda *a: (3, ["a", "b", "c"], 0), GetProperty=lambda *a: ("SLAB", 0)
        ),
        CableObj=SimpleNamespace(GetPoints=lambda *a: ("a", "b", 0), GetProperty=lambda *a: ("C", 0)),
        LinkObj=SimpleNamespace(GetPoints=lambda *a: ("a", "", 0), GetProperty=lambda *a: ("LIN", 0)),
    )
    assert Point.get_basic(model, "a").z == 3.0
    assert Area.get_basic(model, "A").points == ["a", "b", "c"]
    assert Cable.get_basic(model, "C").length is None
    assert Link.get_basic(model, "L").is_single_joint
    for cls in (Point, Area, Cable, Link):
        assert get_operation_contract(cls.get_basic).read_only
        assert not get_operation_contract(cls.get_basic).calculations


def test_native_exception_keeps_operation_but_does_not_invent_status():
    app = app_for(RuntimeError("offline"))
    with pytest.raises(RuntimeError) as error:
        app.create_object_result(Point(no="A"))
    result = error.value.creation_result
    assert result.operation == "PointObj.AddCartesian" and result.native_return_code is None
    assert not result.success and not result.completed_steps


def test_partial_status_on_success_without_identity():
    app = app_for(("", 0))
    with pytest.raises(COMError) as error:
        app.create_objects([Point(no="A")])
    item = error.value.creation_result
    assert item.native_return_code == 0 and item.return_code != 0
    assert item.actual_name is None and item.completed_steps == ("PointObj.AddCartesian",)
    assert error.value.batch_result.partial_success


def test_input_failure_before_first_item_still_has_a_batch_result():
    def source():
        raise RuntimeError("before first item")
        yield

    with pytest.raises(RuntimeError) as error:
        app_for().create_objects(source())
    result = error.value.batch_result
    assert result.interrupted and not result.success and not result.partial_success
    assert not result.attempted and result.return_code != 0
