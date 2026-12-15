# -*- coding: utf-8 -*-
"""
point_load.py - Point loads

Includes:
- Dataclasses: PointLoadForceData, PointLoadDisplData
- Functions: set_point_load_force, get_point_load_force, delete_point_load_force, ...

SAP2000 API:
- PointObj.SetLoadForce / GetLoadForce / DeleteLoadForce
- PointObj.SetLoadDispl / GetLoadDispl / DeleteLoadDispl
"""

from PySap2000._mutation import invalidate_table_metadata
from PySap2000.utils.validation import validate_vector, validate_object_name
from ._verification import verified_load

from PySap2000.com_helper import com_ret, required_rows, valid_name, valid_numbers
from ._validation import integer


from dataclasses import dataclass
from typing import List, Tuple
from enum import IntEnum



# ==================== Enums ====================

class PointLoadItemType(IntEnum):
    """Load assignment target type."""
    OBJECT = 0              # Single object
    GROUP = 1               # Group
    SELECTED_OBJECTS = 2    # Selected objects


# ==================== Dataclasses ====================

@dataclass
class PointLoadForceData:
    """Point force load data (returned by getter methods)."""
    point_name: str = ""
    load_pattern: str = ""
    f1: float = 0.0
    f2: float = 0.0
    f3: float = 0.0
    m1: float = 0.0
    m2: float = 0.0
    m3: float = 0.0
    csys: str = "Global"
    lc_step: int = 0


@dataclass
class PointLoadDisplData:
    """Point displacement load data (returned by getter methods)."""
    point_name: str = ""
    load_pattern: str = ""
    u1: float = 0.0
    u2: float = 0.0
    u3: float = 0.0
    r1: float = 0.0
    r2: float = 0.0
    r3: float = 0.0
    csys: str = "Global"
    lc_step: int = 0


# ==================== Functional API ====================

def set_point_load_force(
    model,
    point_name: str,
    load_pattern: str,
    forces: Tuple[float, float, float, float, float, float],
    replace: bool = False,
    csys: str = "Global",
    item_type: PointLoadItemType = PointLoadItemType.OBJECT,
    *, verify: bool = False,
) -> int:
    """
    Set point force load.

    Args:
        model: SapModel object
        point_name: Point name
        load_pattern: Load pattern name (must already exist)
        forces: Forces and moments `(F1, F2, F3, M1, M2, M3)`
            - F1, F2, F3: Force [F]
            - M1, M2, M3: Moment [FL]
        replace: `True` replaces existing loads, `False` adds to existing loads
        csys: Coordinate system name
        item_type: Operation scope
        verify: Read back the complete load family for one object.
    
    Returns:
        `0` on success
    
    Example:
        set_point_load_force(model, "1", "Dead", (0, 0, -100, 0, 0, 0))
    """
    f_list = validate_vector(forces, 6, "forces")

    def write():
        return model.PointObj.SetLoadForce(
            str(point_name), load_pattern, f_list[:6], replace, csys, int(item_type)
        )

    if verify:
        expected = PointLoadForceData(validate_object_name(point_name), load_pattern, *f_list, csys=csys)
        return verified_load(
            model, item_type, replace, "PointObj.SetLoadForce", expected,
            get_point_load_force, write,
        )
    invalidate_table_metadata(model)
    return com_ret(write(), context="PointObj.SetLoadForce")


def get_point_load_force(
    model,
    point_name: str,
    item_type: PointLoadItemType = PointLoadItemType.OBJECT
) -> List[PointLoadForceData]:
    """
    Get point force loads.

    Args:
        model: SapModel object
        point_name: Point name
        item_type: Operation scope
    
    Returns:
        List of `PointLoadForceData` objects
    
    Example:
        loads = get_point_load_force(model, "1")
        for load in loads:
            print(f"{load.load_pattern}: F3={load.f3}")
    """
    return required_rows(
        "PointObj.GetLoadForce",
        str(point_name),
        lambda: model.PointObj.GetLoadForce(
            str(point_name), 0, [], [], [], [], [], [], [], [], [], [], int(item_type)
        ),
        (
            valid_name,
            valid_name,
            integer,
            valid_name,
            valid_numbers,
            valid_numbers,
            valid_numbers,
            valid_numbers,
            valid_numbers,
            valid_numbers,
        ),
        lambda name, pattern, step, csys, f1, f2, f3, m1, m2, m3: PointLoadForceData(
            point_name=name,
            load_pattern=pattern,
            lc_step=step,
            csys=csys,
            f1=f1,
            f2=f2,
            f3=f3,
            m1=m1,
            m2=m2,
            m3=m3,
        ),
    )


def delete_point_load_force(
    model,
    point_name: str,
    load_pattern: str,
    item_type: PointLoadItemType = PointLoadItemType.OBJECT
) -> int:
    """
    Delete point force load.

    Args:
        model: SapModel object
        point_name: Point name
        load_pattern: Load pattern name
        item_type: Operation scope
    
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.PointObj.DeleteLoadForce(str(point_name), load_pattern, int(item_type)), context="PointObj.DeleteLoadForce")


def set_point_load_displ(
    model,
    point_name: str,
    load_pattern: str,
    displacements: Tuple[float, float, float, float, float, float],
    replace: bool = False,
    csys: str = "Global",
    item_type: PointLoadItemType = PointLoadItemType.OBJECT,
    *, verify: bool = False,
) -> int:
    """
    Set point displacement load (ground displacement / support settlement).

    Args:
        model: SapModel object
        point_name: Point name
        load_pattern: Load pattern name
        displacements: Displacements and rotations `(U1, U2, U3, R1, R2, R3)`
            - U1, U2, U3: Displacement [L]
            - R1, R2, R3: Rotation [rad]
        replace: `True` replaces existing values, `False` accumulates
        csys: Coordinate system name
        item_type: Operation scope
        verify: Read back the complete load family for one object.
    
    Returns:
        `0` on success
    
    Example:
        set_point_load_displ(model, "1", "Settlement", (0, 0, -0.01, 0, 0, 0))
    """
    d_list = list(displacements)
    while not verify and len(d_list) < 6:
        d_list.append(0.0)

    def write():
        return model.PointObj.SetLoadDispl(
            str(point_name), load_pattern, d_list[:6], replace, csys, int(item_type)
        )

    if verify:
        validate_vector(d_list, 6, "displacements")
        expected = PointLoadDisplData(validate_object_name(point_name), load_pattern, *d_list, csys=csys)
        return verified_load(
            model, item_type, replace, "PointObj.SetLoadDispl", expected,
            get_point_load_displ, write,
        )
    invalidate_table_metadata(model)
    return com_ret(write(), context="PointObj.SetLoadDispl")


def get_point_load_displ(
    model,
    point_name: str,
    item_type: PointLoadItemType = PointLoadItemType.OBJECT
) -> List[PointLoadDisplData]:
    """
    Get point displacement loads.

    Args:
        model: SapModel object
        point_name: Point name
        item_type: Operation scope
    
    Returns:
        List of `PointLoadDisplData` objects
    """
    return required_rows(
        "PointObj.GetLoadDispl",
        str(point_name),
        lambda: model.PointObj.GetLoadDispl(
            str(point_name), 0, [], [], [], [], [], [], [], [], [], [], int(item_type)
        ),
        (
            valid_name,
            valid_name,
            integer,
            valid_name,
            valid_numbers,
            valid_numbers,
            valid_numbers,
            valid_numbers,
            valid_numbers,
            valid_numbers,
        ),
        lambda name, pattern, step, csys, u1, u2, u3, r1, r2, r3: PointLoadDisplData(
            point_name=name,
            load_pattern=pattern,
            lc_step=step,
            csys=csys,
            u1=u1,
            u2=u2,
            u3=u3,
            r1=r1,
            r2=r2,
            r3=r3,
        ),
    )


def delete_point_load_displ(
    model,
    point_name: str,
    load_pattern: str,
    item_type: PointLoadItemType = PointLoadItemType.OBJECT
) -> int:
    """
    Delete point displacement load.

    Args:
        model: SapModel object
        point_name: Point name
        load_pattern: Load pattern name
        item_type: Operation scope
    
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.PointObj.DeleteLoadDispl(str(point_name), load_pattern, int(item_type)), context="PointObj.DeleteLoadDispl")
