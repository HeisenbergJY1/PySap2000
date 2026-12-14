# -*- coding: utf-8 -*-
"""
constraints.py - Constraint definition helpers.

API path: `SapModel.ConstraintDef`
"""

from PySap2000._mutation import invalidate_table_metadata, invalidate_creation_names

from PySap2000.com_helper import (
    boolean,
    com_ret,
    required_names,
    required_scalar,
    required_values,
    text,
    valid_numbers,
    vector,
)

from typing import List, Tuple
from .enums import ConstraintType, ConstraintAxis


# =============================================================================
# Common helpers
# =============================================================================

def get_constraint_count(model) -> int:
    """
    Get the number of constraints.
    
    Returns:
        Constraint count.
    """
    return required_scalar(
        "ConstraintDef.Count", "ConstraintDef", lambda: model.ConstraintDef.Count(),
        validate=lambda value: type(value) is int and value >= 0,
    )


def get_constraint_name_list(model) -> List[str]:
    """
    Get the list of all constraint names.
    
    Returns:
        List of constraint names.
    """
    return required_names("ConstraintDef.GetNameList", "constraints", lambda: model.ConstraintDef.GetNameList(0, []))


def get_constraint_type(model, name: str) -> ConstraintType:
    """
    Get the constraint type.
    
    Args:
        name: Constraint name
        
    Returns:
        `ConstraintType`.
    """
    value, = required_values("ConstraintDef.GetConstraintType", name,
                             lambda: model.ConstraintDef.GetConstraintType(name, 0),
                             lambda v: type(v) is int and v in set(ConstraintType))
    return ConstraintType(value)


def change_constraint_name(model, old_name: str, new_name: str) -> bool:
    """
    Rename a constraint.
    
    Returns:
        `True` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    result = com_ret(model.ConstraintDef.ChangeName(old_name, new_name), context="ConstraintDef.ChangeName")
    return com_ret(result) == 0


def delete_constraint(model, name: str) -> bool:
    """
    Delete a constraint.
    
    Returns:
        `True` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    result = com_ret(model.ConstraintDef.Delete(name), context="ConstraintDef.Delete")
    return com_ret(result) == 0


# =============================================================================
# Diaphragm constraints
# =============================================================================

def get_diaphragm(
    model,
    name: str
) -> Tuple[ConstraintAxis, str]:
    """
    Get a diaphragm constraint definition.
    
    Args:
        name: Constraint name
        
    Returns:
        Tuple `(axis, csys)`.
        - `axis`: axis normal to the diaphragm plane
        - `csys`: coordinate system name
    """
    axis, csys = required_values("ConstraintDef.GetDiaphragm", name,
                                 lambda: model.ConstraintDef.GetDiaphragm(name, 0, ""),
                                 lambda v: type(v) is int and v in set(ConstraintAxis), text)
    return ConstraintAxis(axis), csys


def set_diaphragm(
    model,
    name: str,
    axis: ConstraintAxis = ConstraintAxis.AUTO,
    csys: str = "Global"
) -> bool:
    """
    Set a diaphragm constraint.
    
    Args:
        name: Constraint name
        axis: Axis normal to the diaphragm plane, default is automatic
        csys: Coordinate system name
        
    Returns:
        `True` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    result = com_ret(model.ConstraintDef.SetDiaphragm(name, int(axis), csys), context="ConstraintDef.SetDiaphragm")
    return com_ret(result) == 0


# =============================================================================
# Body constraints
# =============================================================================

def get_body(
    model,
    name: str
) -> Tuple[List[bool], str]:
    """
    Get a body constraint definition.
    
    Args:
        name: Constraint name
        
    Returns:
        Tuple `(dof_values, csys)`.
        - `dof_values`: boolean list `[UX, UY, UZ, RX, RY, RZ]`
        - `csys`: coordinate system name
    """
    values, csys = required_values("ConstraintDef.GetBody", name,
                                      lambda: model.ConstraintDef.GetBody(name, [], ""),
                                      vector(6, boolean), text)
    return list(values), csys


def set_body(
    model,
    name: str,
    dof: List[bool] = None,
    csys: str = "Global"
) -> bool:
    """
    Set a body constraint.
    
    Args:
        name: Constraint name
        dof: Boolean list `[UX, UY, UZ, RX, RY, RZ]`, defaults to all `True`
        csys: Coordinate system name
        
    Returns:
        `True` if successful.
    """
    if dof is None:
        dof = [True] * 6
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    result = model.ConstraintDef.SetBody(name, dof, csys)
    return com_ret(result) == 0


# =============================================================================
# Equal constraints
# =============================================================================

def get_equal(
    model,
    name: str
) -> Tuple[List[bool], str]:
    """
    Get an equal-displacement constraint definition.
    
    Args:
        name: Constraint name
        
    Returns:
        Tuple `(dof_values, csys)`.
        - `dof_values`: boolean list `[UX, UY, UZ, RX, RY, RZ]`
        - `csys`: coordinate system name
    """
    values, csys = required_values("ConstraintDef.GetEqual", name,
                                      lambda: model.ConstraintDef.GetEqual(name, (False,) * 6, ""),
                                      vector(6, boolean), text)
    return list(values), csys


def set_equal(
    model,
    name: str,
    dof: List[bool] = None,
    csys: str = "Global"
) -> bool:
    """
    Set an equal-displacement constraint.
    
    Args:
        name: Constraint name
        dof: Boolean list `[UX, UY, UZ, RX, RY, RZ]`, defaults to all `True`
        csys: Coordinate system name
        
    Returns:
        `True` if successful.
    """
    if dof is None:
        dof = [True] * 6
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    result = model.ConstraintDef.SetEqual(name, dof, csys)
    return com_ret(result) == 0


# =============================================================================
# Local constraints
# =============================================================================

def get_local(
    model,
    name: str
) -> List[bool]:
    """
    Get a local constraint definition.
    
    Args:
        name: Constraint name
        
    Returns:
        Boolean list `[U1, U2, U3, R1, R2, R3]`.
        
    Note:
        Local constraints use the joint local coordinate system and do not
        require an explicit coordinate system.
    """
    values, = required_values("ConstraintDef.GetLocal", name,
                              lambda: model.ConstraintDef.GetLocal(name, []), vector(6, boolean))
    return list(values)


def set_local(
    model,
    name: str,
    dof: List[bool] = None
) -> bool:
    """
    Set a local constraint.
    
    Args:
        name: Constraint name
        dof: Boolean list `[U1, U2, U3, R1, R2, R3]`, defaults to all `True`
        
    Returns:
        `True` if successful.
        
    Note:
        Local constraints use the joint local coordinate system.
    """
    if dof is None:
        dof = [True] * 6
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    result = model.ConstraintDef.SetLocal(name, dof)
    return com_ret(result) == 0


# =============================================================================
# Beam constraints
# =============================================================================

def get_beam(
    model,
    name: str
) -> Tuple[ConstraintAxis, str]:
    """
    Get a beam constraint definition.
    
    Args:
        name: Constraint name
        
    Returns:
        Tuple `(axis, csys)`.
        - `axis`: direction parallel to the beam axis
        - `csys`: coordinate system name
    """
    axis, csys = required_values("ConstraintDef.GetBeam", name,
                                 lambda: model.ConstraintDef.GetBeam(name, 0, ""),
                                 lambda v: type(v) is int and v in set(ConstraintAxis), text)
    return ConstraintAxis(axis), csys


def set_beam(
    model,
    name: str,
    axis: ConstraintAxis = ConstraintAxis.AUTO,
    csys: str = "Global"
) -> bool:
    """
    Set a beam constraint.
    
    Args:
        name: Constraint name
        axis: Direction parallel to the beam axis, default is automatic
        csys: Coordinate system name
        
    Returns:
        `True` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    result = com_ret(model.ConstraintDef.SetBeam(name, int(axis), csys), context="ConstraintDef.SetBeam")
    return com_ret(result) == 0


# =============================================================================
# Plate constraints
# =============================================================================

def get_plate(
    model,
    name: str
) -> Tuple[ConstraintAxis, str]:
    """
    Get a plate constraint definition.
    
    Args:
        name: Constraint name
        
    Returns:
        Tuple `(axis, csys)`.
        - `axis`: axis normal to the plate plane
        - `csys`: coordinate system name
    """
    axis, csys = required_values("ConstraintDef.GetPlate", name,
                                 lambda: model.ConstraintDef.GetPlate(name, 0, ""),
                                 lambda v: type(v) is int and v in set(ConstraintAxis), text)
    return ConstraintAxis(axis), csys


def set_plate(
    model,
    name: str,
    axis: ConstraintAxis = ConstraintAxis.AUTO,
    csys: str = "Global"
) -> bool:
    """
    Set a plate constraint.
    
    Args:
        name: Constraint name
        axis: Axis normal to the plate plane, default is automatic
        csys: Coordinate system name
        
    Returns:
        `True` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    result = com_ret(model.ConstraintDef.SetPlate(name, int(axis), csys), context="ConstraintDef.SetPlate")
    return com_ret(result) == 0


# =============================================================================
# Rod constraints
# =============================================================================

def get_rod(
    model,
    name: str
) -> Tuple[ConstraintAxis, str]:
    """
    Get a rod constraint definition.
    
    Args:
        name: Constraint name
        
    Returns:
        Tuple `(axis, csys)`.
        - `axis`: direction parallel to the rod axis
        - `csys`: coordinate system name
    """
    axis, csys = required_values("ConstraintDef.GetRod", name,
                                 lambda: model.ConstraintDef.GetRod(name, 0, ""),
                                 lambda v: type(v) is int and v in set(ConstraintAxis), text)
    return ConstraintAxis(axis), csys


def set_rod(
    model,
    name: str,
    axis: ConstraintAxis = ConstraintAxis.AUTO,
    csys: str = "Global"
) -> bool:
    """
    Set a rod constraint.
    
    Args:
        name: Constraint name
        axis: Direction parallel to the rod axis, default is automatic
        csys: Coordinate system name
        
    Returns:
        `True` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    result = com_ret(model.ConstraintDef.SetRod(name, int(axis), csys), context="ConstraintDef.SetRod")
    return com_ret(result) == 0


# =============================================================================
# Weld constraints
# =============================================================================

def get_weld(
    model,
    name: str
) -> Tuple[List[bool], float, str]:
    """
    Get a weld constraint definition.
    
    Args:
        name: Constraint name
        
    Returns:
        Tuple `(dof_values, tolerance, csys)`.
        - `dof_values`: boolean list `[UX, UY, UZ, RX, RY, RZ]`
        - `tolerance`: weld tolerance
        - `csys`: coordinate system name
    """
    values, tolerance, csys = required_values(
        "ConstraintDef.GetWeld", name, lambda: model.ConstraintDef.GetWeld(name, [], 0.0, ""),
        vector(6, boolean), valid_numbers, text,
    )
    return list(values), tolerance, csys


def set_weld(
    model,
    name: str,
    dof: List[bool] = None,
    tolerance: float = 0.0,
    csys: str = "Global"
) -> bool:
    """
    Set a weld constraint.
    
    Args:
        name: Constraint name
        dof: Boolean list `[UX, UY, UZ, RX, RY, RZ]`, defaults to all `True`
        tolerance: Weld tolerance
        csys: Coordinate system name
        
    Returns:
        `True` if successful.
    """
    if dof is None:
        dof = [True] * 6
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    result = model.ConstraintDef.SetWeld(name, dof, tolerance, csys)
    return com_ret(result) == 0


# =============================================================================
# Line constraints
# =============================================================================

def get_line(
    model,
    name: str
) -> Tuple[List[bool], str]:
    """
    Get a line constraint definition.
    
    Args:
        name: Constraint name
        
    Returns:
        Tuple `(dof_values, csys)`.
        - `dof_values`: boolean list `[UX, UY, UZ, RX, RY, RZ]`
        - `csys`: coordinate system name
    """
    values, csys = required_values("ConstraintDef.GetLine", name,
                                      lambda: model.ConstraintDef.GetLine(name, [], ""),
                                      vector(6, boolean), text)
    return list(values), csys


def set_line(
    model,
    name: str,
    dof: List[bool] = None,
    csys: str = "Global"
) -> bool:
    """
    Set a line constraint.
    
    Args:
        name: Constraint name
        dof: Boolean list `[UX, UY, UZ, RX, RY, RZ]`, defaults to all `True`
        csys: Coordinate system name
        
    Returns:
        `True` if successful.
    """
    if dof is None:
        dof = [True] * 6
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    result = model.ConstraintDef.SetLine(name, dof, csys)
    return com_ret(result) == 0


# =============================================================================
# Special helpers
# =============================================================================

def get_special_rigid_diaphragm_list(model) -> List[str]:
    """
    Get the list of special rigid diaphragms.
    
    Returns:
        List of rigid diaphragm constraint names.
    """
    return required_names("ConstraintDef.GetSpecialRigidDiaphragmList", "constraints", lambda: model.ConstraintDef.GetSpecialRigidDiaphragmList(0, []))
