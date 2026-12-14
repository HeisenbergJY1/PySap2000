# -*- coding: utf-8 -*-
"""
link.py - Link element data object.

Maps to SAP2000 `LinkObj`.

This is a pure data class containing only core CRUD operations.
For extended behavior, use:
- `loads/link_load.py` for loads
- the `link/` package for local axes, properties, and related helpers

API Reference:
    - AddByPoint(Point1, Point2, Name, IsSingleJoint=False, PropName="Default", UserName="") -> Long
    - AddByCoord(xi, yi, zi, xj, yj, zj, Name, IsSingleJoint=False, PropName="Default", UserName="", CSys="Global") -> Long
    - GetPoints(Name, Point1, Point2) -> Long
    - GetProperty(Name, PropName) -> Long
    - GetPropertyFD(Name, PropName) -> Long
    - SetPropertyFD(Name, PropName, ItemType) -> Long
    - GetLocalAxes(Name, Ang, Advanced) -> (Ang, Advanced, ret)
    - SetLocalAxes(Name, Ang, ItemType) -> Long
    - GetLocalAxesAdvanced(Name, Active, AxVectOpt, AxCSys, AxDir[], AxPt[], AxVect[], Plane2, PlVectOpt, PlCSys, PlDir[], PlPt[], PlVect[]) -> Long
    - SetLocalAxesAdvanced(Name, Active, AxVectOpt, AxCSys, AxDir[], AxPt[], AxVect[], Plane2, PlVectOpt, PlCSys, PlDir[], PlPt[], PlVect[], ItemType) -> Long
    - Count() -> Long
    - GetNameList() -> (NumberNames, MyName[], ret)
    - Delete(Name) -> Long
    - GetElm(Name, Elm) -> Long  # Returns a single analysis element name

Usage:
    from PySap2000.structure_core import Link
    from PySap2000.link.enums import LinkType, LinkItemType
    
    # Create a two-joint link
    link = Link(no=1, start_point="1", end_point="2", property_name="Linear1")
    link._create(model)
    
    # Create a grounded single-joint link
    link = Link(no=2, start_point="3", is_single_joint=True, property_name="Spring1")
    link._create(model)
    
    # Fetch a link
    link = Link.get_by_name(model, "1")
"""

from dataclasses import dataclass, field
from typing import ClassVar, List, Optional, Tuple, Union

from PySap2000._creation import creation_names, creation_write, invalidate_creation_names
from PySap2000._names import NameInput, normalize_names
from PySap2000._loaded import LoadedFields, fresh_read
from PySap2000._mutation import invalidate_table_metadata
from PySap2000.batch import CreateSkip
from PySap2000.com_helper import (
    boolean,
    com_ret,
    commit_write,
    propagate_com_error,
    read_groups,
    read_name_list,
    required_fields,
    required_values,
    text,
    valid_name,
)
from PySap2000.contracts import model_operation
from PySap2000.link.enums import AxisVectorOption, LinkDirectionalType, LinkItemType, LinkType
from PySap2000.structure_core._state import fields, guid_state, link_fd_state


@dataclass
class LinkLocalAxesAdvanced:
    """
    Advanced local-axis settings for a link object.
    
    Attributes:
        link_name: Link object name
        active: Whether advanced local axes are active
        ax_vect_opt: Axis vector option (1=coord direction, 2=two joints, 3=user vector)
        ax_csys: Axis coordinate system
        ax_dir: Axis direction array `[primary, secondary]`
        ax_pt: Axis reference points `[pt1, pt2]`
        ax_vect: Axis vector `[x, y, z]`
        plane2: Plane-2 definition (12 or 13)
        pl_vect_opt: Plane vector option
        pl_csys: Plane coordinate system
        pl_dir: Plane direction array `[primary, secondary]`
        pl_pt: Plane reference points `[pt1, pt2]`
        pl_vect: Plane vector `[x, y, z]`
    """
    link_name: str = ""
    active: bool = False
    ax_vect_opt: int = 1
    ax_csys: str = "Global"
    ax_dir: List[int] = field(default_factory=lambda: [0, 0])
    ax_pt: List[str] = field(default_factory=lambda: ["", ""])
    ax_vect: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    plane2: int = 12
    pl_vect_opt: int = 1
    pl_csys: str = "Global"
    pl_dir: List[int] = field(default_factory=lambda: [0, 0])
    pl_pt: List[str] = field(default_factory=lambda: ["", ""])
    pl_vect: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])


@dataclass
class Link(LoadedFields):
    """
    Link element data object.

    Maps to SAP2000 `LinkObj` and is used for springs, dampers,
    isolation bearings, and similar components.
    
    Attributes:
        no: Link identifier or name
        start_point: Start point name (I-End)
        end_point: End point name (J-End); `None` or `""` for single-joint links
        is_single_joint: Whether this is a grounded single-joint link
        property_name: Link property name
        fd_property_name: Frequency-dependent property name, if any
        local_axis_angle: Local axis rotation angle [deg]
        advanced_axes: Whether advanced local-axis parameters are active
        type: Link type
    """
    
    # Required fields
    no: Union[int, str] = None
    
    # Defined by point names
    start_point: Optional[Union[int, str]] = None
    end_point: Optional[Union[int, str]] = None
    
    # Defined by coordinates
    start_x: Optional[float] = None
    start_y: Optional[float] = None
    start_z: Optional[float] = None
    end_x: Optional[float] = None
    end_y: Optional[float] = None
    end_z: Optional[float] = None
    
    # Properties
    property_name: str = ""
    fd_property_name: Optional[str] = None
    type: Optional[LinkType] = None
    directional_type: LinkDirectionalType = LinkDirectionalType.TWO_JOINT
    
    # Single-joint connection flag
    is_single_joint: bool = False
    
    # Local-axis angle
    local_axis_angle: float = 0.0
    advanced_axes: bool = False
    
    # Optional properties
    coordinate_system: str = "Global"
    comment: str = ""
    guid: Optional[str] = None
    
    # Class properties
    _object_type: ClassVar[str] = "LinkObj"
    
    # ==================== Core CRUD methods ====================
    
    def _create(self, model) -> int:
        """
        Create link object in SAP2000.
        
        Returns:
            `0` on success
        """
        from PySap2000.logger import get_logger
        _log = get_logger("link")

        from PySap2000.utils.validation import validate_object_name, validate_line_geometry
        validate_line_geometry(self, single_joint=self.is_single_joint, allow_zero_length=True)

        user_name = validate_object_name(self.no, allow_empty=True)
        prop = self.property_name if self.property_name else "Default"

        # Check whether it already exists
        if user_name:
            try:
                existing = creation_names(model, self._object_type)
                if user_name in existing:
                    _log.warning(f"Link '{user_name}' already exists, skipped")
                    return CreateSkip.ALREADY_EXISTS
            except Exception as _com_exc:
                propagate_com_error(_com_exc, context="structure_core/link.py")
                pass

        # Create by coordinates
        if self.start_x is not None:
            invalidate_table_metadata(model)
            return creation_write(lambda: model.LinkObj.AddByCoord(
                self.start_x, self.start_y or 0, self.start_z or 0,
                self.end_x or 0, self.end_y or 0, self.end_z or 0,
                "", self.is_single_joint, prop, user_name, self.coordinate_system
            ), context="LinkObj.AddByCoord", assign_to=self)
        
        # Create by point names
        if self.start_point is not None:
            point1 = str(self.start_point)
            point2 = str(self.end_point) if self.end_point is not None and self.end_point != "" and not self.is_single_joint else ""
            
            invalidate_table_metadata(model)
            return creation_write(lambda: model.LinkObj.AddByPoint(
                point1, point2, "", self.is_single_joint, prop, user_name
            ), context="LinkObj.AddByPoint", assign_to=self)
        
        from PySap2000.exceptions import LinkError
        raise LinkError("Link creation requires points or coordinates")
    
    @classmethod
    @model_operation(read_only=True)
    def get_basic(cls, model, name: str) -> 'Link':
        """Read only connectivity and property assignment, without optional detail or calculations."""
        return cls(no=name)._get(model, include_details=False)

    @fresh_read
    def _get(self, model, *, include_details: bool = True) -> 'Link':
        """Fetch link-object data from SAP2000"""
        no_str = str(self.no)
        
        start, end = required_fields("LinkObj.GetPoints", no_str, lambda: model.LinkObj.GetPoints(no_str, "", ""),
                                     2, validate=lambda a, b: valid_name(a) and (b is None or isinstance(b, str)))
        prop, = required_fields("LinkObj.GetProperty", no_str, lambda: model.LinkObj.GetProperty(no_str, ""),
                                1, validate=valid_name)
        self.start_point, self.end_point = start, end if end != start else None
        self.is_single_joint = not end or end == start
        self.property_name = prop
        self._mark_loaded("start_point", "end_point", "is_single_joint", "property_name")

        if not include_details:
            return self
        # Get frequency-dependent property
        self._get_property_fd(model)
        
        # Get local-axis angle
        self._get_local_axes(model)
        
        # Get GUID
        self._get_guid(model)
        
        return self
    
    def _delete(self, model) -> int:
        """Delete link object from SAP2000"""
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        return com_ret(model.LinkObj.Delete(str(self.no)), context="LinkObj.Delete")
    
    def _update(self, model) -> int:
        """Update link-object properties."""
        from PySap2000.com_helper import run_write_steps
        no_str = str(self.no)
        steps = []
        if self.property_name:
            invalidate_table_metadata(model)
            steps.append(("SetProperty", lambda: model.LinkObj.SetProperty(no_str, self.property_name)))
        if self.fd_property_name is not None:
            invalidate_table_metadata(model)
            steps.append(("SetPropertyFD", lambda: model.LinkObj.SetPropertyFD(no_str, self.fd_property_name, LinkItemType.OBJECT)))
        if self.local_axis_angle != 0.0:
            invalidate_table_metadata(model)
            steps.append(("SetLocalAxes", lambda: model.LinkObj.SetLocalAxes(no_str, self.local_axis_angle, LinkItemType.OBJECT)))
        return run_write_steps(steps, context=f"Link({no_str}).update")

    # ==================== Internal helper methods ====================
    
    def _get_local_axes(self, model):
        """Get local-axis angle."""
        from PySap2000.link.local_axes import get_link_local_axes
        axes = get_link_local_axes(model, str(self.no))
        self.local_axis_angle, self.advanced_axes = axes.angle, axes.advanced
        self._mark_loaded("local_axis_angle", "advanced_axes")
    
    def _get_property_fd(self, model):
        """Get frequency-dependent property."""
        from PySap2000.link.property import get_link_property_fd
        self.fd_property_name = get_link_property_fd(model, str(self.no))
        self._mark_loaded("fd_property_name")
    
    def _get_guid(self, model):
        """Get GUID"""
        name = str(self.no)
        self.guid, = required_values("LinkObj.GetGUID", name, lambda: model.LinkObj.GetGUID(name, ""), valid_name)
        self._mark_loaded("guid")
    
    # ==================== Static methods ====================
    
    @staticmethod
    def get_count(model) -> int:
        """Get total number of link objects"""
        return model.LinkObj.Count()
    
    @staticmethod
    @model_operation(read_only=True)
    def get_name_list(model) -> List[str]:
        """Get all link-object names"""
        return read_name_list(model, "LinkObj")
    
    @staticmethod
    @model_operation(read_only=True)
    def get_property_name_list(model) -> List[str]:
        """Get all link-property names."""
        return read_name_list(model, "PropLink")

    
    # ==================== Class methods ====================
    
    @classmethod
    def get_by_name(cls, model, name: str) -> 'Link':
        """
        Get link object by name
        
        Example:
            link = Link.get_by_name(model, "1")
            print(f"Properties: {link.property_name}")
        """
        link = cls(no=name)
        link._get(model)
        return link
    
    @classmethod
    def get_all(cls, model, names: Optional[NameInput] = None) -> List['Link']:
        """
        Get all link objects
        
        Example:
            links = Link.get_all(model)
            for lk in links:
                print(f"{lk.no}: {lk.property_name}")
        """
        if names is None:
            names = cls.get_name_list(model)
        return [cls.get_by_name(model, name) for name in normalize_names(names)]
    
    # ==================== Instance methods ====================
    
    def set_property(self, model, property_name: str) -> int:
        """Set link property."""
        api = model.LinkObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.LinkObj.SetProperty(str(self.no), property_name),
                            lambda: fields(api.GetProperty(name), ("property_name",), "GetProperty"), context="LinkObj.SetProperty",
                            expected={"property_name": property_name})
    
    def set_guid(self, model, guid: str) -> int:
        """Set GUID."""
        api = model.LinkObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.LinkObj.SetGUID(str(self.no), guid),
                            lambda: guid_state(api, name), context="LinkObj.SetGUID")
    
    def get_local_axes(self, model) -> Tuple[float, bool]:
        """
        Get local-axis angle.
        
        Returns:
            (angle, advanced) - angle[deg]and whether advanced settings are used
        """
        self._get_local_axes(model)
        return (self.local_axis_angle, self.advanced_axes)
    
    def set_local_axes(
        self, 
        model, 
        angle: float,
        item_type: LinkItemType = LinkItemType.OBJECT
    ) -> int:
        """
        Set local-axis angle.
        
        Args:
            model: SapModel object
            angle: Rotation angle of local-2 and local-3 about positive local-1 [deg]
            item_type: Operation scope
            
        Returns:
            `0` on success
        """
        api = model.LinkObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.LinkObj.SetLocalAxes(str(self.no), angle, int(item_type)),
                            lambda: fields(api.GetLocalAxes(name), ("local_axis_angle", "advanced_axes"), "GetLocalAxes"), context="LinkObj.SetLocalAxes", item_type=item_type,
                            expected={"local_axis_angle": angle})
    
    def get_property_fd(self, model) -> Optional[str]:
        """
        Get frequency-dependent property.
        
        Returns:
            Frequency-dependent property name, or `None` if not set
        """
        self._get_property_fd(model)
        return self.fd_property_name
    
    def set_property_fd(
        self, 
        model, 
        prop_name: Optional[str],
        item_type: LinkItemType = LinkItemType.OBJECT
    ) -> int:
        """
        Set frequency-dependent property.
        
        Args:
            model: SapModel object
            prop_name: Frequency-dependent property name; `None` or `"None"` clears it
            item_type: Operation scope
            
        Returns:
            `0` on success
        """
        prop_name = "None" if prop_name is None else prop_name
        api = model.LinkObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.LinkObj.SetPropertyFD(str(self.no), prop_name, int(item_type)),
                            lambda: link_fd_state(api, name), context="LinkObj.SetPropertyFD", item_type=item_type,
                            expected={"fd_property_name": None if prop_name == "None" else prop_name})

    
    # ==================== Advanced local-axis methods ====================
    
    def get_local_axes_advanced(self, model) -> 'LinkLocalAxesAdvanced':
        """
        Get advanced local-axis settings
        
        API: GetLocalAxesAdvanced(Name, Active, AxVectOpt, AxCSys, AxDir[], AxPt[], AxVect[], 
                                   Plane2, PlVectOpt, PlCSys, PlDir[], PlPt[], PlVect[])
        
        Returns:
            LinkLocalAxesAdvanced data object
        """
        from PySap2000.link.local_axes import get_link_local_axes_advanced
        return LinkLocalAxesAdvanced(**vars(get_link_local_axes_advanced(model, str(self.no))))
    
    def set_local_axes_advanced(
        self, 
        model,
        active: bool,
        ax_vect_opt: int = 1,
        ax_csys: str = "Global",
        ax_dir: List[int] = None,
        ax_pt: List[str] = None,
        ax_vect: List[float] = None,
        plane2: int = 12,
        pl_vect_opt: int = 1,
        pl_csys: str = "Global",
        pl_dir: List[int] = None,
        pl_pt: List[str] = None,
        pl_vect: List[float] = None,
        item_type: LinkItemType = LinkItemType.OBJECT
    ) -> int:
        """
        Set advanced local axes
        
        API: SetLocalAxesAdvanced(Name, Active, AxVectOpt, AxCSys, AxDir[], AxPt[], AxVect[],
                                   Plane2, PlVectOpt, PlCSys, PlDir[], PlPt[], PlVect[], ItemType)
        
        Args:
            model: SapModel object
            active: Whether advanced local axes are active
            ax_vect_opt: axis-vector option (1=coordinate direction, 2=two points, 3=user vector)
            ax_csys: axis coordinate system
            ax_dir: axis direction array [primary, secondary]
            ax_pt: axis reference-point array [pt1, pt2]
            ax_vect: axis vector [x, y, z]
            plane2: Plane-2 definition (`12` or `13`)
            pl_vect_opt: plane-vector option
            pl_csys: plane coordinate system
            pl_dir: plane direction array [primary, secondary]
            pl_pt: plane reference-point array [pt1, pt2]
            pl_vect: plane vector [x, y, z]
            item_type: Operation scope
            
        Returns:
            `0` on success
        """
        # Set defaults
        if ax_dir is None:
            ax_dir = [0, 0]
        if ax_pt is None:
            ax_pt = ["", ""]
        if ax_vect is None:
            ax_vect = [0.0, 0.0, 0.0]
        if pl_dir is None:
            pl_dir = [0, 0]
        if pl_pt is None:
            pl_pt = ["", ""]
        if pl_vect is None:
            pl_vect = [0.0, 0.0, 0.0]
        
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.LinkObj.SetLocalAxesAdvanced(
            str(self.no), active, ax_vect_opt, ax_csys, ax_dir, ax_pt, ax_vect,
            plane2, pl_vect_opt, pl_csys, pl_dir, pl_pt, pl_vect, int(item_type)
        ), lambda: fields(model.LinkObj.GetLocalAxes(str(self.no)),
            ("local_axis_angle", "advanced_axes"), "GetLocalAxes"),
            context="LinkObj.SetLocalAxesAdvanced", item_type=item_type)
    
    # ==================== Convenience creation methods ====================
    
    @staticmethod
    def add_grounded(
        model,
        no: str,
        point: Union[int, str],
        property_name: str = "Default"
    ) -> int:
        """
        Create grounded link object (single-joint)
        
        Args:
            model: SapModel object
            no: Link object ID
            point: Point ID
            property_name: Link-property name
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        result = model.LinkObj.AddByPoint(
            str(point), "", "", True, property_name, no
        )
        return com_ret(result)
    
    # ==================== Analysis-element methods ====================
    
    def get_elm(self, model) -> str:
        """
        Get analysis-element name
        
        API: GetElm(Name, Elm) -> Long
        Note: Each `Link` object maps to one analysis element, so a single string is returned
        
        Returns:
            Analysis-element name
        """
        name = str(self.no)
        return required_values("LinkObj.GetElm", name, lambda: model.LinkObj.GetElm(name, ""), text)[0]
    
    # ==================== Transformation-matrix methods ====================
    
    def get_transformation_matrix(self, model, is_global: bool = True) -> List[float]:
        """
        Get transformation matrix
        
        Args:
            model: SapModel object
            is_global: Whether to use global coordinate system
            
        Returns:
            3x3 transformation matrix (9values)
        """
        from PySap2000.link.local_axes import get_link_transformation_matrix
        return list(get_link_transformation_matrix(model, str(self.no), is_global))
    
    # ==================== Selection methods ====================
    
    def get_selected(self, model) -> bool:
        """Get selection state"""
        name = str(self.no)
        self.selected, = required_values("LinkObj.GetSelected", name, lambda: model.LinkObj.GetSelected(name, False), boolean)
        self._mark_loaded("selected")
        return self.selected
    
    def set_selected(
        self, 
        model, 
        selected: bool,
        item_type: LinkItemType = LinkItemType.OBJECT
    ) -> int:
        """Set selection state"""
        invalidate_table_metadata(model)
        return com_ret(model.LinkObj.SetSelected(str(self.no), selected, int(item_type)), context="LinkObj.SetSelected")
    
    # ==================== Group-assignment methods ====================
    
    def get_group_assign(self, model) -> List[str]:
        """Get group assignments"""
        return read_groups(model, "LinkObj", self.no)
    
    def set_group_assign(
        self, 
        model, 
        group_name: str,
        remove: bool = False,
        item_type: LinkItemType = LinkItemType.OBJECT
    ) -> int:
        """Set group assignments"""
        invalidate_table_metadata(model)
        return com_ret(model.LinkObj.SetGroupAssign(str(self.no), group_name, remove, int(item_type)), context="LinkObj.SetGroupAssign")
    
    # ==================== Name methods ====================
    
    def change_name(self, model, new_name: str) -> int:
        """Change link-object name"""
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        ret = com_ret(model.LinkObj.ChangeName(str(self.no), new_name), context="LinkObj.ChangeName")
        if ret == 0:
            self.no = new_name
        return ret
