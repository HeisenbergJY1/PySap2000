# -*- coding: utf-8 -*-
"""
DatabaseTables-backed scene extraction for preview clients.

This module intentionally avoids per-object SAP2000 API calls. It reads the
model-definition tables in batches and maps them into the backend-neutral
Scene3D contract consumed by visualization adapters.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from PySap2000.database_tables import DatabaseTables, TABLE_KEYS

from .scene import Scene3D, SceneArea, SceneFrame, SceneMetadata, SceneNode

AREA_CONNECTIVITY_TABLE = "Connectivity - Area"


def extract_scene_from_database_tables(
    model,
    *,
    group: str | None = None,
    model_name: str = "",
    units: str = "N-m-C",
) -> Scene3D:
    """Extract a lightweight preview scene using SAP2000 DatabaseTables."""

    group_name = group or ""
    joint_rows = _table_rows(DatabaseTables.get_table_for_display(model, TABLE_KEYS.JOINT_COORDINATES, group_name=group_name))
    frame_rows = _table_rows(DatabaseTables.get_table_for_display(model, TABLE_KEYS.FRAME_CONNECTIVITY, group_name=group_name))
    frame_section_rows = _table_rows(
        DatabaseTables.get_table_for_display(model, TABLE_KEYS.FRAME_SECTION_ASSIGNMENTS, group_name=group_name)
    )
    area_rows = _table_rows(DatabaseTables.get_table_for_display(model, AREA_CONNECTIVITY_TABLE, group_name=group_name))
    area_section_rows = _table_rows(
        DatabaseTables.get_table_for_display(model, TABLE_KEYS.AREA_SECTION_ASSIGNMENTS, group_name=group_name)
    )

    nodes = tuple(_scene_nodes(joint_rows))
    frame_sections = _assignment_map(frame_section_rows, object_keys=("Frame", "FrameName"), section_keys=("AnalSect", "Section"))
    area_sections = _assignment_map(area_section_rows, object_keys=("Area", "AreaName"), section_keys=("AnalSect", "Section", "AreaSect"))

    frames = tuple(_scene_frames(frame_rows, frame_sections))
    areas = tuple(_scene_areas(area_rows, area_sections))

    return Scene3D(
        metadata=SceneMetadata(
            model_name=model_name,
            units=units,
            source="SAP2000 DatabaseTables",
        ),
        nodes=nodes,
        frames=frames,
        areas=areas,
    )


def _table_rows(table: Any) -> list[dict[str, Any]]:
    if table is None:
        return []
    rows = table.to_dict_list() if hasattr(table, "to_dict_list") else []
    return [dict(row) for row in rows]


def _scene_nodes(rows: Iterable[dict[str, Any]]) -> list[SceneNode]:
    nodes: list[SceneNode] = []
    for index, row in enumerate(rows):
        name = _first_text(row, ("Joint", "Point", "Node", "Name")) or f"P{index + 1}"
        x = _first_float(row, ("XorR", "X", "GlobalX"))
        y = _first_float(row, ("Y", "GlobalY"))
        z = _first_float(row, ("Z", "GlobalZ"))
        nodes.append(SceneNode(name=name, x=x, y=y, z=z))
    return nodes


def _scene_frames(rows: Iterable[dict[str, Any]], sections: dict[str, str]) -> list[SceneFrame]:
    frames: list[SceneFrame] = []
    for index, row in enumerate(rows):
        name = _first_text(row, ("Frame", "FrameName", "Name")) or f"F{index + 1}"
        start_node = _first_text(row, ("JointI", "PointI", "NodeI", "StartJoint", "StartPoint"))
        end_node = _first_text(row, ("JointJ", "PointJ", "NodeJ", "EndJoint", "EndPoint"))
        if not start_node or not end_node:
            continue
        frames.append(
            SceneFrame(
                name=name,
                start_node=start_node,
                end_node=end_node,
                section_name=sections.get(name, ""),
            )
        )
    return frames


def _scene_areas(rows: Iterable[dict[str, Any]], sections: dict[str, str]) -> list[SceneArea]:
    areas: list[SceneArea] = []
    for index, row in enumerate(rows):
        name = _first_text(row, ("Area", "AreaName", "Shell", "Name")) or f"A{index + 1}"
        points = tuple(_area_point_names(row))
        if len(points) < 3:
            continue
        areas.append(SceneArea(name=name, points=points, section_name=sections.get(name, "")))
    return areas


def _assignment_map(
    rows: Iterable[dict[str, Any]],
    *,
    object_keys: tuple[str, ...],
    section_keys: tuple[str, ...],
) -> dict[str, str]:
    assignments: dict[str, str] = {}
    for row in rows:
        object_name = _first_text(row, object_keys)
        section_name = _first_text(row, section_keys)
        if object_name and section_name:
            assignments[object_name] = section_name
    return assignments


def _area_point_names(row: dict[str, Any]) -> list[str]:
    indexed: list[tuple[int, str]] = []
    fallback: list[str] = []

    for key, value in row.items():
        text = _text(value)
        if not text:
            continue
        normalized = str(key or "").strip()
        match = re.match(r"^(?:Joint|Point|Node)(\d+)$", normalized, flags=re.IGNORECASE)
        if match:
            indexed.append((int(match.group(1)), text))
        elif normalized.lower() in {"joint", "point", "node"}:
            fallback.append(text)

    if indexed:
        return [text for _, text in sorted(indexed, key=lambda item: item[0])]
    return fallback


def _first_text(row: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = _text(row.get(key))
        if value:
            return value
    normalized = {_normalize_key(key): value for key, value in row.items()}
    for key in keys:
        value = _text(normalized.get(_normalize_key(key)))
        if value:
            return value
    return ""


def _first_float(row: dict[str, Any], keys: tuple[str, ...]) -> float:
    value = _first_text(row, keys)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text in {"", "None"} else text


def _normalize_key(value: str) -> str:
    return "".join(character.lower() for character in str(value or "") if character not in " _-")
