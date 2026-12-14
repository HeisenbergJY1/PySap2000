# -*- coding: utf-8 -*-
"""
property.py - Link property-assignment helpers.

Helpers for assigning properties at the `LinkObj` level rather than defining
`PropLink` properties.

SAP2000 API:
- LinkObj.SetProperty(Name, PropName, ItemType)
- LinkObj.GetProperty(Name, PropName)
- LinkObj.SetPropertyFD(Name, PropName, ItemType)
- LinkObj.GetPropertyFD(Name, PropName)
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import com_ret, required_values, text


from typing import Optional, Tuple
from .enums import LinkItemType


def set_link_property(
    model,
    link_name: str,
    property_name: str,
    item_type: LinkItemType = LinkItemType.OBJECT
) -> int:
    """
    Assign a link property.
    
    Args:
        model: `SapModel` object
        link_name: Link object name
        property_name: Link property name
        item_type: Item scope
    
    Returns:
        `0` on success
    
    Example:
        set_link_property(model, "1", "Linear1")
    """
    invalidate_table_metadata(model)
    return com_ret(model.LinkObj.SetProperty(str(link_name), property_name, int(item_type)), context="LinkObj.SetProperty")


def get_link_property(model, link_name: str) -> str:
    """
    Return the assigned link property name.
    
    Args:
        model: `SapModel` object
        link_name: Link object name
    
    Returns:
        Property name
    """
    name = str(link_name)
    return required_values("LinkObj.GetProperty", name, lambda: model.LinkObj.GetProperty(name, ""), text)[0]


def set_link_property_fd(
    model,
    link_name: str,
    property_name: Optional[str],
    item_type: LinkItemType = LinkItemType.OBJECT
) -> int:
    """
    Assign a frequency-dependent property to a link.
    
    Args:
        model: `SapModel` object
        link_name: Link object name
        property_name: Frequency-dependent property name; `None` clears it
        item_type: Item scope
    
    Returns:
        `0` on success
    """
    if property_name is None:
        property_name = "None"
    invalidate_table_metadata(model)
    return com_ret(model.LinkObj.SetPropertyFD(str(link_name), property_name, int(item_type)), context="LinkObj.SetPropertyFD")


def get_link_property_fd(model, link_name: str) -> Optional[str]:
    """
    Return the frequency-dependent property name for a link.
    
    Args:
        model: `SapModel` object
        link_name: Link object name
    
    Returns:
        Frequency-dependent property name, or `None`
    """
    name = str(link_name)
    value, = required_values("LinkObj.GetPropertyFD", name, lambda: model.LinkObj.GetPropertyFD(name, ""), text)
    return value if value and value != "None" else None


def get_link_property_info(model, link_name: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Return both standard and frequency-dependent property information.
    
    Args:
        model: `SapModel` object
        link_name: Link object name
    
    Returns:
        Tuple `(property_name, fd_property_name)`
    """
    prop = get_link_property(model, link_name)
    fd_prop = get_link_property_fd(model, link_name)
    return (prop, fd_prop)
