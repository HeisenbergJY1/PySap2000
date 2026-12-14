"""Stop-on-first-failure batch edits. No test connects to SAP2000."""
import json
from types import SimpleNamespace

import pytest

from PySap2000 import bulk, config, get_operation_contract
from PySap2000.database_tables import DatabaseTables
from PySap2000.exceptions import COMError


@pytest.fixture
def model():
    log = []
    frames, points = {}, {}

    def names(kind, *values):
        log.append(kind)
        return len(values), values, 0

    def section(name, value, item_type=0, *_):
        assert item_type == 0
        log.append("set " + name)
        frames[name] = value
        return 0

    def restraint(name, flags, item_type=0):
        assert item_type == 0
        log.append("set " + name)
        points[name] = flags
        return flags, 0

    return SimpleNamespace(
        log=log, frames=frames, points=points,
        GetModelIsLocked=lambda: False,
        FrameObj=SimpleNamespace(
            GetNameList=lambda *_: names("frames", "F1", "F2", "F3"),
            SetSection=section,
            GetSection=lambda n: (log.append("get " + n) or frames[n], "", 0)),
        PropFrame=SimpleNamespace(GetNameList=lambda *_: names("sections", "S1", "S2")),
        PointObj=SimpleNamespace(
            GetNameList=lambda *_: names("points", "1", "2"),
            SetRestraint=restraint,
            GetRestraint=lambda n: (log.append("get " + n) or points[n], 0)),
    )


def test_verify_each_assignment_before_next_and_refresh_preflight_per_batch(model):
    first = bulk.set_frame_sections(model, {"F2": "S1", "F1": "S2"})
    assert first.success and first.attempted == 2 and not first.partial_success
    assert first.completed_objects == ("F2", "F1")
    assert json.loads(json.dumps(first.to_dict()))["completed_objects"] == ["F2", "F1"]
    assert model.log == ["frames", "sections", "set F2", "get F2", "set F1", "get F1"]
    model.PropFrame.GetNameList = lambda *_: (1, ["S1"], 0)
    with pytest.raises(ValueError, match="S2"):
        bulk.set_frame_sections(model, {"F2": "S2"})
    assert model.frames == {"F1": "S2", "F2": "S1"}
    result = bulk.set_point_restraints(model, {1: [True] * 6, "2": (False,) * 6})
    assert result.completed_objects == ("1", "2")
    assert model.log[-5:] == ["points", "set 1", "get 1", "set 2", "get 2"]
    for setter in (bulk.set_frame_sections, bulk.set_point_restraints):
        assert not get_operation_contract(setter).read_only
        assert setter(object(), {}).success


def test_preflight_rejects_all_invalid_objects_and_values_before_any_write(model):
    with pytest.raises(ValueError, match="missing"):
        bulk.set_frame_sections(model, {"F1": "S1", "missing": "S2"})
    with pytest.raises(ValueError, match="S3"):
        bulk.set_frame_sections(model, {"F1": "S1", "F2": "S3"})
    with pytest.raises(ValueError, match="max_objects"):
        bulk.set_frame_sections(model, {"F1": "S1", "F2": "S2"}, max_objects=1)
    with pytest.raises(TypeError):
        bulk.set_point_restraints(model, {"1": [True] * 6, "2": [1] * 6})
    with pytest.raises(ValueError):
        bulk.set_point_restraints(model, {"1": [True] * 6, "2": [False] * 5})
    with pytest.raises(ValueError, match="Duplicate"):
        bulk.set_point_restraints(model, {1: [True] * 6, "1": [False] * 6})
    assert model.points == model.frames == {}


@pytest.mark.parametrize("locked", [True, 0, None])
def test_lock_requires_valid_unlocked_evidence(model, locked):
    model.GetModelIsLocked = lambda: locked
    with pytest.raises(COMError) as exc:
        bulk.set_frame_sections(model, {"F1": "S1"})
    assert exc.value.batch_result.attempted == 0
    assert exc.value.batch_result.remaining_objects == ("F1",)
    assert not exc.value.batch_result.success and not model.frames
    assert exc.value.details["operation"] == "GetModelIsLocked"


def test_failed_name_read_preserves_details_and_never_enters_write(model):
    model.PropFrame.GetNameList = lambda *_: (0, [], 8)
    with pytest.raises(COMError) as exc:
        bulk.set_frame_sections(model, {"F1": "S1"})
    assert exc.value.details["native_return_code"] == 8
    assert exc.value.details["operation"] == "PropFrame.GetNameList"
    assert exc.value.batch_result.attempted == 0 and not model.frames


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("failure,code", [("status", 7), ("exception", None), ("malformed", None)])
def test_unknown_outcome_preserves_verified_prefix_and_stops(model, monkeypatch, strict, failure, code):
    monkeypatch.setattr(config, "strict_mode", strict)
    native = model.FrameObj.SetSection

    def set_section(name, *args):
        result = native(name, *args)
        if name == "F2":
            if failure == "exception":
                raise OSError("RPC interrupted")
            return code
        return result

    model.FrameObj.SetSection = set_section
    with pytest.raises(COMError) as error:
        bulk.set_frame_sections(model, {"F1": "S1", "F2": "S2", "F3": "S1"})
    details = error.value.details
    assert details["native_return_code"] == code
    assert details["write_completed"] == "unknown" and details["retryable"] is False
    assert details["side_effects_possible"] and details["completed_objects"] == ["F1"]
    report = error.value.batch_result
    assert report.partial_success and report.attempted == 2 and not report.success
    assert report.failed_object == "F2" and report.remaining_objects == ("F3",)
    assert report.to_dict()["verification_status"] == "not_verified"
    assert model.log == ["frames", "sections", "set F1", "get F1", "set F2"]


@pytest.mark.parametrize("failure", ["mismatch", "readback_failed"])
def test_unverified_restraint_never_retries_or_claims_verified_success(model, failure):
    model.PointObj.GetRestraint = lambda n: ([False] * 6, 8 if failure == "readback_failed" else 0)
    with pytest.raises(COMError) as exc:
        bulk.set_point_restraints(model, {1: [True] * 6, 2: [True] * 6})
    assert exc.value.batch_result.completed_objects == ()
    assert exc.value.batch_result.verification_status == failure
    assert exc.value.details["write_completed"] is True
    assert exc.value.details["retryable"] is False
    assert exc.value.details["expected"] == (True,) * 6
    if failure == "readback_failed":
        assert exc.value.details["readback_native_return_code"] == 8
        assert exc.value.__cause__.details["operation"] == "PointObj.GetRestraint"
    assert model.log == ["points", "set 1"]


def test_section_readback_requires_assigned_section_and_invalidates_active_tables(model):
    model.FrameObj.GetSection = lambda _: ("S1", "AUTO", 0)
    model.DatabaseTables = SimpleNamespace(
        GetAvailableTables=lambda *_: (1, [model.frames.get("F1", "old")], ["name"], [1], 0))
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.get_available_table_keys(model) == ["old"]
        with pytest.raises(COMError) as exc:
            bulk.set_frame_sections(model, {"F1": "S1"})
        assert exc.value.details["verification_status"] == "mismatch"
        assert DatabaseTables.get_available_table_keys(model) == ["S1"]
