"""Unified scene extraction with a single operation-local model snapshot."""
from __future__ import annotations

from typing import Union

from collections import Counter
from time import perf_counter
from PySap2000.logger import get_logger
import ntpath
import os
from contextlib import contextmanager

from PySap2000.geometry._snapshot import ModelSnapshot
from PySap2000.geometry.model_extractor import ModelExtractor
from PySap2000.global_parameters.units import UnitSystem, Units

from ._snapshot import SnapshotMetadata
from .scene import Scene3D, SceneArea, SceneFrame, SceneNode, SceneRestraint, SectionDefinition

STANDARD_UNITS = UnitSystem.N_M_C
STANDARD_UNITS_LABEL = "N-m-C"
_SCENE_KINDS = frozenset({"point", "frame", "cable", "area", "restraint"})
_log = get_logger("visualization.extractor")


@contextmanager
def _standard_units(model):
    with Units.temporary(model, STANDARD_UNITS):
        yield


def _model_identity(model):
    filename = ""
    try:
        filename = model.GetModelFilename(True)
    except (AttributeError, TypeError):
        pass
    if isinstance(filename, str) and filename.strip():
        return "sap2000:file:" + ntpath.normcase(ntpath.abspath(filename))
    return "sap2000:session:{}:{}".format(os.getpid(), id(model))


def extract_scene(model, *, group: Union[str, None] = None, include_loads: bool = False, include_results: bool = False, source_id: str = "", kinds=None, progress=None) -> Scene3D:
    """Extract a normalized, immutable scene; loads/results remain excluded.

    ``metadata.issues`` records missing objects and incomplete properties by
    name and reason. ``metadata.complete`` is false whenever any read failed.
    ``kinds`` limits object-category reads while retaining nodes for connectivity.
    ``progress(stage, completed, total)`` optionally reports extraction progress.
    """
    from PySap2000.utils.progress import progress_reporter
    reporter = progress_reporter(progress)
    progress_options = {"progress": reporter} if progress is not None else {}
    started = perf_counter()
    requested = _SCENE_KINDS if kinds is None else frozenset(kinds)
    if not requested <= _SCENE_KINDS:
        raise ValueError("Unknown scene object kind: " + str(requested - _SCENE_KINDS))
    if include_loads or include_results:
        raise NotImplementedError("Scene load/result extraction is not implemented; use the loads/results APIs")
    model_id = source_id or _model_identity(model)
    reporter("Reading SAP2000 model geometry")
    with _standard_units(model), ModelSnapshot(model, group=group) as snapshot:
        extractor = ModelExtractor(model, unit_scale=1.0)
        member_kinds = tuple(kind for kind in ("frame", "cable") if kind in requested)
        geometry = extractor._extract_snapshot(snapshot, member_kinds, **progress_options)
        reporter("Reading SAP2000 joint coordinates")
        nodes = tuple(SceneNode(name, *xyz, groups=snapshot.groups("point", name) if "point" in requested else ())
                      for name, xyz in reporter.items("Preparing scene points", snapshot.points.items()))
        frames = []
        catalog = {}
        # Geometry and scene share the same typed connectivity. In particular,
        # cable endpoints never go through FrameObj, even when names coincide.
        connectivity = {kind: snapshot.connectivity(kind) for kind in member_kinds}
        from PySap2000.geometry.element_geometry import CableElement3D
        for element in reporter.items("Reading member groups and axes", geometry.elements):
            kind = "cable" if isinstance(element, CableElement3D) else "frame"
            start, end = connectivity[kind][element.name]
            frames.append(SceneFrame(
                element.name, start, end, element.section_name,
                element.section_type, element.material, element.group,
                getattr(element, "local_axis_angle", 0.0), element.section_params,
                object_kind=kind,
                groups=snapshot.groups(kind, element.name),
                local_axes=snapshot.coordinate_axes("frame", element.name) if kind == "frame" else None,
            ))
            section_key = (kind, element.section_name)
            if element.section_name and section_key not in catalog:
                if kind == "cable":
                    material = snapshot.cable_section(element.section_name)[0]
                else:
                    material = snapshot.frame_section(element.section_name, lambda: extractor._get_section_info(element.section_name))[2]
                catalog[section_key] = SectionDefinition(
                    element.section_name, element.section_type, element.section_params, material,
                )
        # Keep historical native-name keys unless two property namespaces use
        # the same name. Tuple keys cannot shadow native strings like "cable:R".
        section_counts = Counter(name for kind, name in catalog)
        catalog = {
            name if section_counts[name] == 1 else (kind, name): section
            for (kind, name), section in catalog.items()
        }
        if "area" in requested:
            reporter("Reading SAP2000 area connectivity")
        areas = tuple(
            SceneArea(name, points, snapshot.section_name("area", name),
                      next(iter(snapshot.groups("area", name)), ""), snapshot.local_axis("area", name), groups=snapshot.groups("area",name))
            for name, points in (reporter.items("Reading SAP2000 areas", snapshot.connectivity("area").items()) if "area" in requested else ())
        )
        restraints = []
        for name in (reporter.items("Reading SAP2000 restraints", snapshot.points) if "restraint" in requested else ()):
            values = snapshot.restraint(name)
            if values and any(values):
                restraints.append(SceneRestraint(name, *values, local_axes=snapshot.coordinate_axes("point", name)))
        scope = "group:" + group if group else ""
        result = Scene3D(
            metadata=SnapshotMetadata(model_name=geometry.model_name, model_id=model_id, scope=scope, object_kinds=requested, units=STANDARD_UNITS_LABEL, issues=tuple(snapshot.issues)),
            nodes=nodes, frames=tuple(frames), areas=areas,
            restraints=tuple(restraints), section_catalog=catalog,
        )

    _log.info("Scene extraction completed", extra=dict(event="scene_extraction_completed",
              source_id=model_id, elapsed_seconds=perf_counter()-started,
              node_count=len(result.nodes), member_count=len(result.frames),
              area_count=len(result.areas), issue_count=len(result.metadata.issues)))
    return result
