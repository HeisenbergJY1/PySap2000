"""Opt-in, scoped change detection. Equal samples never certify result freshness."""
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import PureWindowsPath

from .._names import normalize_names
from ..analyze import get_active_dof, get_case_status, get_run_case_flag, run_analysis
from ..com_helper import required_fields, required_scalar, valid_name
from ..contracts import model_operation
from ..exceptions import AnalysisError
from ..frame.local_axes import get_frame_local_axes
from ..frame.mass import get_frame_mass
from ..frame.modifier import get_frame_modifiers_tuple
from ..frame.property import get_frame_material_overwrite
from ..frame.release import get_frame_release
from ..global_parameters import UnitConversion, Units
from ..inspection import reads
from ..loading.load_case import LoadCase, LoadCaseType
from ..loading.load_combination import get_combo_name_list, get_combo_type
from ..loading.load_pattern import LoadPattern
from ..loading.mass_source import MassSource
from ..point.mass import get_point_mass
from ..section.frame_section import FrameSection, FrameSectionType
from ..structure_core import Area, Frame, Material, MaterialSymmetryType, Point

DEFAULT_DOMAINS = ("geometry", "assignments", "sections", "materials")
DOMAINS = frozenset(DEFAULT_DOMAINS + ("loads", "load_cases", "combinations", "mass", "analysis"))


# Reverse the *display* ratios observed in SAP2000 26.3, not the physical SI
# definitions used for engineering quantities. See tests_live/test_scoped_evidence.py.
# A coarser rounding policy would hide small changes within one display system.
_NATIVE_LB_N = 4.448222
_NATIVE_KGF_N = _NATIVE_LB_N / 0.4535924
_NATIVE_C_PER_F = 0.5555555820465088  # 5/9 as a single-precision number
_NATIVE_FORCE = {
    "lb": _NATIVE_LB_N, "kip": 1000 * _NATIVE_LB_N,
    "kgf": _NATIVE_KGF_N, "tonf": 1000 * _NATIVE_KGF_N,
}


def _display_scale(unit):
    scale = UnitConversion.from_units(unit)
    force = _NATIVE_FORCE.get(Units.get_force_unit(unit), scale.force_n)
    return UnitConversion(force, scale.length_m)


def _canonical(value):
    # Ignore floating-point noise from converting between display systems.
    if isinstance(value, float):
        return 0.0 if not value else float(format(value, ".12g"))
    if isinstance(value, dict):
        return {k: _canonical(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_canonical(v) for v in value]
    return value


def _encode(value):
    return json.dumps(_canonical(value), sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def _digest(value):
    return sha256(_encode(value)).hexdigest()


def _scope(domains, frames, sections, cases):
    requested = sorted(normalize_names(domains))
    if not requested or not set(requested) <= DOMAINS:
        raise ValueError(f"Select nonempty fingerprint domains from {sorted(DOMAINS)}")
    frame_names = None if frames is None else sorted(normalize_names(frames))
    case_names = None if cases is None else sorted(normalize_names(cases))
    if frame_names == [] or case_names == []:
        raise ValueError("An explicit fingerprint scope cannot be empty")
    return dict(domains=requested, frames=frame_names, sections=sorted(normalize_names(sections)), cases=case_names)


def _guid(model, kind, name):
    api = getattr(model, kind + "Obj")
    args = (name, "") if kind == "Area" else (name,)
    return required_fields(kind + "Obj.GetGUID", name, lambda: api.GetGUID(*args), 1, validate=valid_name)[0]


def _section(model, name, length):
    section = FrameSection.get_basic(model, name)
    if section.property_type == FrameSectionType.VARIABLE:
        raise ValueError(f"Segmented section {name} requires additional evidence")
    data = section.to_dict()
    powers = {"area": 2, "as2": 2, "as3": 2, "torsion": 4, "i22": 4, "i33": 4,
              "s22": 3, "s33": 3, "z22": 3, "z33": 3}
    for key in ("name", "notes", "file_name", "color", "type_name"):
        data.pop(key, None)
    for key in data:
        if key not in ("guid", "property_type", "material", "mirror_about_2", "mirror_about_3"):
            data[key] *= length ** powers.get(key, 1)
    return data


def _material(model, name, unit, scale):
    m = Material.get_by_name(model, name)
    if m.symmetry_type not in (MaterialSymmetryType.ISOTROPIC, MaterialSymmetryType.UNIAXIAL):
        raise ValueError(f"Unsupported material symmetry for {name}")
    stress = scale.force_n / scale.length_m ** 2
    return (m.type, m.symmetry_type, m.e * stress, m.u, m.g * stress,
            m.a / (_NATIVE_C_PER_F if Units.get_temp_unit(unit).endswith("F") else 1.),
            m.w * scale.force_n / scale.length_m ** 3, scale.mass_density_to_kg_m3(m.m))


def _assignment(model, name, scale):
    rel = get_frame_release(model, name)
    axes = get_frame_local_axes(model, name)
    factors = [scale.force_n / scale.length_m] * 3 + [scale.force_n * scale.length_m] * 3
    return dict(release_i=rel.release_i, release_j=rel.release_j,
                start=[v * s for v, s in zip(rel.start_value, factors)],
                end=[v * s for v, s in zip(rel.end_value, factors)],
                modifiers=get_frame_modifiers_tuple(model, name), axes=(axes.angle, axes.advanced))


def _load_rows(model, frames, points, areas, scale):
    from ..bulk import read_area_loads, read_frame_loads, read_point_loads
    from ..loads import FrameLoadDistributedData, PointLoadForceData

    f, l = scale.force_n, scale.length_m
    rows = []
    for row in read_point_loads(model, points):
        data = asdict(row)
        if isinstance(row, PointLoadForceData):
            for k in ("f1", "f2", "f3"):
                data[k] *= f
            for k in ("m1", "m2", "m3"):
                data[k] *= f * l
        else:
            for k in ("u1", "u2", "u3"):
                data[k] *= l
        rows.append(data)
    for row in read_frame_loads(model, frames):
        data = asdict(row)
        amount = f if row.load_type == 1 else f * l
        if isinstance(row, FrameLoadDistributedData):
            for k in ("dist1", "dist2"):
                data[k] *= l
            for k in ("val1", "val2"):
                data[k] *= amount / l
        else:
            data["dist"] *= l
            data["value"] *= amount
        rows.append(data)
    for row in read_area_loads(model, areas, kinds="uniform"):
        rows.append(dict(asdict(row), value=row.value * f / l ** 2))
    return sorted(rows, key=_encode)


def _mass(model, points, frames, areas, scale):
    from ..area.mass import get_area_mass

    l = scale.length_m
    mass = scale.force_n / l
    joints = {}
    for name in points:
        p = get_point_mass(model, name)
        joints[name] = (p.m1 * mass, p.m2 * mass, p.m3 * mass,
                        p.mr1 * mass * l**2, p.mr2 * mass * l**2, p.mr3 * mass * l**2)
    return dict(sources={s.name: asdict(s) for s in MassSource.get_all(model)}, points=joints,
                frames={n: get_frame_mass(model, n) * mass / l for n in frames},
                areas={n: get_area_mass(model, n) * mass / l**2 for n in areas})


def _case(model, name, scale):
    case = LoadCase.get_by_name(model, name)
    if case.case_type == LoadCaseType.MODAL:
        return dict(case=asdict(case), modal=asdict(reads.read_modal_definition(model, case)))
    loads = []
    for row in reads.read_case_loads(model, name):
        factor = row.scale_factor
        if row.load_type.casefold() == "accel" and row.load_name.upper().startswith("U"):
            factor *= scale.length_m
        loads.append((row.load_type, row.load_name, factor))
    return dict(case=asdict(case), loads=sorted(loads))


@model_operation(read_only=True)
def capture_fingerprint(model, *, domains=DEFAULT_DOMAINS, frames=None, sections=(), cases=None):
    """Sample only declared inputs, returning portable, versioned digests.

    An explicit frame filter limits members and joints to their endpoints and
    excludes areas. Sections and materials follow frame assignments. Extra
    sections cover proposed targets. Load patterns, mass sources, active DOFs
    and combinations are global. See README for the precise field boundaries.
    """
    scope = _scope(domains, frames, sections, cases)
    domains = set(scope["domains"])
    unit = Units.get_present_units(model)
    scale = _display_scale(unit)
    data = {k: {} for k in domains}
    selected = scope["frames"]
    frames, points, areas = [], set(), []
    if domains & {"geometry", "assignments", "sections", "materials", "mass", "loads"}:
        frames = Frame.get_name_list(model) if selected is None else selected
    if selected is None and domains & {"geometry", "assignments", "mass", "loads"}:
        points.update(Point.get_name_list(model))
        areas = Area.get_name_list(model)
    section_names = set(scope["sections"])
    materials = set()
    for name in frames:
        if "geometry" in domains or selected is not None:
            ends = Frame.get_endpoints(model, name)
            points.update(ends)
            if "geometry" in domains:
                data["geometry"]["frame:" + name] = (_guid(model, "Frame", name), ends)
        if domains & {"assignments", "sections", "materials"}:
            section, auto = reads.read_assignment(model, "frame", name)
            section_names.add(section)
            override = get_frame_material_overwrite(model, name)
            if override and override != "Default":
                materials.add(override)
            if "assignments" in domains:
                data["assignments"]["frame:" + name] = (section, auto, override, _assignment(model, name, scale))
    for name in points:
        if "geometry" in domains:
            p = Point.get_basic(model, name)
            data["geometry"]["point:" + name] = (_guid(model, "Point", name),
                                                  [v * scale.length_m for v in (p.x, p.y, p.z)])
        if "assignments" in domains:
            data["assignments"]["point:" + name] = reads.read_point_restraints(model, name)
    for name in areas:
        if "geometry" in domains:
            data["geometry"]["area:" + name] = (_guid(model, "Area", name), reads.read_connectivity(model, "area", name))
        if "assignments" in domains:
            data["assignments"]["area:" + name] = reads.read_assignment(model, "area", name)
    if domains & {"sections", "materials"}:
        for name in section_names:
            record = _section(model, name, scale.length_m)
            materials.add(record["material"])
            if "sections" in domains:
                data["sections"][name] = record
    if "materials" in domains:
        data["materials"] = {n: _material(model, n, unit, scale) for n in materials}
    if "loads" in domains:
        data["loads"] = dict(patterns={p.name: (p.load_type, p.self_weight_multiplier) for p in LoadPattern.get_all(model)},
                             assignments=_load_rows(model, frames, points, areas, scale))
    if "mass" in domains:
        data["mass"] = _mass(model, points, frames, areas, scale)
    if "load_cases" in domains:
        names = scope["cases"] or LoadCase.get_name_list(model)
        data["load_cases"] = {n: _case(model, n, scale) for n in names}
    if "combinations" in domains:
        data["combinations"] = {n: (get_combo_type(model, n), sorted(
            (r.case_type, r.case_name, r.mode_number, r.scale_factor) for r in reads.read_combo_members(model, n)))
            for n in get_combo_name_list(model)}
    if "analysis" in domains:
        data["analysis"] = dict(active_dof=get_active_dof(model).to_list(),
                                run_flags={row.name: row.run for row in get_run_case_flag(model)})
    if unit != Units.get_present_units(model):
        raise ValueError("Units changed during fingerprint capture")
    result = dict(scope, schema_version=1, algorithm="sha256", coverage="complete",
                  domain_digests={k: _digest(v) for k, v in data.items()})
    return dict(result, digest=_digest(result))


def _filename(model):
    path = required_scalar(
        "GetModelFilename", "model", lambda: model.GetModelFilename(True),
        lambda value: valid_name(value) and PureWindowsPath(value).is_absolute(),
    )
    return os.path.normcase(os.path.normpath(path))


@model_operation(read_only=False)
def run_analysis_with_evidence(model, case_names, *, domains=DEFAULT_DOMAINS, frames=None):
    """Explicitly analyze named cases and bind success to matching input samples."""
    names = sorted(normalize_names(case_names))
    scope = _scope(domains, frames, (), names)
    path = _filename(model)
    before = capture_fingerprint(model, **scope)
    if path != _filename(model):
        raise AnalysisError("Model changed during analysis preflight")
    code = run_analysis(model, names, verify=True)
    if code:
        raise AnalysisError("Analysis failed", details={"return_code": code})
    after = capture_fingerprint(model, **scope)
    if path != _filename(model) or before != after:
        raise AnalysisError("Sampled model inputs changed during analysis", details={"retryable": False})
    evidence = dict(path=path, cases=names, fingerprint=after, schema_version=1)
    return dict(evidence, checksum=_digest(evidence))


@model_operation(read_only=True)
def check_result_evidence(model, evidence):
    """Compare a saved receipt without analysis. No global freshness/acceptance claim."""
    receipt = dict(evidence)
    checksum = receipt.pop("checksum", None)
    if receipt.get("schema_version") != 1 or not receipt.get("cases") or checksum != _digest(receipt):
        raise ValueError("Invalid analysis evidence")
    saved = receipt["fingerprint"]
    if saved["schema_version"] != 1 or saved["coverage"] != "complete" or saved["cases"] != receipt["cases"]:
        raise ValueError("Incomplete or incompatible evidence")
    report = dict(result_freshness="unknown_external_changes", changed_domains=[], unfinished=[])
    if _filename(model) != receipt["path"]:
        return dict(report, status="different_model")
    current = capture_fingerprint(model, **{k: saved[k] for k in ("domains", "frames", "sections", "cases")})
    statuses = {s.name: s.is_finished for s in get_case_status(model)}
    if _filename(model) != receipt["path"]:
        return dict(report, status="different_model")
    report["unfinished"] = [c for c in receipt["cases"] if not statuses.get(c)]
    report["changed_domains"] = [d for d in saved["domains"]
                                 if saved["domain_digests"][d] != current["domain_digests"][d]]
    status = "changed" if saved != current else "unfinished" if report["unfinished"] else "unchanged_in_scope"
    return dict(report, status=status)
