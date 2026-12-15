"""Strict native evidence, in display units. Preserve defects, never failed replies."""

from __future__ import annotations

from collections.abc import Iterable
from operator import attrgetter
from typing import Optional

from ..analyze import get_case_status, get_run_case_flag
from ..analyze.enums import CaseStatus
from ..com_helper import required_fields, valid_name, valid_numbers
from ..contracts import model_operation
from ..frame.property import get_frame_section_info
from ..frame.release import get_frame_release
from ..group import Group
from ..loading.load_case import (
    LoadCase, LoadCaseLoad, ModalDefinition, _modal_definition,
    LoadCaseType,
    get_buckling_loads,
    get_static_linear_loads,
    get_static_nonlinear_loads,
)
from ..loading.load_combination import ComboCaseItem, get_combo_case_items
from ..point.support import get_point_restraint
from ..section.frame_section import read_section_type, read_shape
from ..selection import get_selected


class UnsupportedDefinition(ValueError):
    """A valid native definition outside the supported diagnostic subset."""


class UnsupportedCaseDefinition(UnsupportedDefinition):
    """A case whose native definition cannot be sampled by this SDK."""


def _fields(model, operation, name, count, *args, validate=None):
    return required_fields(
        operation, name, lambda: attrgetter(operation)(model)(*args), count, validate=validate
    )


def _columns(n, *columns):
    return type(n) is int and n >= 0 and all(isinstance(c, (tuple, list)) and len(c) == n for c in columns)


@model_operation(read_only=True)
def read_scope_members(model, *, group: Optional[str] = None) -> tuple[tuple[str, str], ...]:
    """Return typed names; group=None means current selection, never the whole model."""
    if group is not None and not valid_name(group):
        raise ValueError("Expected a group name")

    if group is None:
        return tuple((kind.name.lower(), name) for kind, name in get_selected(model))
    return tuple(
        (a.object_type.name.lower(), a.object_name) for a in Group(name=group).get_assignments(model)
    )


@model_operation(read_only=True)
def read_connectivity(model, kind: str, name: str) -> tuple[str, ...]:
    """Keep repeated, blank and unresolved references, including short area boundaries."""
    if kind == "area":
        _, points = _fields(
            model,
            "AreaObj.GetPoints",
            name,
            2,
            name,
            0,
            [],
            validate=lambda n, pts: _columns(n, pts) and all(isinstance(p, str) for p in pts),
        )
        return tuple(points)
    if kind not in ("frame", "cable", "link"):
        raise ValueError(f"Unsupported connectivity: {kind}")
    args = (name, "", "") if kind == "link" else (name,)
    a, b = _fields(
        model,
        f"{kind.title()}Obj.GetPoints",
        name,
        2,
        *args,
        validate=lambda i, j: isinstance(i, str) and (isinstance(j, str) or (kind == "link" and j is None)),
    )
    if kind == "link" and b in (None, "", a):
        return (a,)  # grounded one-joint link
    return a, b


@model_operation(read_only=True)
def read_assignment(model, kind: str, name: str) -> tuple[str, ...]:
    """Frame (section, auto-list) or area (property,), including native empty strings."""
    if kind == "frame":
        return get_frame_section_info(model, name)
    if kind == "area":
        return _fields(model, "AreaObj.GetProperty", name, 1, name, "", validate=lambda s: isinstance(s, str))
    raise ValueError(f"Unsupported assignment: {kind}")


@model_operation(read_only=True)
def read_point_restraints(model, name: str) -> tuple[bool, ...]:
    return get_point_restraint(model, name)


@model_operation(read_only=True)
def read_frame_releases(model, name: str) -> tuple[tuple[bool, ...], tuple[bool, ...]]:
    """Return validated I/J flags, not a classification of effective stiffness."""
    release = get_frame_release(model, name)
    return release.release_i, release.release_j


@model_operation(read_only=True)
def read_section(model, kind: str, name: str) -> tuple[str, dict[str, float]]:
    """Referenced material and applicable section dimensions, in present length units."""
    if kind == "frame":
        shape = read_shape(model, name, read_section_type(model, name), allow_empty_material=True)
        if not shape:
            raise UnsupportedDefinition("Unsupported frame section")
        keys = (
            "height",
            "width",
            "outer_diameter",
            "wall_thickness",
            "web_thickness",
            "flange_thickness",
            "bottom_flange_width",
            "bottom_flange_thickness",
        )
        return shape["material"], {key: shape[key] for key in keys if key in shape}
    if kind != "area":
        raise ValueError(f"Unsupported property: {kind}")
    (prop,) = _fields(model, "PropArea.GetTypeOAPI", name, 1, name, validate=lambda p: type(p) is int)
    dims = {}
    if prop == 1:
        shell, _, material, _, membrane, bending, *_ = _fields(
            model,
            "PropArea.GetShell_1",
            name,
            9,
            name,
            validate=lambda s, _, m, a, t, b, *rest: (
                type(s) is int
                and isinstance(m, str)
                and (s not in (1, 2, 5) or valid_numbers(t))
                and (s not in (1, 2, 3, 4) or valid_numbers(b))
            ),
        )
        if shell not in (1, 2, 3, 4, 5):
            raise UnsupportedDefinition("Unsupported shell type")
        if shell in (1, 2, 5):
            dims["membrane_thickness"] = membrane
        if shell in (1, 2, 3, 4):
            dims["bending_thickness"] = bending
    elif prop == 2:
        _, material, _, thickness, *_ = _fields(
            model,
            "PropArea.GetPlane",
            name,
            8,
            name,
            validate=lambda _, m, a, t, *rest: isinstance(m, str) and valid_numbers(t),
        )
        dims["membrane_thickness"] = thickness
    elif prop == 3:
        material, *_ = _fields(
            model, "PropArea.GetAsolid", name, 8, name, validate=lambda m, *_: isinstance(m, str)
        )
    else:
        raise UnsupportedDefinition("Unsupported area property")
    return material, dims


@model_operation(read_only=True)
def read_material_properties(model, name: str) -> dict[str, float]:
    """Report only observed quantities. Uniaxial materials have no isotropic G or nu."""
    _, symmetry = _fields(
        model, "PropMaterial.GetTypeOAPI", name, 2, name, validate=lambda _, s: type(s) is int
    )
    if symmetry not in (0, 3):
        raise UnsupportedDefinition("Unsupported material symmetry")
    weight, mass = _fields(model, "PropMaterial.GetWeightAndMass", name, 2, name, validate=valid_numbers)
    values = {"weight_density": weight, "mass_density": mass}
    if symmetry == 0:
        e, nu, _, g = _fields(
            model,
            "PropMaterial.GetMPIsotropic",
            name,
            4,
            name,
            validate=lambda e, nu, _, g: valid_numbers(e, nu, g),
        )
        values.update(elastic_modulus=e, poisson_ratio=nu, shear_modulus=g)
    else:
        e, _ = _fields(
            model, "PropMaterial.GetMPUniaxial", name, 2, name, validate=lambda e, _: valid_numbers(e)
        )
        values["elastic_modulus"] = e
    return values


_CASE_APIS = {
    LoadCaseType.LINEAR_STATIC: get_static_linear_loads,
    LoadCaseType.NONLINEAR_STATIC: get_static_nonlinear_loads,
    LoadCaseType.BUCKLING: get_buckling_loads,
}


@model_operation(read_only=True)
def read_modal_definition(model, case: LoadCase) -> ModalDefinition:
    """Read ordered modal inputs using a previously read case classification."""
    subtype = case.get_modal_sub_type()
    if subtype is None:
        raise UnsupportedCaseDefinition(f"Unsupported modal subtype for {case.name}: {case.sub_type}")
    return _modal_definition(model, case.name, subtype)


@model_operation(read_only=True)
def read_case_loads(model, name: str) -> tuple[LoadCaseLoad, ...]:
    kind, *_ = _fields(
        model, "LoadCases.GetTypeOAPI_2", name, 5, name, 0, 0, 0, 0, 0, validate=lambda k, *_: type(k) is int
    )
    if kind not in _CASE_APIS:
        raise UnsupportedCaseDefinition(f"Unsupported load case type: {kind} ({name})")

    items, _ = _CASE_APIS[kind](model, name)
    return tuple(items)


@model_operation(read_only=True)
def read_combo_members(model, name: str) -> tuple[ComboCaseItem, ...]:
    """Read the complete GetCaseList_1 layout, including mode numbers."""

    return tuple(get_combo_case_items(model, name))


@model_operation(read_only=True)
def read_self_weight(model, name: str) -> float:
    (value,) = _fields(model, "LoadPatterns.GetSelfWTMultiplier", name, 1, name, 0.0, validate=valid_numbers)
    return value


@model_operation(read_only=True)
def read_run_flags(model, cases: Optional[Iterable[str]] = None) -> dict[str, bool]:
    return {row.name: row.run for row in get_run_case_flag(model, expected_cases=cases)}


@model_operation(read_only=True)
def read_case_status(model, cases: Optional[Iterable[str]] = None) -> dict[str, CaseStatus]:
    return {row.name: row.status for row in get_case_status(model, expected_cases=cases)}
