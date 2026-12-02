# -*- coding: utf-8 -*-

from __future__ import annotations

import importlib.util
import math
from pathlib import Path

from PySap2000.visualization.rhino.group_frame_info import extract_group_frame_info


class _FakeGroup:
    def __init__(self, frame_names):
        self._frame_names = frame_names

    def get_frames(self, model):
        return list(self._frame_names)


class _FakeGroupApi:
    frame_names = []
    error = None

    @classmethod
    def get_by_name(cls, model, name):
        if cls.error is not None:
            raise cls.error
        assert name == "BeamGroup"
        return _FakeGroup(cls.frame_names)


class _FakeSection:
    def __init__(self, material):
        self.material = material


class _FakeFrameSectionApi:
    materials = {}

    @classmethod
    def get_by_name(cls, model, name):
        return _FakeSection(cls.materials[name])


class _FakeFrameObj:
    def __init__(self):
        self.points = {
            "10": ("P2", "P3", 0),
            "2": ("P1", "P2", 0),
            "A1": ("P3", "P4", 0),
        }

    def GetPoints(self, frame_name, *args):
        return self.points[frame_name]


class _FakePointObj:
    def __init__(self):
        self.coords = {
            "P1": (0.0, 0.0, 0.0, 0),
            "P2": (3.0, 4.0, 0.0, 0),
            "P3": (3.0, 4.0, 12.0, 0),
            "P4": (4.0, 4.0, 12.0, 0),
        }

    def GetCoordCartesian(self, point_name, *args):
        return self.coords[point_name]


class _FakeModel:
    def __init__(self):
        self.FrameObj = _FakeFrameObj()
        self.PointObj = _FakePointObj()


def _section_name(model, frame_name):
    return {
        "10": "S10",
        "2": "S2",
        "A1": "SA",
    }[frame_name]


def _material_overwrite(model, frame_name):
    return {"10": "OverrideSteel"}.get(frame_name, "")


def test_extract_group_frame_info_returns_parallel_lists_sorted_by_frame_name():
    _FakeGroupApi.frame_names = ["10", "2", "A1"]
    _FakeGroupApi.error = None
    _FakeFrameSectionApi.materials = {
        "S2": "Q355",
        "S10": "Q235",
        "SA": "C30",
    }

    result = extract_group_frame_info(
        _FakeModel(),
        "BeamGroup",
        group_cls=_FakeGroupApi,
        frame_section_cls=_FakeFrameSectionApi,
        get_frame_section_func=_section_name,
        get_frame_material_overwrite_func=_material_overwrite,
    )

    assert result["Frame_Num"] == ["2", "10", "A1"]
    assert result["Point_I"] == ["P1", "P2", "P3"]
    assert result["Point_J"] == ["P2", "P3", "P4"]
    assert result["Frame_Section"] == ["S2", "S10", "SA"]
    assert result["Frame_Material"] == ["Q355", "OverrideSteel", "C30"]
    assert result["Frame_Length"][0] == 5.0
    assert result["Frame_Length"][1] == 12.0
    assert math.isclose(result["Frame_Length"][2], 1.0)
    assert result["Error"] == ""


def test_extract_group_frame_info_returns_empty_lists_when_group_lookup_fails():
    _FakeGroupApi.error = RuntimeError("group not found")

    result = extract_group_frame_info(
        _FakeModel(),
        "BeamGroup",
        group_cls=_FakeGroupApi,
        frame_section_cls=_FakeFrameSectionApi,
        get_frame_section_func=_section_name,
        get_frame_material_overwrite_func=_material_overwrite,
    )

    assert result["Frame_Num"] == []
    assert result["Point_I"] == []
    assert result["Point_J"] == []
    assert result["Frame_Length"] == []
    assert result["Frame_Material"] == []
    assert result["Frame_Section"] == []
    assert "group not found" in result["Error"]


def test_grasshopper_copy_script_is_self_contained():
    root = Path(__file__).resolve().parents[1]
    script_path = root / "src" / "PySap2000" / "visualization" / "rhino" / "grasshopper_group_frame_info.py"
    source = script_path.read_text(encoding="utf-8")

    assert "PySap2000.visualization.rhino.group_frame_info" not in source

    spec = importlib.util.spec_from_file_location("gh_group_frame_info", script_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert hasattr(module, "run")
