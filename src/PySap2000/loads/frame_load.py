# -*- coding: utf-8 -*-
"""
frame_load.py - Frame loads

Includes:
- Enums: FrameLoadType, FrameLoadDirection, FrameLoadItemType
- Dataclasses: FrameLoadDistributedData, FrameLoadPointData
- Functions: set_frame_load_distributed, get_frame_load_distributed, ...

SAP2000 API:
- FrameObj.SetLoadDistributed / GetLoadDistributed / DeleteLoadDistributed
- FrameObj.SetLoadPoint / GetLoadPoint / DeleteLoadPoint
"""

from PySap2000._mutation import invalidate_table_metadata
from PySap2000.utils.validation import validate_coordinate, validate_object_name
from ._verification import validate_frame_load, verified_load

from PySap2000.com_helper import com_ret, required_rows, valid_name, valid_numbers
from ._validation import integer


from dataclasses import dataclass
from typing import List
from enum import IntEnum



# ==================== Enums ====================

class FrameLoadType(IntEnum):
    """Frame load type."""
    FORCE = 1   # Force (F/L or F)
    MOMENT = 2  # Moment (FL/L or FL)


class FrameLoadDirection(IntEnum):
    """
    Frame load direction.

    1-3: Local coordinate system (CSys="Local")
    4-6: Global coordinate system direction
    7-9: Projected direction
    10-11: Gravity direction
    """
    LOCAL_1 = 1                 # Local-1 axis (only CSys=Local)
    LOCAL_2 = 2                 # Local-2 axis (only CSys=Local)
    LOCAL_3 = 3                 # Local-3 axis (only CSys=Local)
    GLOBAL_X = 4                # Global-X direction
    GLOBAL_Y = 5                # Global-Y direction
    GLOBAL_Z = 6                # Global-Z direction
    PROJECTED_GLOBAL_X = 7      # Projected global-X direction
    PROJECTED_GLOBAL_Y = 8      # Projected global-Y direction
    PROJECTED_GLOBAL_Z = 9      # Projected global-Z direction
    GRAVITY = 10                # Gravity direction (negative global Z)
    PROJECTED_GRAVITY = 11      # Projected gravity direction


class FrameLoadItemType(IntEnum):
    """Load assignment target type."""
    OBJECT = 0              # Single object
    GROUP = 1               # Group
    SELECTED_OBJECTS = 2    # Selected objects


# ==================== Dataclasses ====================

@dataclass
class FrameLoadDistributedData:
    """Frame distributed load data (returned by getter methods)."""
    frame_name: str = ""
    load_pattern: str = ""
    load_type: int = 1      # 1=Force, 2=Moment
    direction: int = 10     # Default gravity direction
    dist1: float = 0.0
    dist2: float = 1.0
    val1: float = 0.0
    val2: float = 0.0
    csys: str = "Global"
    rel_dist: bool = False  # GetLoad* returns absolute Dist columns, not the input mode.


@dataclass
class FrameLoadPointData:
    """Frame point load data (returned by getter methods)."""
    frame_name: str = ""
    load_pattern: str = ""
    load_type: int = 1      # 1=Force, 2=Moment
    direction: int = 10     # Default gravity direction
    dist: float = 0.5
    value: float = 0.0
    csys: str = "Global"
    rel_dist: bool = False  # GetLoad* returns absolute Dist columns, not the input mode.


# ==================== Distributed load functions ====================

def set_frame_load_distributed(
    model,
    frame_name: str,
    load_pattern: str,
    val1: float,
    val2: float = None,
    load_type: FrameLoadType = FrameLoadType.FORCE,
    direction: FrameLoadDirection = FrameLoadDirection.GRAVITY,
    dist1: float = 0.0,
    dist2: float = 1.0,
    csys: str = "Global",
    rel_dist: bool = True,
    replace: bool = True,
    item_type: FrameLoadItemType = FrameLoadItemType.OBJECT,
    *, verify: bool = False,
) -> int:
    """
    Set frame distributed load.

    Args:
        model: SapModel object
        frame_name: Frame name
        load_pattern: Load pattern name
        val1: Start load value [F/L] or [FL/L]
        val2: End load value. If `None`, uses `val1` (uniform load).
        load_type: Load type (`FORCE` for force, `MOMENT` for moment)
        direction: Load direction (`GRAVITY`, `GLOBAL_X/Y/Z`, `LOCAL_1/2/3`)
        dist1: Start distance (relative `0-1` or absolute)
        dist2: End distance (relative `0-1` or absolute)
        csys: Coordinate system name
        rel_dist: `True` for relative distance, `False` for absolute distance
        replace: `True` replaces existing loads, `False` adds to existing loads
        item_type: Operation scope
        verify: Read back the complete load family for one object.

    Returns:
        `0` on success

    Example:
        # Full-length uniform load: 10 kN/m (gravity direction)
        set_frame_load_distributed(model, "1", "DEAD", 10)
        
        # Triangular load: 0-20 kN/m
        set_frame_load_distributed(model, "1", "LIVE", 0, 20)
        
        # Partial uniform load (`0.2-0.8` range)
        set_frame_load_distributed(model, "1", "DEAD", 15, 15, dist1=0.2, dist2=0.8)
    """
    if val2 is None:
        val2 = val1

    def write():
        return model.FrameObj.SetLoadDistributed(
            str(frame_name), load_pattern, int(load_type), int(direction),
            dist1, dist2, val1, val2, csys, rel_dist, replace, int(item_type)
        )

    if verify:
        validate_frame_load(load_type, direction, csys, rel_dist, dist1, dist2)
        validate_coordinate(val1, "val1")
        validate_coordinate(val2, "val2")
        expected = FrameLoadDistributedData(validate_object_name(frame_name), load_pattern, load_type, direction,
                                            dist1, dist2, val1, val2, csys, rel_dist)
        return verified_load(
            model, item_type, replace, "FrameObj.SetLoadDistributed", expected,
            lambda m, name: _read_frame_load_distributed(m, name, FrameLoadItemType.OBJECT, rel_dist), write,
        )
    invalidate_table_metadata(model)
    return com_ret(write(), context="FrameObj.SetLoadDistributed")


def get_frame_load_distributed(
    model,
    frame_name: str,
    item_type: FrameLoadItemType = FrameLoadItemType.OBJECT
) -> List[FrameLoadDistributedData]:
    """
    Get frame distributed loads.

    Args:
        model: SapModel object
        frame_name: Frame name
        item_type: Operation scope
    
    Returns:
        List of `FrameLoadDistributedData` objects
    
    Example:
        loads = get_frame_load_distributed(model, "1")
        for load in loads:
            print(f"{load.load_pattern}: {load.val1} - {load.val2}")
    """
    return _read_frame_load_distributed(model, frame_name, item_type, False)


def _read_frame_load_distributed(model, frame_name, item_type, relative):
    # Verification compares the native RD columns for relative input.
    # Public getters keep reporting absolute Dist columns.
    return required_rows(
        "FrameObj.GetLoadDistributed",
        str(frame_name),
        lambda: model.FrameObj.GetLoadDistributed(
            str(frame_name), 0, [], [], [], [], [], [], [], [], [], [], [], int(item_type)
        ),
        (
            valid_name, valid_name, integer, valid_name, integer,
            valid_numbers, valid_numbers, valid_numbers, valid_numbers, valid_numbers, valid_numbers,
        ),
        lambda name, pattern, kind, csys, direction, rd1, rd2, dist1, dist2, v1, v2: FrameLoadDistributedData(
            frame_name=name,
            load_pattern=pattern,
            load_type=kind,
            csys=csys,
            direction=direction,
            dist1=rd1 if relative else dist1,
            dist2=rd2 if relative else dist2,
            val1=v1,
            val2=v2,
            rel_dist=relative,
        ),
    )


def delete_frame_load_distributed(
    model,
    frame_name: str,
    load_pattern: str,
    item_type: FrameLoadItemType = FrameLoadItemType.OBJECT
) -> int:
    """
    Delete frame distributed load.

    Args:
        model: SapModel object
        frame_name: Frame name
        load_pattern: Load pattern name
        item_type: Operation scope
    
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.FrameObj.DeleteLoadDistributed(str(frame_name), load_pattern, int(item_type)), context="FrameObj.DeleteLoadDistributed")


# ==================== Point load functions ====================

def set_frame_load_point(
    model,
    frame_name: str,
    load_pattern: str,
    value: float,
    load_type: FrameLoadType = FrameLoadType.FORCE,
    direction: FrameLoadDirection = FrameLoadDirection.GRAVITY,
    dist: float = 0.5,
    csys: str = "Global",
    rel_dist: bool = True,
    replace: bool = True,
    item_type: FrameLoadItemType = FrameLoadItemType.OBJECT,
    *, verify: bool = False,
) -> int:
    """
    Set frame point load.

    Args:
        model: SapModel object
        frame_name: Frame name
        load_pattern: Load pattern name
        value: Load value `[F]` or `[FL]`
        load_type: Load type (`FORCE` for force, `MOMENT` for moment)
        direction: Load direction
        dist: Load location distance (relative `0-1` or absolute)
        csys: Coordinate system name
        rel_dist: `True` for relative distance, `False` for absolute distance
        replace: `True` replaces existing loads, `False` adds to existing loads
        item_type: Operation scope
        verify: Read back the complete load family for one object.
    
    Returns:
        `0` on success
    
    Example:
        # Midspan point load: 100 kN (gravity direction)
        set_frame_load_point(model, "1", "LIVE", 100)
        
        # Point load at one-third span
        set_frame_load_point(model, "1", "LIVE", 50, dist=0.333)
    """

    def write():
        return model.FrameObj.SetLoadPoint(
            str(frame_name), load_pattern, int(load_type), int(direction),
            dist, value, csys, rel_dist, replace, int(item_type)
        )

    if verify:
        validate_frame_load(load_type, direction, csys, rel_dist, dist)
        validate_coordinate(value, "value")
        expected = FrameLoadPointData(validate_object_name(frame_name), load_pattern, load_type, direction,
                                      dist, value, csys, rel_dist)
        return verified_load(
            model, item_type, replace, "FrameObj.SetLoadPoint", expected,
            lambda m, name: _read_frame_load_point(m, name, FrameLoadItemType.OBJECT, rel_dist), write,
        )
    invalidate_table_metadata(model)
    return com_ret(write(), context="FrameObj.SetLoadPoint")


def get_frame_load_point(
    model,
    frame_name: str,
    item_type: FrameLoadItemType = FrameLoadItemType.OBJECT
) -> List[FrameLoadPointData]:
    """
    Get frame point loads.

    Args:
        model: SapModel object
        frame_name: Frame name
        item_type: Operation scope
    
    Returns:
        List of `FrameLoadPointData` objects
    """
    return _read_frame_load_point(model, frame_name, item_type, False)


def _read_frame_load_point(model, frame_name, item_type, relative):
    # Verification compares the native RD columns for relative input.
    # Public getters keep reporting absolute Dist columns.
    return required_rows(
        "FrameObj.GetLoadPoint",
        str(frame_name),
        lambda: model.FrameObj.GetLoadPoint(
            str(frame_name), 0, [], [], [], [], [], [], [], [], int(item_type)
        ),
        (valid_name, valid_name, integer, valid_name, integer, valid_numbers, valid_numbers, valid_numbers),
        lambda name, pattern, kind, csys, direction, rd, dist, value: FrameLoadPointData(
            frame_name=name,
            load_pattern=pattern,
            load_type=kind,
            csys=csys,
            direction=direction,
            dist=rd if relative else dist,
            value=value,
            rel_dist=relative,
        ),
    )


def delete_frame_load_point(
    model,
    frame_name: str,
    load_pattern: str,
    item_type: FrameLoadItemType = FrameLoadItemType.OBJECT
) -> int:
    """
    Delete frame point load.

    Args:
        model: SapModel object
        frame_name: Frame name
        load_pattern: Load pattern name
        item_type: Operation scope
    
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.FrameObj.DeleteLoadPoint(str(frame_name), load_pattern, int(item_type)), context="FrameObj.DeleteLoadPoint")
