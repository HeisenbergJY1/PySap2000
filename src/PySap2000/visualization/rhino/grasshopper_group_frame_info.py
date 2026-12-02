# -*- coding: utf-8 -*-
"""
Grasshopper Python component script: extract SAP2000 frame info by GroupName.

Input:
    GroupName

Outputs:
    Frame_Num
    Point_I
    Point_J
    Frame_Length
    Frame_Material
    Frame_Section
    Error

Copy this entire file into a Grasshopper Python component. It is intentionally
self-contained and does not depend on any new helper module from this branch.
"""

from __future__ import annotations

import math


OUTPUT_KEYS = (
    "Frame_Num",
    "Point_I",
    "Point_J",
    "Frame_Length",
    "Frame_Material",
    "Frame_Section",
)


def _empty_result(error=""):
    result = {key: [] for key in OUTPUT_KEYS}
    result["Error"] = error
    return result


def _frame_sort_key(frame_name):
    text = str(frame_name)
    try:
        return (0, int(text))
    except Exception:
        return (1, text.casefold())


def _com_success(result):
    if isinstance(result, (list, tuple)):
        return not result or result[-1] == 0
    if isinstance(result, int):
        return result == 0
    return True


def _com_value(result, index, default=None):
    if isinstance(result, (list, tuple)) and len(result) > index:
        return result[index]
    return default


def _load_api():
    """
    Load only the existing PySap2000 public APIs needed by this copied script.

    If PySap2000 is not installed, this also tries to add the repository parent
    folder based on this file path. In Grasshopper, installing PySap2000 into
    Rhino's Python environment is still the cleanest setup.
    """
    try:
        from PySap2000 import Application
        from PySap2000.frame import get_frame_material_overwrite, get_frame_section
        from PySap2000.group import Group
        from PySap2000.section import FrameSection
    except ModuleNotFoundError:
        import os
        import sys

        try:
            package_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            parent_dir = os.path.dirname(package_dir)
            for path in (parent_dir, package_dir):
                if path not in sys.path:
                    sys.path.insert(0, path)
        except Exception:
            pass

        from PySap2000 import Application
        from PySap2000.frame import get_frame_material_overwrite, get_frame_section
        from PySap2000.group import Group
        from PySap2000.section import FrameSection

    return {
        "Application": Application,
        "FrameSection": FrameSection,
        "Group": Group,
        "get_frame_material_overwrite": get_frame_material_overwrite,
        "get_frame_section": get_frame_section,
    }


def _get_frame_points(model, frame_name):
    result = model.FrameObj.GetPoints(str(frame_name), "", "")
    if not _com_success(result):
        raise RuntimeError("FrameObj.GetPoints failed")

    point_i = _com_value(result, 0, "")
    point_j = _com_value(result, 1, "")
    if not point_i or not point_j:
        raise RuntimeError("FrameObj.GetPoints returned empty point names")
    return str(point_i), str(point_j)


def _get_point_coord(model, point_name):
    result = model.PointObj.GetCoordCartesian(str(point_name), 0.0, 0.0, 0.0)
    if not _com_success(result):
        raise RuntimeError("PointObj.GetCoordCartesian failed")

    return (
        float(_com_value(result, 0, 0.0)),
        float(_com_value(result, 1, 0.0)),
        float(_com_value(result, 2, 0.0)),
    )


def _frame_length(model, point_i, point_j):
    xi, yi, zi = _get_point_coord(model, point_i)
    xj, yj, zj = _get_point_coord(model, point_j)
    return math.sqrt((xj - xi) ** 2 + (yj - yi) ** 2 + (zj - zi) ** 2)


def _frame_material(model, frame_name, section_name, api):
    try:
        material = api["get_frame_material_overwrite"](model, frame_name) or ""
    except Exception:
        material = ""

    if material:
        return str(material)

    if not section_name:
        return ""

    try:
        section = api["FrameSection"].get_by_name(model, section_name)
        return str(getattr(section, "material", "") or "")
    except Exception:
        return ""


def extract_group_frame_info(model, group_name):
    group_name = str(group_name or "").strip()
    if not group_name:
        return _empty_result("GroupName is empty")

    api = _load_api()

    try:
        frame_names = api["Group"].get_by_name(model, group_name).get_frames(model)
    except Exception as exc:
        return _empty_result("Failed to get group frames: {}".format(exc))

    result = _empty_result()
    for frame_name in sorted((str(name) for name in frame_names), key=_frame_sort_key):
        try:
            point_i, point_j = _get_frame_points(model, frame_name)
            section_name = str(api["get_frame_section"](model, frame_name) or "")
            material = _frame_material(model, frame_name, section_name, api)
            length = _frame_length(model, point_i, point_j)
        except Exception as exc:
            result["Error"] = "Skipped frame {}: {}".format(frame_name, exc)
            continue

        result["Frame_Num"].append(frame_name)
        result["Point_I"].append(point_i)
        result["Point_J"].append(point_j)
        result["Frame_Length"].append(length)
        result["Frame_Material"].append(material)
        result["Frame_Section"].append(section_name)

    return result


def run(group_name):
    api = _load_api()
    with api["Application"]() as app:
        return extract_group_frame_info(app.model, group_name)


Frame_Num = []
Point_I = []
Point_J = []
Frame_Length = []
Frame_Material = []
Frame_Section = []
Error = ""

if "GroupName" in globals():
    _result = run(globals()["GroupName"])
    Frame_Num = _result["Frame_Num"]
    Point_I = _result["Point_I"]
    Point_J = _result["Point_J"]
    Frame_Length = _result["Frame_Length"]
    Frame_Material = _result["Frame_Material"]
    Frame_Section = _result["Frame_Section"]
    Error = _result["Error"]
