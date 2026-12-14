# -*- coding: utf-8 -*-
"""
panel_zone.py - Panel-zone helpers.

Helpers for assigning and querying beam-column joint panel zones.

SAP2000 API:
- PointObj.SetPanelZone / GetPanelZone / DeletePanelZone
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import com_ret, integer, required_values, text, valid_numbers


from .enums import (
    ItemType, 
    PanelZonePropType, 
    PanelZoneConnectivity, 
    PanelZoneLocalAxisFrom
)
from .data_classes import PanelZoneData


def set_point_panel_zone(
    model,
    point_name: str,
    prop_type: PanelZonePropType = PanelZonePropType.ELASTIC_FROM_COLUMN,
    thickness: float = 0.0,
    k1: float = 0.0,
    k2: float = 0.0,
    link_prop: str = "",
    connectivity: PanelZoneConnectivity = PanelZoneConnectivity.BEAMS_TO_OTHER,
    local_axis_from: PanelZoneLocalAxisFrom = PanelZoneLocalAxisFrom.FROM_COLUMN,
    local_axis_angle: float = 0.0,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Assign a panel zone to a point.

    Panel zones are used to model shear deformation in beam-column joints.
    
    Args:
        model: `SapModel` object
        point_name: Point name
        prop_type: Property type
            - `ELASTIC_FROM_COLUMN`: derive elastic stiffness from the column section
            - `ELASTIC_FROM_COLUMN_DOUBLER`: derive it from the column plus doubler plate
            - `FROM_SPRING_STIFFNESS`: specify spring stiffness explicitly
            - `FROM_LINK_PROPERTY`: use a link property
        thickness: Doubler-plate thickness [L]
        k1: Spring stiffness 1
        k2: Spring stiffness 2
        link_prop: Link property name
        connectivity: Connectivity type
        local_axis_from: Local-axis source
        local_axis_angle: Local-axis angle [deg]
        item_type: Item scope
    
    Returns:
        `0` on success
    
    Example:
        # Derive panel-zone stiffness from the column section
        set_point_panel_zone(model, "5", PanelZonePropType.ELASTIC_FROM_COLUMN)
        
        # Use a doubler plate
        set_point_panel_zone(
            model, "5", 
            PanelZonePropType.ELASTIC_FROM_COLUMN_DOUBLER,
            thickness=0.01  # 10 mm doubler plate
        )
    """
    invalidate_table_metadata(model)
    return com_ret(model.PointObj.SetPanelZone(
        str(point_name),
        prop_type,
        thickness,
        k1,
        k2,
        link_prop,
        connectivity,
        local_axis_from,
        local_axis_angle,
        item_type
    ), context="PointObj.SetPanelZone")


def get_point_panel_zone(
    model,
    point_name: str
) -> PanelZoneData:
    """
    Return panel-zone settings for a point.
    
    Args:
        model: `SapModel` object
        point_name: Point name
    
    Returns:
        `PanelZoneData`
    
    Example:
        pz = get_point_panel_zone(model, "5")
        if pz:
            print(f"Panel-zone type: {pz.prop_type}")
    """
    name = str(point_name)
    v = required_values("PointObj.GetPanelZone", name, lambda: model.PointObj.GetPanelZone(name),
                        integer, valid_numbers, valid_numbers, valid_numbers, text, integer, integer, valid_numbers)
    return PanelZoneData(prop_type=PanelZonePropType(v[0]), thickness=v[1], k1=v[2], k2=v[3], link_prop=v[4],
                         connectivity=PanelZoneConnectivity(v[5]), local_axis_from=PanelZoneLocalAxisFrom(v[6]),
                         local_axis_angle=v[7])


def delete_point_panel_zone(
    model,
    point_name: str,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Delete the panel-zone assignment from a point.
    
    Args:
        model: `SapModel` object
        point_name: Point name
        item_type: Item scope
    
    Returns:
        `0` on success
    
    Example:
        delete_point_panel_zone(model, "5")
    """
    invalidate_table_metadata(model)
    return com_ret(model.PointObj.DeletePanelZone(str(point_name), item_type), context="PointObj.DeletePanelZone")


def has_point_panel_zone(
    model,
    point_name: str
) -> bool:
    """
    Check whether a point has panel-zone data assigned.
    
    Args:
        model: `SapModel` object
        point_name: Point name
    
    Returns:
        `True` if panel-zone data exists, otherwise `False`
    """
    return get_point_panel_zone(model, point_name) is not None
