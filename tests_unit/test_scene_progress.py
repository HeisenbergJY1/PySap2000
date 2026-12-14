"""Optional progress callbacks never change scene extraction/import semantics."""
from types import SimpleNamespace

import pytest

from PySap2000.visualization import extract_scene
from PySap2000.visualization.rhino.scene_builder import RhinoSceneBuilder
from PySap2000.visualization.rhino.scene_geometry import prepare_scene
from test_rhino_scene import FakeHost, scene
from test_scene_snapshot import model


def test_progress_is_throttled_but_keeps_stage_start_end_and_unknown_counts(monkeypatch):
    from PySap2000.utils import progress as module
    now, events = [0.0], []
    monkeypatch.setattr(module, 'perf_counter', lambda: now[0])
    progress = module.ProgressReporter(lambda *args: events.append(args))
    progress('Reading model')
    for i in range(1001):
        progress('Reading frames', i, 1000)
    assert events == [('Reading model', None, None), ('Reading frames', 0, 1000), ('Reading frames', 1000, 1000)]
    progress('Writing objects', 0, 10)
    now[0] = 1.1
    progress('Writing objects', 1, 10)
    assert events[-1] == ('Writing objects', 1, 10)


def test_counted_iteration_reports_after_work_including_empty_stages():
    from PySap2000.utils.progress import ProgressReporter
    events = []
    progress = ProgressReporter(lambda *args: events.append(args))
    handled = []
    for item in progress.items('Writing', ['a', 'b']):
        handled.append(item)
        assert not any(stage == 'Writing' and count == 2 for stage, count, total in events)
    assert handled == ['a', 'b']
    assert events[0] == ('Writing', 0, 2) and events[-1] == ('Writing', 2, 2)
    assert list(progress.items('Empty', [])) == []
    assert events[-1] == ('Empty', 0, 0)


def test_callback_failure_does_not_change_import_or_cleanup():
    def broken(*args):
        raise RuntimeError('panel closed')
    host = FakeHost()
    result = RhinoSceneBuilder(_host=host).build_scene(scene(), progress=broken)
    assert result == RhinoSceneBuilder(_host=FakeHost()).build_scene(scene())
    assert result['guids'] and host.edits == 0


def test_real_geometry_preparation_and_writes_report_accurate_counts():
    events, host = [], FakeHost()
    baseline = prepare_scene(scene())
    prepared = prepare_scene(scene(), progress=lambda *args: events.append(args))
    assert prepared == baseline
    assert ('Preparing member geometry', 0, 2) in events
    assert ('Preparing member geometry', 2, 2) in events
    result = RhinoSceneBuilder(_host=host).build_scene(scene(), progress=lambda *args: events.append(args))
    expected = RhinoSceneBuilder(_host=FakeHost()).build_scene(scene())
    assert result == expected
    assert ('Writing Rhino geometry', 0, result['stats']['total']) in events
    assert ('Writing Rhino geometry', result['stats']['total'], result['stats']['total']) in events
    assert events[-1][0] == 'Refreshing Rhino views'
    assert host.edits == 0


def test_extraction_reports_actual_read_stages_and_preserves_snapshot(model):
    events = []
    result = extract_scene(model, kinds={'frame', 'cable'}, progress=lambda *args: events.append(args))
    assert len(result.frames) == 4 and len(result.nodes) == 3
    assert ('Reading SAP2000 frame geometry', 0, 2) in events
    assert ('Reading SAP2000 frame geometry', 2, 2) in events
    assert ('Reading SAP2000 cable geometry', 2, 2) in events
    assert ('Reading member groups and axes', 4, 4) in events
    assert model.calls['table', 'Joint Coordinates'] == 1
    assert model.calls['section', 'R'] == 1


@pytest.mark.parametrize('cancel', [False, True])
def test_live_import_reports_before_connect_and_forwards_one_callback(monkeypatch, cancel):
    from PySap2000 import application, visualization
    from PySap2000.visualization import rhino
    events, calls = [], []
    def notify(*args):
        events.append(args)
    class App:
        model = SimpleNamespace(GetModelFilepath=lambda: 'C:/models', GetModelFilename=lambda full: 'C:/models/model.sdb')
        def __init__(self):
            assert events[0][0] == 'Connecting to SAP2000'
            calls.append('connect')
        def __enter__(self):
            return self
        def __exit__(self, *args):
            calls.append('disconnect')
    def extract(model, *, kinds, progress):
        progress('Read test geometry', 2, 2)
        calls.append('extract')
        return scene()
    def write(value, *, progress, **options):
        assert calls[-1] == 'disconnect'
        progress('Write test geometry', 2, 2)
        calls.append('write')
        return 'result'
    monkeypatch.setattr(application, 'Application', App)
    monkeypatch.setattr(visualization, 'extract_scene', extract)
    monkeypatch.setattr(rhino, 'import_scene', write)
    result = rhino.import_current_sap_scene(progress=notify, configure=lambda source: None if cancel else (rhino.DisplayOptions(), None))
    if cancel:
        assert result is None and calls == ['connect', 'disconnect']
    else:
        assert result == 'result' and calls == ['connect', 'extract', 'disconnect', 'write']
        assert ('Read test geometry', 2, 2) in events
        assert ('Write test geometry', 2, 2) in events


def test_extraction_callback_errors_preserve_geometry_and_restore_units(model):
    baseline = extract_scene(model, kinds={'frame', 'cable'})
    units = model.units
    def broken(*args):
        raise RuntimeError('closed output')
    result = extract_scene(model, kinds={'frame', 'cable'}, progress=broken)
    assert result == baseline
    assert model.units == units


def test_failed_objects_and_stale_cleanup_complete_real_counts():
    events, host = [], FakeHost()
    builder = RhinoSceneBuilder(_host=host)
    builder.build_scene(scene())
    original = dict(host.objects)
    host.fail = {('frame', '1')}
    result = builder.build_scene(scene(), progress=lambda *event: events.append(event))
    assert result['stats']['failed'] == 1
    assert host.edits == 0
    assert ('Writing Rhino geometry', result['stats']['total'], result['stats']['total']) in events
    assert all(guid in host.objects for guid, record in original.items() if record[1] == ('frame', '1'))
    from dataclasses import replace
    events.clear()
    host.fail.clear()
    empty = replace(scene(), frames=(), areas=(), restraints=())
    builder.build_scene(empty, progress=lambda *event: events.append(event))
    cleanup = [event for event in events if event[0] == 'Removing stale imported objects']
    assert cleanup[0][1] == 0 and cleanup[-1][1] == cleanup[-1][2] > 0
    assert host.edits == 0
