"""Name snapshots must be local to one creation operation."""
from collections import Counter
from types import SimpleNamespace

import pytest

from PySap2000 import Application
from PySap2000.structure_core import Frame, Point


class Model:
    def __init__(self):
        self.calls = Counter()
        self.names = {"PointObj": {"P1", "P2"}, "FrameObj": set(), "PropFrame": {"S"}}
        self.View = SimpleNamespace(RefreshView=lambda *a: 0)
        for kind in self.names:
            setattr(self, kind, SimpleNamespace(GetNameList=self.names_reader(kind)))
        self.FrameObj.AddByPoint = self.add_frame
        self.PointObj.AddCartesian = self.add_point

    def names_reader(self, kind):
        def read(*args):
            self.calls[kind] += 1
            names = sorted(self.names[kind])
            return len(names), names, 0
        return read

    def add_frame(self, p1, p2, unused, section, name):
        self.calls["add_frame"] += 1
        assert p1 in self.names["PointObj"] and p2 in self.names["PointObj"]
        if name == "bad":
            return "", 7
        actual = name or f"auto{self.calls['add_frame']}"
        self.names["FrameObj"].add(actual)
        return actual, 0

    def add_point(self, x, y, z, unused, name, *args):
        self.calls["add_point"] += 1
        actual = name or "P3"
        self.names["PointObj"].add(actual)
        return actual, 0


def app_for(model):
    app = object.__new__(Application)
    app._model = model
    app._in_modification = False
    return app


def frame(name):
    return Frame(no=name, start_point="P1", end_point="P2", section="S")


def test_thousand_frames_share_three_name_reads():
    model = Model()
    result = app_for(model).create_objects(frame(str(i)) for i in range(1000))
    assert result.created == 1000
    assert model.calls == {"PointObj": 1, "FrameObj": 1, "PropFrame": 1, "add_frame": 1000}


def test_snapshot_remembers_actual_names_and_discards_between_batches():
    model = Model()
    app = app_for(model)
    assert app.create_objects([frame("F"), frame("F")]).skipped == 1
    model.names["FrameObj"].remove("F")  # external edit between operations
    assert app.create_objects([frame("F")]).created == 1
    assert model.calls["FrameObj"] == 2


def test_mixed_point_frame_batch_shares_updated_point_names():
    model = Model()
    frames = [frame("F1"), Point(x=1, y=2, z=3), Frame(no="F2", start_point="P2", end_point="P3", section="S")]
    assert app_for(model).create_objects(frames).created == 3
    assert frames[1].no == "P3"
    assert model.calls["PointObj"] == 1


def test_failed_creation_not_inserted_and_scope_cleans_up():
    model = Model()
    app = app_for(model)
    outcome = app.create_objects([frame("bad"), frame("bad")], stop_on_error=False)
    assert outcome.failed == 2 and model.calls["add_frame"] == 2
    app.create_object(frame("F"))
    assert model.calls["FrameObj"] == 3


def test_direct_frame_batch_also_shares_names():
    model = Model()
    created, failures = Frame.create_batch(model, [frame("F1"), frame("F2")])
    assert len(created) == 2 and failures == []
    assert model.calls["FrameObj"] == 1


def test_exception_discards_creation_snapshot_for_next_batch():
    model=Model()
    app=app_for(model)
    def broken(*args):
        raise RuntimeError("native failed")
    model.FrameObj.AddByPoint=broken
    with pytest.raises(RuntimeError): app.create_objects([frame("F1")])
    model.FrameObj.AddByPoint=model.add_frame
    assert app.create_objects([frame("F1")]).created==1
    assert model.calls["FrameObj"]==2


def test_different_model_batches_never_share_names():
    one,two=Model(),Model()
    two.names["FrameObj"].add("F")
    assert app_for(one).create_objects([frame("F")]).created==1
    assert app_for(two).create_objects([frame("F")]).skipped==1


def test_coordinate_area_creation_invalidates_joint_names():
    from PySap2000._creation import creation_scope, creation_names, created
    from PySap2000.structure_core import Area
    model=Model()
    with creation_scope(model):
        assert "P3" not in creation_names(model,"PointObj")
        model.names["PointObj"].add("P3")
        created(model,Area(no="A",x_coords=[0,1,0],y_coords=[0,0,1],z_coords=[0,0,0]))
        assert "P3" in creation_names(model,"PointObj")


def test_batch_summary_log_contains_counts_and_elapsed_time(caplog):
    import logging
    model=Model()
    with caplog.at_level(logging.INFO,logger="pysap2000.application"):
        app_for(model).create_objects([frame("F"),frame("F"),frame("bad")])
    summaries=[record for record in caplog.records if getattr(record,"event",None)=="batch_create_completed"]
    assert len(summaries)==1
    row=summaries[0]
    assert (row.created_count,row.skipped_count,row.failed_count)==(1,1,1)
    assert row.elapsed_seconds>=0 and row.operation=="create_objects"


def test_failed_write_refreshes_names_before_retry():
    model=Model()
    calls=[]
    def partial(p1,p2,unused,section,name):
        calls.append(name)
        model.names["FrameObj"].add(name)
        return "",7
    model.FrameObj.AddByPoint=partial
    result=app_for(model).create_objects([frame("partial"),frame("partial")],stop_on_error=False)
    assert (result.failed,result.skipped)==(1,1)
    assert calls==["partial"]


@pytest.mark.parametrize("first_response", [(0, [], 7), (2, ["F"], 0), (True, ["F"], 0)])
def test_failed_name_read_never_becomes_an_authoritative_empty_batch(first_response):
    model = Model()
    model.names["FrameObj"].add("F")
    calls = []
    def read(*args):
        calls.append(1)
        return first_response if len(calls) == 1 else (1, ["F"], 0)
    model.FrameObj.GetNameList = read
    from PySap2000.exceptions import COMError
    from PySap2000._creation import creation_scope
    app = app_for(model)
    with creation_scope(model):
        with pytest.raises(COMError):
            app.create_objects([frame("F"), frame("F")], stop_on_error=False)
        outcome = app.create_objects([frame("F")])
    assert (outcome.failed, outcome.skipped, outcome.created) == (0, 1, 0)
    assert len(calls) == 2
    assert model.calls["add_frame"] == 0


def test_copied_context_does_not_reuse_expired_creation_scope():
    from contextvars import copy_context
    from PySap2000._creation import creation_scope, creation_names
    model = Model()
    with creation_scope(model):
        assert creation_names(model, "FrameObj") == set()
        copied = copy_context()
    model.names["FrameObj"].add("F")
    assert copied.run(creation_names, model, "FrameObj") == {"F"}
    assert model.calls["FrameObj"] == 2


@pytest.mark.parametrize("operation", ["delete", "rename", "delete_failure", "delete_exception"])
def test_public_name_mutation_invalidates_active_creation_scope(operation):
    from PySap2000._creation import creation_scope, creation_names
    model = Model()
    model.names["FrameObj"].add("F")
    app = app_for(model)
    def delete(name):
        model.names["FrameObj"].discard(name)
        if operation == "delete_exception":
            raise RuntimeError("write failed after native edit")
        return 7 if operation == "delete_failure" else 0
    def rename(old, new):
        model.names["FrameObj"].remove(old)
        model.names["FrameObj"].add(new)
        return 0
    model.FrameObj.Delete, model.FrameObj.ChangeName = delete, rename
    with creation_scope(model):
        assert creation_names(model, "FrameObj") == {"F"}
        if operation == "rename":
            app.rename_object(frame("F"), "G")
        elif operation == "delete_exception":
            with pytest.raises(RuntimeError): app.delete_object(frame("F"))
        else:
            app.delete_object(frame("F"))
        assert creation_names(model, "FrameObj") == ({"G"} if operation == "rename" else set())
    assert model.calls["FrameObj"] == 2



def test_copied_context_does_not_retain_completed_creation_model():
    from contextvars import copy_context
    import gc
    import weakref
    from PySap2000._creation import creation_scope, creation_names
    model = Model()
    reference = weakref.ref(model)
    with creation_scope(model):
        creation_names(model, "FrameObj")
        copied = copy_context()
    del model
    gc.collect()
    assert reference() is None
    assert copied is not None


@pytest.mark.parametrize('raw', [('', -1), (), None, ('F', False)])
def test_native_failure_is_not_a_duplicate_and_forces_a_fresh_name_check(raw, monkeypatch):
    from PySap2000 import config
    monkeypatch.setattr(config, 'strict_mode', False)
    model = Model()
    def partial(*args):
        model.names['FrameObj'].add('F')
        return raw
    model.FrameObj.AddByPoint = partial
    result = app_for(model).create_objects([frame('F'), frame('F')], stop_on_error=False)
    assert [item.status for item in result.items] == ['failed', 'skipped']
    assert result.success is False and result.return_code != 0
    assert model.calls['FrameObj'] == 2


@pytest.mark.parametrize('raw', [('', 0), (None, 0), (0,), (42, 0)])
def test_success_without_actual_name_is_not_confirmed(raw):
    from PySap2000 import COMError
    model = Model()
    model.FrameObj.AddByPoint = lambda *args: raw
    with pytest.raises(COMError) as error:
        app_for(model).create_objects([frame('F')])
    assert error.value.details['write_completed'] is True
    assert error.value.details['operation'] == 'FrameObj.AddByPoint'
    assert not error.value.batch_result.success
    assert error.value.batch_result.return_code != 0
