# -*- coding: utf-8 -*-
"""
area_load.py - Area-object loads

Includes:
- Enums: AreaLoadDir, AreaTempLoadType, AreaStrainComponent, AreaWindPressureType, AreaDistType, AreaLoadItemType
- Dataclasses: AreaLoadGravity, AreaLoadUniform, AreaLoadSurfacePressure, AreaLoadTemperature, 
          AreaLoadPorePressure, AreaLoadStrain, AreaLoadRotate, AreaLoadUniformToFrame, AreaLoadWindPressure
- Functions: set_area_load_xxx, get_area_load_xxx, delete_area_load_xxx

SAP2000 API:
- AreaObj.SetLoadGravity / GetLoadGravity / DeleteLoadGravity
- AreaObj.SetLoadUniform / GetLoadUniform / DeleteLoadUniform
- AreaObj.SetLoadSurfacePressure / GetLoadSurfacePressure / DeleteLoadSurfacePressure
- AreaObj.SetLoadTemperature / GetLoadTemperature / DeleteLoadTemperature
- AreaObj.SetLoadPorePressure / GetLoadPorePressure / DeleteLoadPorePressure
- AreaObj.SetLoadStrain / GetLoadStrain / DeleteLoadStrain
- AreaObj.SetLoadRotate / GetLoadRotate / DeleteLoadRotate
- AreaObj.SetLoadUniformToFrame / GetLoadUniformToFrame / DeleteLoadUniformToFrame
- AreaObj.SetLoadWindPressure_1 / GetLoadWindPressure_1 / DeleteLoadWindPressure
"""

from PySap2000._mutation import invalidate_table_metadata
from PySap2000.utils.validation import validate_coordinate, validate_object_name
from ._verification import check_distribution, validate_load_direction, validate_surface_pressure, verified_load

from PySap2000.com_helper import com_ret, required_rows, valid_name, valid_numbers
from ._validation import integer, text_value


from dataclasses import dataclass
from typing import List
from enum import IntEnum



# ==================== Enums ====================

class AreaLoadDir(IntEnum):
    """Area object load direction."""
    LOCAL_1 = 1
    LOCAL_2 = 2
    LOCAL_3 = 3
    GLOBAL_X = 4
    GLOBAL_Y = 5
    GLOBAL_Z = 6
    PROJECTED_X = 7
    PROJECTED_Y = 8
    PROJECTED_Z = 9
    GRAVITY = 10
    PROJECTED_GRAVITY = 11


class AreaTempLoadType(IntEnum):
    """Area object temperature load type."""
    TEMPERATURE = 1
    TEMPERATURE_GRADIENT = 3


class AreaStrainComponent(IntEnum):
    """Area object strain component."""
    STRAIN_11 = 1
    STRAIN_22 = 2
    STRAIN_12 = 3
    CURVATURE_11 = 4
    CURVATURE_22 = 5
    CURVATURE_12 = 6


class AreaWindPressureType(IntEnum):
    """Area object wind pressure type."""
    FROM_CP = 1
    FROM_CODE = 2


class AreaDistType(IntEnum):
    """Area load distribution type."""
    ONE_WAY = 1
    TWO_WAY = 2


class AreaLoadItemType(IntEnum):
    """Load assignment target type."""
    OBJECT = 0              # Single object
    GROUP = 1               # Group
    SELECTED_OBJECTS = 2    # Selected objects


# ==================== Dataclasses ====================

@dataclass
class AreaLoadGravity:
    """Area gravity load data."""
    area_name: str = ""
    load_pattern: str = ""
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    csys: str = "Global"


@dataclass
class AreaLoadUniform:
    """Area uniform load data."""
    area_name: str = ""
    load_pattern: str = ""
    value: float = 0.0
    direction: AreaLoadDir = AreaLoadDir.GRAVITY
    csys: str = "Global"


@dataclass
class AreaLoadSurfacePressure:
    """Area surface pressure load data."""
    area_name: str = ""
    load_pattern: str = ""
    face: int = -1
    value: float = 0.0
    pattern_name: str = ""


@dataclass
class AreaLoadTemperature:
    """Area temperature load data."""
    area_name: str = ""
    load_pattern: str = ""
    load_type: AreaTempLoadType = AreaTempLoadType.TEMPERATURE
    value: float = 0.0
    pattern_name: str = ""


@dataclass
class AreaLoadPorePressure:
    """Area pore pressure load data."""
    area_name: str = ""
    load_pattern: str = ""
    value: float = 0.0
    pattern_name: str = ""


@dataclass
class AreaLoadStrain:
    """Area strain load data."""
    area_name: str = ""
    load_pattern: str = ""
    component: AreaStrainComponent = AreaStrainComponent.STRAIN_11
    value: float = 0.0
    pattern_name: str = ""


@dataclass
class AreaLoadRotate:
    """Area rotation load data."""
    area_name: str = ""
    load_pattern: str = ""
    value: float = 0.0


@dataclass
class AreaLoadUniformToFrame:
    """Area uniform load transferred to frame data."""
    area_name: str = ""
    load_pattern: str = ""
    value: float = 0.0
    direction: AreaLoadDir = AreaLoadDir.GRAVITY
    dist_type: AreaDistType = AreaDistType.TWO_WAY
    csys: str = "Global"


@dataclass
class AreaLoadWindPressure:
    """Area wind pressure load data."""
    area_name: str = ""
    load_pattern: str = ""
    wind_pressure_type: AreaWindPressureType = AreaWindPressureType.FROM_CP
    cp: float = 0.0
    # 1: joints; 2: frames one-way; 3: frames two-way (native DistributionType).
    distribution_type: int = 1


# ==================== gravity load functions ====================

def set_area_load_gravity(
    model,
    area_name: str,
    load_pattern: str,
    x: float = 0.0,
    y: float = 0.0,
    z: float = -1.0,
    replace: bool = True,
    csys: str = "Global",
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Set area object gravity load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetLoadGravity(
        str(area_name), load_pattern, x, y, z, replace, csys, int(item_type)
    ), context="AreaObj.SetLoadGravity")


def get_area_load_gravity(
    model,
    area_name: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> List[AreaLoadGravity]:
    """Get area object gravity load."""
    return required_rows(
        "AreaObj.GetLoadGravity",
        str(area_name),
        lambda: model.AreaObj.GetLoadGravity(str(area_name), 0, [], [], [], [], [], [], int(item_type)),
        (valid_name, valid_name, valid_name, valid_numbers, valid_numbers, valid_numbers),
        lambda name, pattern, csys, x, y, z: AreaLoadGravity(
            area_name=name, load_pattern=pattern, csys=csys, x=x, y=y, z=z
        ),
    )


def delete_area_load_gravity(
    model,
    area_name: str,
    load_pattern: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Delete area object gravity load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.DeleteLoadGravity(str(area_name), load_pattern, int(item_type)), context="AreaObj.DeleteLoadGravity")


# ==================== uniform load functions ====================

def set_area_load_uniform(
    model,
    area_name: str,
    load_pattern: str,
    value: float,
    direction: AreaLoadDir = AreaLoadDir.GRAVITY,
    replace: bool = True,
    csys: str = "Global",
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT,
    *, verify: bool = False,
) -> int:
    """Set area object uniform load."""

    def write():
        return model.AreaObj.SetLoadUniform(
            str(area_name), load_pattern, value, int(direction), replace, csys, int(item_type)
        )

    if verify:
        validate_load_direction(direction, csys)
        validate_coordinate(value, "value")
        expected = AreaLoadUniform(validate_object_name(area_name), load_pattern, value, direction, csys)
        return verified_load(
            model, item_type, replace, "AreaObj.SetLoadUniform", expected,
            get_area_load_uniform, write,
        )
    invalidate_table_metadata(model)
    return com_ret(write(), context="AreaObj.SetLoadUniform")


def get_area_load_uniform(
    model,
    area_name: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> List[AreaLoadUniform]:
    """Get area object uniform load."""
    return required_rows(
        "AreaObj.GetLoadUniform",
        str(area_name),
        lambda: model.AreaObj.GetLoadUniform(str(area_name), 0, [], [], [], [], [], int(item_type)),
        (valid_name, valid_name, valid_name, integer, valid_numbers),
        lambda name, pattern, csys, direction, value: AreaLoadUniform(
            area_name=name, load_pattern=pattern, csys=csys, direction=AreaLoadDir(direction), value=value
        ),
    )


def delete_area_load_uniform(
    model,
    area_name: str,
    load_pattern: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Delete area object uniform load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.DeleteLoadUniform(str(area_name), load_pattern, int(item_type)), context="AreaObj.DeleteLoadUniform")


# ==================== surface-pressure load functions ====================

def set_area_load_surface_pressure(
    model,
    area_name: str,
    load_pattern: str,
    face: int,
    value: float,
    pattern_name: str = "",
    replace: bool = True,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT,
    *, verify: bool = False,
) -> int:
    """Set area object surface-pressure load (face: -1=bottom face, -2=top face)."""

    def write():
        return model.AreaObj.SetLoadSurfacePressure(
            str(area_name), load_pattern, face, value, pattern_name, replace, int(item_type)
        )

    if verify:
        validate_surface_pressure(face, pattern_name)
        validate_coordinate(value, "value")
        expected = AreaLoadSurfacePressure(validate_object_name(area_name), load_pattern, face, value, pattern_name)
        return verified_load(
            model, item_type, replace, "AreaObj.SetLoadSurfacePressure", expected,
            get_area_load_surface_pressure, write,
        )
    invalidate_table_metadata(model)
    return com_ret(write(), context="AreaObj.SetLoadSurfacePressure")


def get_area_load_surface_pressure(
    model,
    area_name: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> List[AreaLoadSurfacePressure]:
    """Get area object surface-pressure load."""
    return required_rows(
        "AreaObj.GetLoadSurfacePressure",
        str(area_name),
        lambda: model.AreaObj.GetLoadSurfacePressure(str(area_name), 0, [], [], [], [], [], int(item_type)),
        (valid_name, valid_name, integer, valid_numbers, text_value),
        lambda name, pattern, face, value, joint_pattern: AreaLoadSurfacePressure(
            area_name=name, load_pattern=pattern, face=face, value=value, pattern_name=joint_pattern
        ),
    )


def delete_area_load_surface_pressure(
    model,
    area_name: str,
    load_pattern: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Delete area object surface-pressure load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.DeleteLoadSurfacePressure(str(area_name), load_pattern, int(item_type)), context="AreaObj.DeleteLoadSurfacePressure")


# ==================== temperature load functions ====================

def set_area_load_temperature(
    model,
    area_name: str,
    load_pattern: str,
    load_type: AreaTempLoadType,
    value: float,
    pattern_name: str = "",
    replace: bool = True,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Set area object temperature load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetLoadTemperature(
        str(area_name), load_pattern, int(load_type), value, pattern_name, replace, int(item_type)
    ), context="AreaObj.SetLoadTemperature")


def get_area_load_temperature(
    model,
    area_name: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> List[AreaLoadTemperature]:
    """Get area object temperature load."""
    return required_rows(
        "AreaObj.GetLoadTemperature",
        str(area_name),
        lambda: model.AreaObj.GetLoadTemperature(str(area_name), 0, [], [], [], [], [], int(item_type)),
        (valid_name, valid_name, integer, valid_numbers, text_value),
        lambda name, pattern, kind, value, joint_pattern: AreaLoadTemperature(
            area_name=name,
            load_pattern=pattern,
            load_type=AreaTempLoadType(kind),
            value=value,
            pattern_name=joint_pattern,
        ),
    )


def delete_area_load_temperature(
    model,
    area_name: str,
    load_pattern: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Delete area object temperature load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.DeleteLoadTemperature(str(area_name), load_pattern, int(item_type)), context="AreaObj.DeleteLoadTemperature")


# ==================== pore-pressure load functions ====================

def set_area_load_pore_pressure(
    model,
    area_name: str,
    load_pattern: str,
    value: float,
    pattern_name: str = "",
    replace: bool = True,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Set area object pore-pressure load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetLoadPorePressure(
        str(area_name), load_pattern, value, pattern_name, replace, int(item_type)
    ), context="AreaObj.SetLoadPorePressure")


def get_area_load_pore_pressure(
    model,
    area_name: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> List[AreaLoadPorePressure]:
    """Get area object pore-pressure load."""
    return required_rows(
        "AreaObj.GetLoadPorePressure",
        str(area_name),
        lambda: model.AreaObj.GetLoadPorePressure(str(area_name), 0, [], [], [], [], int(item_type)),
        (valid_name, valid_name, valid_numbers, text_value),
        lambda name, pattern, value, joint_pattern: AreaLoadPorePressure(
            area_name=name, load_pattern=pattern, value=value, pattern_name=joint_pattern
        ),
    )


def delete_area_load_pore_pressure(
    model,
    area_name: str,
    load_pattern: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Delete area object pore-pressure load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.DeleteLoadPorePressure(str(area_name), load_pattern, int(item_type)), context="AreaObj.DeleteLoadPorePressure")


# ==================== strain load functions ====================

def set_area_load_strain(
    model,
    area_name: str,
    load_pattern: str,
    component: AreaStrainComponent,
    value: float,
    replace: bool = True,
    pattern_name: str = "",
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Set area object strain load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetLoadStrain(
        str(area_name), load_pattern, int(component), value, replace, pattern_name, int(item_type)
    ), context="AreaObj.SetLoadStrain")


def get_area_load_strain(
    model,
    area_name: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> List[AreaLoadStrain]:
    """Get area object strain load."""
    return required_rows(
        "AreaObj.GetLoadStrain",
        str(area_name),
        lambda: model.AreaObj.GetLoadStrain(str(area_name), 0, [], [], [], [], [], int(item_type)),
        (valid_name, valid_name, integer, valid_numbers, text_value),
        lambda name, pattern, component, value, joint_pattern: AreaLoadStrain(
            area_name=name,
            load_pattern=pattern,
            component=AreaStrainComponent(component),
            value=value,
            pattern_name=joint_pattern,
        ),
    )


def delete_area_load_strain(
    model,
    area_name: str,
    load_pattern: str,
    component: AreaStrainComponent,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Delete area object strain load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.DeleteLoadStrain(str(area_name), load_pattern, int(component), int(item_type)), context="AreaObj.DeleteLoadStrain")


# ==================== rotation load functions ====================

def set_area_load_rotate(
    model,
    area_name: str,
    load_pattern: str,
    value: float,
    replace: bool = True,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Set area rotation load (`value`: rotation speed in rad/s)."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetLoadRotate(
        str(area_name), load_pattern, value, replace, int(item_type)
    ), context="AreaObj.SetLoadRotate")


def get_area_load_rotate(
    model,
    area_name: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> List[AreaLoadRotate]:
    """Get area object rotation load."""
    return required_rows(
        "AreaObj.GetLoadRotate",
        str(area_name),
        lambda: model.AreaObj.GetLoadRotate(str(area_name), 0, [], [], [], int(item_type)),
        (valid_name, valid_name, valid_numbers),
        lambda name, pattern, value: AreaLoadRotate(area_name=name, load_pattern=pattern, value=value),
    )


def delete_area_load_rotate(
    model,
    area_name: str,
    load_pattern: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Delete area object rotation load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.DeleteLoadRotate(str(area_name), load_pattern, int(item_type)), context="AreaObj.DeleteLoadRotate")


# ==================== uniform load transferred to frame functions ====================

def set_area_load_uniform_to_frame(
    model,
    area_name: str,
    load_pattern: str,
    value: float,
    direction: AreaLoadDir = AreaLoadDir.GRAVITY,
    dist_type: AreaDistType = AreaDistType.TWO_WAY,
    replace: bool = True,
    csys: str = "Global",
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT,
    *, verify: bool = False,
) -> int:
    """Set area object uniform load transferred to frame."""

    def write():
        return model.AreaObj.SetLoadUniformToFrame(
            str(area_name), load_pattern, value, int(direction), int(dist_type),
            replace, csys, int(item_type)
        )

    if verify:
        validate_load_direction(direction, csys)
        check_distribution(dist_type)
        validate_coordinate(value, "value")
        expected = AreaLoadUniformToFrame(validate_object_name(area_name), load_pattern, value, direction, dist_type, csys)
        return verified_load(
            model, item_type, replace, "AreaObj.SetLoadUniformToFrame", expected,
            get_area_load_uniform_to_frame, write,
        )
    invalidate_table_metadata(model)
    return com_ret(write(), context="AreaObj.SetLoadUniformToFrame")


def get_area_load_uniform_to_frame(
    model,
    area_name: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> List[AreaLoadUniformToFrame]:
    """Get area object uniform load transferred to frame."""
    return required_rows(
        "AreaObj.GetLoadUniformToFrame",
        str(area_name),
        lambda: model.AreaObj.GetLoadUniformToFrame(
            str(area_name), 0, [], [], [], [], [], [], int(item_type)
        ),
        (valid_name, valid_name, valid_name, integer, valid_numbers, integer),
        lambda name, pattern, csys, direction, value, distribution: AreaLoadUniformToFrame(
            area_name=name,
            load_pattern=pattern,
            csys=csys,
            direction=AreaLoadDir(direction),
            value=value,
            dist_type=AreaDistType(distribution),
        ),
    )


def delete_area_load_uniform_to_frame(
    model,
    area_name: str,
    load_pattern: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Delete area object uniform load transferred to frame."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.DeleteLoadUniformToFrame(str(area_name), load_pattern, int(item_type)), context="AreaObj.DeleteLoadUniformToFrame")


# ==================== wind-pressure load functions ====================

def set_area_load_wind_pressure(
    model,
    area_name: str,
    load_pattern: str,
    wind_pressure_type: AreaWindPressureType = AreaWindPressureType.FROM_CP,
    cp: float = 0.0,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Set area object wind-pressure load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetLoadWindPressure_1(
        str(area_name), load_pattern, int(wind_pressure_type), cp, int(item_type)
    ), context="AreaObj.SetLoadWindPressure_1")


def get_area_load_wind_pressure(
    model,
    area_name: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> List[AreaLoadWindPressure]:
    """Get area object wind-pressure load."""
    return required_rows(
        "AreaObj.GetLoadWindPressure_1",
        str(area_name),
        lambda: model.AreaObj.GetLoadWindPressure_1(str(area_name), 0, [], [], [], [], [], int(item_type)),
        (valid_name, valid_name, integer, valid_numbers, integer),
        lambda name, pattern, kind, cp, distribution: AreaLoadWindPressure(
            area_name=name,
            load_pattern=pattern,
            wind_pressure_type=AreaWindPressureType(kind),
            cp=cp,
            distribution_type=distribution,
        ),
    )


def delete_area_load_wind_pressure(
    model,
    area_name: str,
    load_pattern: str,
    item_type: AreaLoadItemType = AreaLoadItemType.OBJECT
) -> int:
    """Delete area object wind-pressure load."""
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.DeleteLoadWindPressure(str(area_name), load_pattern, int(item_type)), context="AreaObj.DeleteLoadWindPressure")
