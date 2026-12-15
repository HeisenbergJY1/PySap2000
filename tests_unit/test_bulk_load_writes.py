"""Exercise actual SDK setters/readers against counted SAP2000-style columns."""
from types import SimpleNamespace as NS

import pytest

from PySap2000 import COMError, bulk, config, get_operation_contract, loads


def columns(rows, size):
    return (len(rows), *(zip(*rows) if rows else [()] * size), 0)


def model(**methods):
    interface = NS(GetNameList=lambda *_: (3, ["01", "2", "3"], 0), **methods)
    return NS(PointObj=interface, FrameObj=interface, AreaObj=interface,
              LoadPatterns=NS(GetNameList=lambda *_: (2, ["D", "L"], 0)),
              GetModelIsLocked=lambda: False)


@pytest.mark.parametrize("method,operation,value,args,row", [
    ("set_point_load_forces", "Force", [1, 2, 3, 4, 5, 6], {},
     (0, "GLOBAL", 1, 2, 3, 4, 5, 6)),
    ("set_point_load_displacements", "Displ", [1, 2, 3, 4, 5, 6], {},
     (0, "GLOBAL", 1, 2, 3, 4, 5, 6)),
    ("set_frame_load_points", "Point", -10, dict(dist=.25),
     (1, "GLOBAL", 10, .25, 1., -10)),
    ("set_frame_load_points", "Point", -10, dict(dist=1., rel_dist=False),
     (1, "GLOBAL", 10, .25, 1., -10)),
    ("set_frame_load_distributed", "Distributed", (3., 0.), dict(dist1=.2, dist2=.8),
     (1, "GLOBAL", 10, .2, .8, .8, 3.2, 3., 0.)),
    ("set_frame_load_distributed", "Distributed", 2., dict(dist2=4., rel_dist=False),
     (1, "GLOBAL", 10, 0, 1., 0, 4., 2., 2.)),
    ("set_area_load_uniform", "Uniform", 4., {}, ("GLOBAL", 10, 4.)),
    ("set_area_load_surface_pressure", "SurfacePressure", -4., dict(face=-2, pattern_name="P"),
     (-2, -4., "P")),
    ("set_area_load_uniform_to_frame", "UniformToFrame", 5., dict(dist_type=1),
     ("GLOBAL", 10, 5., 1)),
])
def test_batch_verifies_exact_family_preserves_other_patterns_and_duplicates(method, operation, value, args, row):
    assign = getattr(bulk, method)
    assert not get_operation_contract(assign).read_only
    assert assign(object(), {}, "D", **args).attempted == 0
    old = ("01", "D", *row)
    other = ("01", "L", *row)
    for replace in (False, True):
        expected = [other, old] if replace else [other, old, old]
        replies = iter([[old, other], expected])
        calls = []

        def set_load(name, pattern, *params):
            calls.append((name, pattern, params[-1]))
            return 0

        m = model(**{"SetLoad" + operation: set_load,
                     "GetLoad" + operation: lambda *_: columns(next(replies), len(old))})
        result = assign(m, {"01": value}, "D", replace=replace, **args)
        assert result.success and result.completed_objects == ("01",)
        assert calls == [("01", "D", 0)]
        for mismatch in (expected[:-1], expected[1:], expected + [old]):
            replies = iter([[old, other], mismatch])
            with pytest.raises(COMError) as exc:
                assign(m, {"01": value}, "D", replace=replace, **args)
            assert exc.value.batch_result.verification_status == "mismatch"


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("failure", ["nonzero", "malformed", "exception", "readback_failed", "mismatch"])
def test_stops_at_first_failure_and_retains_progress(monkeypatch, strict, failure):
    monkeypatch.setattr(config, "strict_mode", strict)
    log = []

    def write(name, *_):
        log.append(name)
        if name == "2":
            if failure == "exception":
                raise OSError("RPC lost")
            return {"nonzero": 7, "malformed": None}.get(failure, 0)
        return 0

    def read(name, *_):
        if name not in log:
            return columns([], 5)
        if name == "2" and failure == "readback_failed":
            return (0, [], [], [], [], [], 8)
        value = 0 if name == "2" else 1e-13
        return columns([(name, "D", "Global", 10, value)], 5)

    with pytest.raises(COMError) as exc:
        bulk.set_area_load_uniform(model(SetLoadUniform=write, GetLoadUniform=read),
                                   dict.fromkeys(["01", 2, 3], 1e-13), "D")
    report = exc.value.batch_result
    assert report.completed_objects == ("01",) and log == ["01", "2"]
    assert report.failed_object == "2" and report.remaining_objects == ("3",)
    assert report.partial_success and not exc.value.details["retryable"]
    if failure in ("readback_failed", "mismatch"):
        assert report.verification_status == failure and exc.value.details["write_completed"]
    else:
        assert exc.value.details["native_return_code"] == (7 if failure == "nonzero" else None)


def test_bad_inputs_never_start_writing():
    m = model(SetLoadForce=lambda *_: pytest.fail("unexpected write"))
    for values in ({"01": [0]*6, 2: [0]*5}, {"01": [0]*6, 2: [float("inf")]*6},
                   {"01": [0]*6, "missing": [0]*6}, {"2": [0]*6, 2: [0]*6}):
        with pytest.raises(ValueError):
            bulk.set_point_load_forces(m, values, "D")
    with pytest.raises(ValueError):
        bulk.set_point_load_forces(m, {"01": [0]*6}, "missing")
    with pytest.raises(ValueError):
        bulk.set_point_load_forces(m, {"01": [0]*6}, "D", max_objects=0)
    with pytest.raises(ValueError):
        bulk.set_frame_load_points(m, {"01": 1.}, "D", dist=1.5)
    with pytest.raises(ValueError):
        bulk.set_frame_load_distributed(m, {"01": 1.}, "D", dist2=.2, dist1=.5)
    with pytest.raises(ValueError):
        bulk.set_frame_load_points(m, {"01": 1.}, "D", direction=7)
    with pytest.raises(ValueError):
        bulk.set_area_load_uniform(m, {"01": 1.}, "D", direction=1, csys="Global")
    m.GetModelIsLocked = lambda: True
    with pytest.raises(COMError) as exc:
        bulk.set_point_load_forces(m, {"01": [0]*6}, "D")
    assert exc.value.batch_result.attempted == 0


def test_failed_before_read_keeps_unattempted_tail():
    calls = []

    def read(name, *_):
        if name == "2":
            return (0, [], [], [], [], [], 9)
        return columns([(name, "D", "Global", 10, 1.)] if calls else [], 5)

    m = model(GetLoadUniform=read, SetLoadUniform=lambda n, *_: calls.append(n) or 0)
    with pytest.raises(COMError) as exc:
        bulk.set_area_load_uniform(m, {"01": 1., 2: 2., 3: 3.}, "D")
    assert calls == ["01"]
    report = exc.value.batch_result
    assert report.attempted == 1 and report.completed_objects == ("01",)
    assert report.remaining_objects == ("2", "3") and report.failed_object is None
    assert exc.value.details["side_effects_possible"]


@pytest.mark.parametrize("relative,rd,absolute", [(True, .1, .25), (False, .25, 1.)])
def test_frame_readback_rejects_correct_number_in_wrong_station_column(relative, rd, absolute):
    row = ("01", "D", 1, "Global", 10, rd, absolute, 5.)
    replies = iter([[], [row]])
    m = model(SetLoadPoint=lambda *_: 0, GetLoadPoint=lambda *_: columns(next(replies), len(row)))
    with pytest.raises(COMError) as exc:
        bulk.set_frame_load_points(m, {"01": 5.}, "D", dist=.25, rel_dist=relative)
    assert exc.value.batch_result.verification_status == "mismatch"


def test_single_verified_rejects_invalid_name_and_distributed_end_before_native_calls():
    with pytest.raises(ValueError):
        loads.set_point_load_force(object(), None, "D", [0] * 6, verify=True)
    with pytest.raises(TypeError):
        loads.set_area_load_uniform(object(), True, "D", 5, verify=True)
    with pytest.raises(TypeError):
        bulk.set_frame_load_distributed(object(), {"01": 1.}, "D", dist2=None)


def test_legacy_single_setter_only_verifies_on_request():
    calls = []
    m = model(SetLoadPoint=lambda *args: calls.append(args) or 0, GetLoadPoint=lambda *_: columns([], 8))
    assert loads.set_frame_load_point(m, "01", "D", 3) == 0
    with pytest.raises(COMError, match="does not match"):
        loads.set_frame_load_point(m, "01", "D", 3, verify=True)
    with pytest.raises(ValueError):
        loads.set_frame_load_point(m, "01", "D", 3, item_type=1, verify=True)
    assert len(calls) == 2
