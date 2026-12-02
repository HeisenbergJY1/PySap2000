from __future__ import annotations

import pytest as _pytest
_pytest.importorskip('examples.steel_design_tools', reason="Optional workstation example is not included in this checkout")


import sys
import types
from pathlib import Path

import pytest

from examples import steel_design_tools as tools


class FakeFrameObj:
    def __init__(self, model=None):
        self.model = model
        self.set_sections = []
        self.set_selected_calls = []

    def SetSection(self, frame_name, section_name, item_type):
        self.set_sections.append((frame_name, section_name, item_type))
        return 0

    def SetSelected(self, frame_name, selected, item_type):
        self.set_selected_calls.append((frame_name, selected, item_type))
        if self.model is not None:
            self.model.events.append(("set_selected", 2, str(frame_name), selected))
            self.model.set_selected_object(2, frame_name, selected)
        return 0


class FakeObjectSelection:
    def __init__(self, model, object_type):
        self.model = model
        self.object_type = object_type
        self.set_selected_calls = []

    def SetSelected(self, object_name, selected, item_type):
        self.set_selected_calls.append((object_name, selected, item_type))
        self.model.events.append(
            ("set_selected", self.object_type, str(object_name), selected)
        )
        self.model.set_selected_object(self.object_type, object_name, selected)
        return 0


class FakeSelectObj:
    def __init__(self, model, group_members=None, initial_selected=None):
        self.model = model
        self.group_members = group_members or {}
        self.selected = list(initial_selected or [])
        self.events = []

    def ClearSelection(self):
        self.events.append(("clear_selection",))
        self.model.events.append(("clear_selection",))
        self.selected = []
        return 0

    def GetSelected(self, *_args):
        return (
            len(self.selected),
            [obj_type for obj_type, _name in self.selected],
            [name for _obj_type, name in self.selected],
            0,
        )

    def Group(self, group_name, deselect):
        self.events.append(("group", group_name, deselect))
        self.model.events.append(("group", group_name, deselect))
        for obj_type, name in self.group_members.get(group_name, []):
            self.model.set_selected_object(obj_type, name, not deselect)
        return 0


class FakeAnalyze:
    def __init__(
        self,
        *,
        return_code=0,
        run_flags=None,
        status_sequences=None,
    ):
        self.run_count = 0
        self.return_code = return_code
        self.run_flags = run_flags or [("DEAD", True), ("MODAL", False)]
        self.status_sequences = status_sequences or [{"DEAD": 4, "MODAL": 1}]
        self.status_call_count = 0

    def GetRunCaseFlag(self, *_args):
        names = [name for name, _run in self.run_flags]
        runs = [run for _name, run in self.run_flags]
        return (len(self.run_flags), names, runs, 0)

    def GetCaseStatus(self, *_args):
        index = min(self.status_call_count, len(self.status_sequences) - 1)
        statuses = self.status_sequences[index]
        self.status_call_count += 1

        if isinstance(statuses, dict):
            items = [
                (name, statuses.get(name, 1))
                for name, _run in self.run_flags
            ]
        else:
            items = list(statuses)

        names = [name for name, _status in items]
        status_values = [status for _name, status in items]
        return (len(items), names, status_values, 0)

    def RunAnalysis(self):
        self.run_count += 1
        return self.return_code


class FakeDesignSteel:
    def __init__(self, start_return_code=0, results_available=True):
        self.start_count = 0
        self.start_return_code = start_return_code
        self.results_available = results_available
        self.set_group_calls = []

    def StartDesign(self):
        self.start_count += 1
        if self.start_return_code == 0:
            self.results_available = True
        return self.start_return_code

    def GetGroup(self, *_args):
        raise AssertionError("DesignSteel.GetGroup should not be used")

    def SetGroup(self, group_name, selected):
        raise AssertionError("DesignSteel.SetGroup should not be used")
        self.set_group_calls.append((group_name, selected))
        return 0


class FakeModel:
    def __init__(
        self,
        *,
        analysis_return_code=0,
        design_return_code=0,
        run_flags=None,
        status_sequences=None,
        steel_results_available=True,
        model_path="",
        filename="tower.sdb",
        group_members=None,
        initial_selected=None,
    ):
        self.events = []
        self.SelectObj = FakeSelectObj(
            self,
            group_members=group_members,
            initial_selected=initial_selected,
        )
        self.FrameObj = FakeFrameObj(self)
        self.PointObj = FakeObjectSelection(self, 1)
        self.CableObj = FakeObjectSelection(self, 3)
        self.TendonObj = FakeObjectSelection(self, 4)
        self.AreaObj = FakeObjectSelection(self, 5)
        self.SolidObj = FakeObjectSelection(self, 6)
        self.LinkObj = FakeObjectSelection(self, 7)
        self.Analyze = FakeAnalyze(
            return_code=analysis_return_code,
            run_flags=run_flags,
            status_sequences=status_sequences,
        )
        self.DesignSteel = FakeDesignSteel(
            design_return_code,
            results_available=steel_results_available,
        )
        self.locked_values = []
        self.model_path = str(model_path)
        self.filename = filename

    def SetModelIsLocked(self, locked):
        self.events.append(("set_locked", locked))
        self.locked_values.append(locked)
        return 0

    def GetModelFilepath(self):
        return self.model_path

    def GetModelFilename(self, include_path):
        if include_path and self.model_path:
            return str(Path(self.model_path) / self.filename)
        return self.filename

    def set_selected_object(self, obj_type, name, selected):
        item = (obj_type, str(name))
        self.SelectObj.selected = [
            existing
            for existing in self.SelectObj.selected
            if existing != item
        ]
        if selected:
            self.SelectObj.selected.append(item)


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def install_fake_sap_modules(monkeypatch, analysis_sections=None):
    analysis_sections = analysis_sections or {}
    steel_module = types.ModuleType("PySap2000.design.steel")

    def get_steel_design_section(model, frame):
        model.events.append(("get_design_section", frame))
        return f"DESIGN-{frame}"

    steel_module.get_steel_design_section = get_steel_design_section
    def start_steel_design_with_heartbeat(model, **_kwargs):
        model.events.append(("start_design", model.DesignSteel.start_count + 1))
        return model.DesignSteel.StartDesign()

    steel_module.start_steel_design_with_heartbeat = start_steel_design_with_heartbeat
    steel_module.get_steel_results_available = (
        lambda model: model.DesignSteel.results_available
    )

    frame_property_module = types.ModuleType("PySap2000.frame.property")
    frame_property_module.get_frame_section = (
        lambda model, frame: analysis_sections.get(frame, f"ANALYSIS-{frame}")
    )

    selection_module = types.ModuleType("PySap2000.selection")
    selection_module.clear_selection = lambda model: model.SelectObj.ClearSelection()
    selection_module.get_selected_raw = (
        lambda model: [
            (obj_type, name)
            for obj_type, name in model.SelectObj.selected
        ]
    )
    selection_module.select_by_group = (
        lambda model, group_name: model.SelectObj.Group(group_name, False)
    )

    class SelectObjectType:
        FRAME = 2

    selection_module.SelectObjectType = SelectObjectType
    selection_module.get_selected_by_type = (
        lambda model, object_type: [
            name
            for obj_type, name in model.SelectObj.selected
            if obj_type == int(object_type)
        ]
    )

    monkeypatch.setitem(sys.modules, "PySap2000", types.ModuleType("PySap2000"))
    monkeypatch.setitem(sys.modules, "PySap2000.design", types.ModuleType("PySap2000.design"))
    monkeypatch.setitem(sys.modules, "PySap2000.design.steel", steel_module)
    monkeypatch.setitem(sys.modules, "PySap2000.frame", types.ModuleType("PySap2000.frame"))
    monkeypatch.setitem(sys.modules, "PySap2000.frame.property", frame_property_module)
    monkeypatch.setitem(sys.modules, "PySap2000.selection", selection_module)


def test_replace_with_design_section_requires_group_names(monkeypatch):
    install_fake_sap_modules(monkeypatch)
    model = FakeModel()

    with pytest.raises(ValueError, match="group_names is required"):
        tools.replace_with_design_section(model)


def test_replace_with_design_section_no_longer_accepts_selected_only(monkeypatch):
    install_fake_sap_modules(monkeypatch)
    monkeypatch.setattr(
        tools,
        "get_frames_from_groups",
        lambda model, group_names: ["F1"],
    )
    model = FakeModel()

    with pytest.raises(TypeError):
        tools.replace_with_design_section(
            model,
            group_names=["GroupA"],
            selected_only=True,
        )


def test_replace_with_design_section_uses_group_frames_without_selection(monkeypatch):
    install_fake_sap_modules(monkeypatch)
    monkeypatch.setattr(
        tools,
        "get_frames_from_groups",
        lambda model, group_names: ["F1", "F2", "F1"],
    )
    model = FakeModel()

    replaced = tools.replace_with_design_section(
        model,
        group_names=["GroupA"],
    )

    assert replaced == {"F1": "DESIGN-F1", "F2": "DESIGN-F2"}
    assert model.FrameObj.set_sections == [
        ("F1", "DESIGN-F1", 0),
        ("F2", "DESIGN-F2", 0),
    ]


def test_run_design_waits_for_run_cases_to_finish(monkeypatch):
    install_fake_sap_modules(monkeypatch)
    monkeypatch.setattr(tools, "get_frames_from_groups", lambda *_args: ["F1"])
    clock = FakeClock()
    monkeypatch.setattr(tools, "time", clock, raising=False)
    monkeypatch.setattr(tools, "ANALYSIS_POLL_INTERVAL_SECONDS", 0.5, raising=False)
    model = FakeModel(
        run_flags=[("DEAD", True), ("MODAL", False)],
        status_sequences=[
            {"DEAD": 3, "MODAL": 1},
            {"DEAD": 4, "MODAL": 1},
        ],
        group_members={"GroupA": [(2, "F1")]},
    )

    tools.replace_with_design_section(
        model,
        group_names=["GroupA"],
        run_analysis=True,
        run_design=True,
    )

    assert model.Analyze.run_count == 1
    assert model.Analyze.status_call_count == 2
    assert model.DesignSteel.start_count == 1
    assert model.SelectObj.events == [
        ("clear_selection",),
        ("group", "GroupA", False),
        ("clear_selection",),
    ]
    assert model.DesignSteel.set_group_calls == []


def test_missing_design_results_are_bootstrapped_when_run_design_requested(monkeypatch):
    install_fake_sap_modules(monkeypatch)
    monkeypatch.setattr(tools, "get_frames_from_groups", lambda *_args: ["F1"])
    model = FakeModel(
        steel_results_available=False,
        run_flags=[("DEAD", True)],
        status_sequences=[
            {"DEAD": 4},
            {"DEAD": 4},
        ],
        group_members={"GroupA": [(2, "F1")]},
    )

    replaced = tools.replace_with_design_section(
        model,
        group_names=["GroupA"],
        run_analysis=True,
        run_design=True,
    )

    assert replaced == {"F1": "DESIGN-F1"}
    assert model.events.index(("start_design", 1)) < model.events.index(
        ("get_design_section", "F1")
    )
    assert model.Analyze.run_count == 2
    assert model.DesignSteel.start_count == 2
    assert model.FrameObj.set_sections == [("F1", "DESIGN-F1", 0)]


def test_run_design_restores_previous_selection(monkeypatch):
    install_fake_sap_modules(monkeypatch)
    monkeypatch.setattr(tools, "get_frames_from_groups", lambda *_args: ["F1"])
    model = FakeModel(
        group_members={"GroupA": [(2, "F1")]},
        initial_selected=[(2, "OriginalFrame"), (5, "OriginalArea")],
    )

    tools.replace_with_design_section(
        model,
        group_names=["GroupA"],
        run_analysis=True,
        run_design=True,
    )

    assert model.SelectObj.selected == [(2, "OriginalFrame"), (5, "OriginalArea")]
    assert model.events.index(("start_design", 1)) < model.events.index(
        ("set_selected", 2, "OriginalFrame", True)
    )
    assert model.AreaObj.set_selected_calls == [("OriginalArea", True, 0)]


def test_run_design_rejects_group_without_selected_frames(monkeypatch):
    install_fake_sap_modules(monkeypatch)
    monkeypatch.setattr(tools, "get_frames_from_groups", lambda *_args: ["F1"])
    model = FakeModel(group_members={"GroupA": [(5, "A1")]})

    with pytest.raises(RuntimeError, match="No frame objects were selected"):
        tools.replace_with_design_section(
            model,
            group_names=["GroupA"],
            run_analysis=True,
            run_design=True,
        )

    assert model.DesignSteel.start_count == 0


def test_run_design_times_out_when_run_cases_do_not_finish(monkeypatch, tmp_path):
    install_fake_sap_modules(monkeypatch)
    monkeypatch.setattr(tools, "get_frames_from_groups", lambda *_args: ["F1"])
    clock = FakeClock()
    monkeypatch.setattr(tools, "time", clock, raising=False)
    monkeypatch.setattr(tools, "ANALYSIS_WAIT_TIMEOUT_SECONDS", 1.0, raising=False)
    monkeypatch.setattr(tools, "ANALYSIS_POLL_INTERVAL_SECONDS", 0.5, raising=False)
    model = FakeModel(
        run_flags=[("DEAD", True)],
        status_sequences=[{"DEAD": 3}],
        model_path=tmp_path,
        group_members={"GroupA": [(2, "F1")]},
    )

    with pytest.raises(TimeoutError, match="Analysis did not finish") as exc_info:
        tools.replace_with_design_section(
            model,
            group_names=["GroupA"],
            run_analysis=True,
            run_design=True,
        )

    assert model.DesignSteel.start_count == 0
    assert "No SAP2000 analysis log found" in str(exc_info.value)


def test_run_design_reports_could_not_start_without_starting_design(monkeypatch):
    install_fake_sap_modules(monkeypatch)
    monkeypatch.setattr(tools, "get_frames_from_groups", lambda *_args: ["F1"])
    model = FakeModel(
        run_flags=[("DEAD", True)],
        status_sequences=[{"DEAD": 2}],
    )

    with pytest.raises(RuntimeError, match="could not start"):
        tools.replace_with_design_section(
            model,
            group_names=["GroupA"],
            run_analysis=True,
            run_design=True,
        )

    assert model.DesignSteel.start_count == 0


def test_analysis_timeout_includes_recent_log_tail(monkeypatch, tmp_path):
    install_fake_sap_modules(monkeypatch)
    monkeypatch.setattr(tools, "get_frames_from_groups", lambda *_args: ["F1"])
    clock = FakeClock()
    monkeypatch.setattr(tools, "time", clock, raising=False)
    monkeypatch.setattr(tools, "ANALYSIS_WAIT_TIMEOUT_SECONDS", 1.0, raising=False)
    monkeypatch.setattr(tools, "ANALYSIS_POLL_INTERVAL_SECONDS", 0.5, raising=False)
    log_path = tmp_path / "tower.LOG"
    log_path.write_text("first line\nanalysis incomplete\nlast line\n", encoding="utf-8")
    model = FakeModel(
        run_flags=[("DEAD", True)],
        status_sequences=[{"DEAD": 3}],
        model_path=tmp_path,
        filename="tower.sdb",
    )

    with pytest.raises(TimeoutError) as exc_info:
        tools.replace_with_design_section(
            model,
            group_names=["GroupA"],
            run_analysis=True,
            run_design=True,
        )

    message = str(exc_info.value)
    assert "tower.LOG" in message
    assert "analysis incomplete" in message
