# -*- coding: utf-8 -*-
"""
link_load.py - Link-object loads

Includes:
- Enums: LinkLoadItemType
- Dataclasses: LinkLoadDeformationData, LinkLoadGravityData, LinkLoadTargetForceData
- Functions: set_link_load_xxx, get_link_load_xxx, delete_link_load_xxx

SAP2000 API:
- LinkObj.SetLoadDeformation / GetLoadDeformation / DeleteLoadDeformation
- LinkObj.SetLoadGravity / GetLoadGravity / DeleteLoadGravity
- LinkObj.SetLoadTargetForce / GetLoadTargetForce / DeleteLoadTargetForce
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import checked_result, com_ret, required_rows, valid_name, valid_numbers
from ._validation import boolean


from dataclasses import dataclass, field
from typing import List, Tuple
from enum import IntEnum



# ==================== Enums ====================

class LinkLoadItemType(IntEnum):
    """Load assignment target type."""
    OBJECT = 0              # Single object
    GROUP = 1               # Group
    SELECTED_OBJECTS = 2    # Selected objects


# ==================== Dataclasses ====================

@dataclass
class LinkLoadDeformationData:
    """Link deformation load data."""
    link_name: str = ""
    load_pattern: str = ""
    dof: Tuple[bool, ...] = field(default_factory=lambda: (False,) * 6)  # U1,U2,U3,R1,R2,R3
    deformation: Tuple[float, ...] = field(default_factory=lambda: (0.0,) * 6)  # [L] or [rad]


@dataclass
class LinkLoadGravityData:
    """Link gravity load data."""
    link_name: str = ""
    load_pattern: str = ""
    x: float = 0.0
    y: float = 0.0
    z: float = -1.0
    csys: str = "Global"


@dataclass
class LinkLoadTargetForceData:
    """Link target-force load data."""
    link_name: str = ""
    load_pattern: str = ""
    dof: Tuple[bool, ...] = field(default_factory=lambda: (False,) * 6)  # P,V2,V3,T,M2,M3
    force: Tuple[float, ...] = field(default_factory=lambda: (0.0,) * 6)  # [F] or [FL]
    relative_dist: Tuple[float, ...] = field(default_factory=lambda: (0.5,) * 6)


# ==================== deformation load functions ====================

def set_link_load_deformation(
    model,
    link_name: str,
    load_pattern: str,
    dof: Tuple[bool, ...],
    deformation: Tuple[float, ...],
    item_type: LinkLoadItemType = LinkLoadItemType.OBJECT
) -> int:
    """
    Set link object deformation load.

    Args:
        model: SapModel object
        link_name: Link object name
        load_pattern: Load pattern name
        dof: Whether each DOF has deformation load (U1, U2, U3, R1, R2, R3)
        deformation: Deformation values (U1, U2, U3 [L], R1, R2, R3 [rad])
        item_type: Operation scope
    
    Returns:
        `0` on success
    
    Example:
        set_link_load_deformation(model, "1", "DEAD", 
            (True, False, False, False, False, False), (0.01, 0, 0, 0, 0, 0))
    """
    dof_list = list(dof) if len(dof) >= 6 else list(dof) + [False] * (6 - len(dof))
    d_list = list(deformation) if len(deformation) >= 6 else list(deformation) + [0.0] * (6 - len(deformation))
    
    invalidate_table_metadata(model)
    return checked_result(model.LinkObj.SetLoadDeformation(
        str(link_name), load_pattern, dof_list, d_list, int(item_type)
    ), context="LinkObj.SetLoadDeformation")


def get_link_load_deformation(
    model,
    link_name: str,
    item_type: LinkLoadItemType = LinkLoadItemType.OBJECT
) -> List[LinkLoadDeformationData]:
    """
    Get link object deformation load.

    Args:
        model: SapModel object
        link_name: Link object name
        item_type: Operation scope
    
    Returns:
        List of LinkLoadDeformationData
    """
    return required_rows(
        "LinkObj.GetLoadDeformation",
        str(link_name),
        lambda: model.LinkObj.GetLoadDeformation(str(link_name), int(item_type)),
        (valid_name, valid_name) + (boolean,) * 6 + (valid_numbers,) * 6,
        lambda name, pattern, *values: LinkLoadDeformationData(
            link_name=name, load_pattern=pattern, dof=values[:6], deformation=values[6:]
        ),
    )


def delete_link_load_deformation(
    model,
    link_name: str,
    load_pattern: str,
    item_type: LinkLoadItemType = LinkLoadItemType.OBJECT
) -> int:
    """
    Delete link object deformation load.

    Args:
        model: SapModel object
        link_name: Link object name
        load_pattern: Load pattern name
        item_type: Operation scope
    
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.LinkObj.DeleteLoadDeformation(str(link_name), load_pattern, int(item_type)), context="LinkObj.DeleteLoadDeformation")


# ==================== gravity load functions ====================

def set_link_load_gravity(
    model,
    link_name: str,
    load_pattern: str,
    x: float = 0.0,
    y: float = 0.0,
    z: float = -1.0,
    replace: bool = True,
    csys: str = "Global",
    item_type: LinkLoadItemType = LinkLoadItemType.OBJECT
) -> int:
    """
    Set link object gravity load.

    Args:
        model: SapModel object
        link_name: Link object name
        load_pattern: Load pattern name
        x: X-direction gravity factor
        y: Y-direction gravity factor
        z: Z-direction gravity factor (default -1)
        replace: `True` replaces existing loads, `False` adds to existing loads
        csys: Coordinate system name
        item_type: Operation scope

    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.LinkObj.SetLoadGravity(
        str(link_name), load_pattern, x, y, z, replace, csys, int(item_type)
    ), context="LinkObj.SetLoadGravity")


def get_link_load_gravity(
    model,
    link_name: str,
    item_type: LinkLoadItemType = LinkLoadItemType.OBJECT
) -> List[LinkLoadGravityData]:
    """
    Get link object gravity load.

    Args:
        model: SapModel object
        link_name: Link object name
        item_type: Operation scope
    
    Returns:
        List of LinkLoadGravityData
    """
    return required_rows(
        "LinkObj.GetLoadGravity",
        str(link_name),
        lambda: model.LinkObj.GetLoadGravity(str(link_name), int(item_type)),
        (valid_name, valid_name, valid_name, valid_numbers, valid_numbers, valid_numbers),
        lambda name, pattern, csys, x, y, z: LinkLoadGravityData(
            link_name=name, load_pattern=pattern, csys=csys, x=x, y=y, z=z
        ),
    )


def delete_link_load_gravity(
    model,
    link_name: str,
    load_pattern: str,
    item_type: LinkLoadItemType = LinkLoadItemType.OBJECT
) -> int:
    """
    Delete link object gravity load.

    Args:
        model: SapModel object
        link_name: Link object name
        load_pattern: Load pattern name
        item_type: Operation scope
    
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.LinkObj.DeleteLoadGravity(str(link_name), load_pattern, int(item_type)), context="LinkObj.DeleteLoadGravity")


# ==================== target-force load functions ====================

def set_link_load_target_force(
    model,
    link_name: str,
    load_pattern: str,
    dof: Tuple[bool, ...],
    force: Tuple[float, ...],
    relative_dist: Tuple[float, ...],
    item_type: LinkLoadItemType = LinkLoadItemType.OBJECT
) -> int:
    """
    Set link object target-force load.

    Args:
        model: SapModel object
        link_name: Link object name
        load_pattern: Load pattern name
        dof: Whether each DOF has target force (P, V2, V3, T, M2, M3)
        force: Target force values (P [F], V2 [F], V3 [F], T [FL], M2 [FL], M3 [FL])
        relative_dist: Relative distance along element (0-1) per DOF
        item_type: Operation scope

    Returns:
        `0` on success
    """
    dof_list = list(dof) if len(dof) >= 6 else list(dof) + [False] * (6 - len(dof))
    f_list = list(force) if len(force) >= 6 else list(force) + [0.0] * (6 - len(force))
    rd_list = list(relative_dist) if len(relative_dist) >= 6 else list(relative_dist) + [0.5] * (6 - len(relative_dist))
    
    invalidate_table_metadata(model)
    return checked_result(model.LinkObj.SetLoadTargetForce(
        str(link_name), load_pattern, dof_list, f_list, rd_list, int(item_type)
    ), context="LinkObj.SetLoadTargetForce")


def get_link_load_target_force(
    model,
    link_name: str,
    item_type: LinkLoadItemType = LinkLoadItemType.OBJECT
) -> List[LinkLoadTargetForceData]:
    """
    Get link object target-force load.

    Args:
        model: SapModel object
        link_name: Link object name
        item_type: Operation scope
    
    Returns:
        List of LinkLoadTargetForceData
    """
    return required_rows(
        "LinkObj.GetLoadTargetForce",
        str(link_name),
        lambda: model.LinkObj.GetLoadTargetForce(str(link_name), int(item_type)),
        (valid_name, valid_name) + (boolean,) * 6 + (valid_numbers,) * 12,
        lambda name, pattern, *values: LinkLoadTargetForceData(
            link_name=name,
            load_pattern=pattern,
            dof=values[:6],
            force=values[6:12],
            relative_dist=values[12:],
        ),
    )


def delete_link_load_target_force(
    model,
    link_name: str,
    load_pattern: str,
    item_type: LinkLoadItemType = LinkLoadItemType.OBJECT
) -> int:
    """
    Delete link object target-force load.

    Args:
        model: SapModel object
        link_name: Link object name
        load_pattern: Load pattern name
        item_type: Operation scope
    
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.LinkObj.DeleteLoadTargetForce(str(link_name), load_pattern, int(item_type)), context="LinkObj.DeleteLoadTargetForce")
