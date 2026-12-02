# -*- coding: utf-8 -*-
"""
Extract SAP2000 frame information by group name for Rhino/Grasshopper scripts.
"""

from __future__ import annotations

import math
from typing import Callable, Dict, List, Tuple, Union


OUTPUT_KEYS = (
    "Frame_Num",
    "Point_I",
    "Point_J",
    "Frame_Length",
    "Frame_Material",
    "Frame_Section",
)


def empty_group_frame_info(error: str = "") -> Dict[str, List]:
    """Return the Grasshopper output shape with empty lists."""
    result = {key: [] for key in OUTPUT_KEYS}
    result["Error"] = error
    return result


def frame_name_sort_key(frame_name) -> Tuple[int, object]:
    """Sort numeric SAP2000 object names numerically, then text names alphabetically."""
    text = str(frame_name)
    try:
        return (0, int(text))
    except Exception:
        return (1, text.casefold())


def _com_success(result) -> bool:
    if isinstance(result, (list, tuple)):
        return not result or result[-1] == 0
    if isinstance(result, int):
        return result == 0
    return True


def _com_value(result, index: int, default=None):
    if isinstance(result, (list, tuple)) and len(result) > index:
        return result[index]
    return default


def _get_frame_points(model, frame_name: str) -> Tuple[str, str]:
    result = model.FrameObj.GetPoints(str(frame_name), "", "")
    if not _com_success(result):
        raise RuntimeError("FrameObj.GetPoints failed")

    point_i = _com_value(result, 0, "")
    point_j = _com_value(result, 1, "")
    if not point_i or not point_j:
        raise RuntimeError("FrameObj.GetPoints returned empty point names")
    return str(point_i), str(point_j)


def _get_point_coord(model, point_name: str) -> Tuple[float, float, float]:
    result = model.PointObj.GetCoordCartesian(str(point_name), 0.0, 0.0, 0.0)
    if not _com_success(result):
        raise RuntimeError("PointObj.GetCoordCartesian failed")

    return (
        float(_com_value(result, 0, 0.0)),
        float(_com_value(result, 1, 0.0)),
        float(_com_value(result, 2, 0.0)),
    )


def _frame_length(model, point_i: str, point_j: str) -> float:
    xi, yi, zi = _get_point_coord(model, point_i)
    xj, yj, zj = _get_point_coord(model, point_j)
    return math.sqrt((xj - xi) ** 2 + (yj - yi) ** 2 + (zj - zi) ** 2)


def _frame_material(
    model,
    frame_name: str,
    section_name: str,
    frame_section_cls,
    get_frame_material_overwrite_func: Callable,
) -> str:
    try:
        material = get_frame_material_overwrite_func(model, frame_name) or ""
    except Exception:
        material = ""

    if material:
        return str(material)

    if not section_name:
        return ""

    try:
        section = frame_section_cls.get_by_name(model, section_name)
        return str(getattr(section, "material", "") or "")
    except Exception:
        return ""


def _load_api():
    """Load PySap2000 objects lazily so fake-model tests do not need COM."""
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


def extract_group_frame_info(
    model,
    group_name: str,
    *,
    group_cls=None,
    frame_section_cls=None,
    get_frame_section_func: Union[Callable, None] = None,
    get_frame_material_overwrite_func: Union[Callable, None] = None,
) -> Dict[str, List]:
    """
    Return parallel output lists for frame objects assigned to a SAP2000 group.

    Args:
        model: SAP2000 SapModel object.
        group_name: SAP2000 group name.

    Returns:
        Dictionary with ``Frame_Num``, ``Point_I``, ``Point_J``,
        ``Frame_Length``, ``Frame_Material``, ``Frame_Section``, and ``Error``.
    """
    group_name = str(group_name or "").strip()
    if not group_name:
        return empty_group_frame_info("GroupName is empty")

    if (
        group_cls is None
        or frame_section_cls is None
        or get_frame_section_func is None
        or get_frame_material_overwrite_func is None
    ):
        api = _load_api()
        group_cls = group_cls or api["Group"]
        frame_section_cls = frame_section_cls or api["FrameSection"]
        get_frame_section_func = get_frame_section_func or api["get_frame_section"]
        get_frame_material_overwrite_func = (
            get_frame_material_overwrite_func
            or api["get_frame_material_overwrite"]
        )

    try:
        frame_names = group_cls.get_by_name(model, group_name).get_frames(model)
    except Exception as exc:
        return empty_group_frame_info("Failed to get group frames: {}".format(exc))

    result = empty_group_frame_info()
    sorted_frame_names = sorted((str(name) for name in frame_names), key=frame_name_sort_key)

    for frame_name in sorted_frame_names:
        try:
            point_i, point_j = _get_frame_points(model, frame_name)
            section_name = str(get_frame_section_func(model, frame_name) or "")
            material = _frame_material(
                model,
                frame_name,
                section_name,
                frame_section_cls,
                get_frame_material_overwrite_func,
            )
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


def run_group_frame_info(group_name: str) -> Dict[str, List]:
    """Connect to the running SAP2000 instance and extract group frame info."""
    api = _load_api()
    with api["Application"]() as app:
        return extract_group_frame_info(app.model, group_name)
