# -*- coding: utf-8 -*-
"""
area.py - Area element data object.

Maps to SAP2000 `AreaObj`.

API Reference:
    Create:
    - AddByCoord(NumberPoints, x[], y[], z[], Name, PropName="Default", UserName="", CSys="Global")
    - AddByPoint(NumberPoints, Point[], Name, PropName="Default", UserName="")
    
    Get:
    - GetPoints(Name, NumberPoints, Point[])
    - GetProperty(Name, PropName)
    - GetThickness(Name, ThicknessType, ThicknessPattern, ThicknessPatternSF, Thickness[])
    - GetLocalAxes(Name, Ang, Advanced)
    - GetLocalAxesAdvanced(Name, Active, Plane2, PlVectOpt, PlCSys, PlDir[], PlPt[], PlVect[])
    - GetAutoMesh(Name, MeshType, n1, n2, MaxSize1, MaxSize2, ...)
    - GetModifiers(Name, Value[])
    - GetMass(Name, MassOverL2)
    - GetMaterialOverwrite(Name, PropName)
    - GetMatTemp(Name, Temp, PatternName)
    - GetOffsets(Name, OffsetType, OffsetPattern, OffsetPatternSF, Offset[])
    - GetSpring(Name, NumberSprings, MyType[], s[], SimpleSpringType[], ...)
    - GetGroupAssign(Name, NumberGroups, Groups[])
    - GetSelected(Name, Selected)
    - GetGUID(Name, GUID)
    - GetElm(Name, NumberElms, Elm[])
    - GetEdgeConstraint(Name, ConstraintExists)
    - GetTransformationMatrix(Name, Value[], IsGlobal)
    
    Set:
    - SetProperty(Name, PropName, ItemType)
    - SetThickness(Name, ThicknessType, ThicknessPattern, ThicknessPatternSF, Thickness[], ItemType)
    - SetLocalAxes(Name, Ang, ItemType)
    - SetLocalAxesAdvanced(Name, Active, Plane2, PlVectOpt, PlCSys, PlDir[], PlPt[], PlVect[], ItemType)
    - SetAutoMesh(Name, MeshType, n1, n2, MaxSize1, MaxSize2, ...)
    - SetModifiers(Name, Value[], ItemType)
    - SetMass(Name, MassOverL2, Replace, ItemType)
    - SetMaterialOverwrite(Name, PropName, ItemType)
    - SetMatTemp(Name, Temp, PatternName, ItemType)
    - SetOffsets(Name, OffsetType, OffsetPattern, OffsetPatternSF, Offset[], ItemType)
    - SetSpring(Name, MyType, s, SimpleSpringType, LinkProp, Face, ...)
    - SetGroupAssign(Name, GroupName, Remove, ItemType)
    - SetSelected(Name, Selected, ItemType)
    - SetGUID(Name, GUID)
    - SetEdgeConstraint(Name, ConstraintExists, ItemType)
    
    Loads:
    - SetLoadGravity / GetLoadGravity / DeleteLoadGravity
    - SetLoadUniform / GetLoadUniform / DeleteLoadUniform
    - SetLoadSurfacePressure / GetLoadSurfacePressure / DeleteLoadSurfacePressure
    - SetLoadTemperature / GetLoadTemperature / DeleteLoadTemperature
    - SetLoadPorePressure / GetLoadPorePressure / DeleteLoadPorePressure
    - SetLoadStrain / GetLoadStrain / DeleteLoadStrain
    - SetLoadRotate / GetLoadRotate / DeleteLoadRotate
    - SetLoadUniformToFrame / GetLoadUniformToFrame / DeleteLoadUniformToFrame
    - SetLoadWindPressure_1 / GetLoadWindPressure_1 / DeleteLoadWindPressure
"""

from dataclasses import dataclass, field
from enum import IntEnum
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
    read_name_list,
    readback_data,
    required_fields,
    required_values,
    text,
    valid_name,
    valid_names,
    valid_numbers,
)
from PySap2000.contracts import model_operation
from PySap2000.structure_core._state import (
    area_advanced_state,
    area_mesh_state,
    area_offset_state,
    area_spring_state,
    area_thickness_state,
    fields,
    group_state,
    guid_state,
    modifier_state,
)


class AreaType(IntEnum):
    """Area element type."""
    SHELL = 1
    PLANE = 2
    ASOLID = 3


class AreaMeshType(IntEnum):
    """Automatic meshing type for area elements."""
    NO_MESH = 0
    MESH_BY_NUMBER = 1
    MESH_BY_MAX_SIZE = 2
    MESH_BY_POINTS_ON_EDGE = 3
    COOKIE_CUT_BY_LINES = 4
    COOKIE_CUT_BY_POINTS = 5
    GENERAL_DIVIDE = 6


class AreaThicknessType(IntEnum):
    """Thickness overwrite type for area elements."""
    NO_OVERWRITE = 0
    BY_JOINT_PATTERN = 1
    BY_POINT = 2


class AreaOffsetType(IntEnum):
    """Offset type for area elements."""
    NO_OFFSET = 0
    BY_JOINT_PATTERN = 1
    BY_POINT = 2


class AreaSpringType(IntEnum):
    """Spring type for area elements."""
    SIMPLE_SPRING = 1
    LINK_PROPERTY = 2


class AreaSimpleSpringType(IntEnum):
    """Simple spring type for area elements."""
    TENSION_COMPRESSION = 1
    COMPRESSION_ONLY = 2
    TENSION_ONLY = 3


class AreaSpringLocalOneType(IntEnum):
    """Local-1-axis direction type for area springs."""
    PARALLEL_TO_LOCAL_AXIS = 1
    NORMAL_TO_FACE = 2
    USER_VECTOR = 3


class AreaFace(IntEnum):
    """Area face."""
    BOTTOM = -1
    TOP = -2


class AreaLoadDir(IntEnum):
    """Area load direction."""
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
    """Area temperature-load type."""
    TEMPERATURE = 1
    TEMPERATURE_GRADIENT = 3


class AreaStrainComponent(IntEnum):
    """Area strain component."""
    STRAIN_11 = 1
    STRAIN_22 = 2
    STRAIN_12 = 3
    CURVATURE_11 = 4
    CURVATURE_22 = 5
    CURVATURE_12 = 6


class AreaWindPressureType(IntEnum):
    """Area wind-pressure type."""
    FROM_CP = 1
    FROM_CODE = 2


class AreaDistType(IntEnum):
    """Area load distribution type."""
    ONE_WAY = 1
    TWO_WAY = 2


class PlaneRefVectorOption(IntEnum):
    """Plane reference vector option."""
    COORDINATE_DIRECTION = 1
    TWO_JOINTS = 2
    USER_VECTOR = 3


class ItemType(IntEnum):
    """`eItemType` enum."""
    OBJECT = 0
    GROUP = 1
    SELECTED_OBJECTS = 2


@dataclass
class AreaLoadGravity:
    """Gravity load data for area elements."""
    area_name: str
    load_pattern: str
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    csys: str = "Global"


@dataclass
class AreaLoadUniform:
    """Uniform load data for area elements."""
    area_name: str
    load_pattern: str
    value: float = 0.0
    direction: AreaLoadDir = AreaLoadDir.GRAVITY
    csys: str = "Global"


@dataclass
class AreaLoadSurfacePressure:
    """Surface-pressure load data for area elements."""
    area_name: str
    load_pattern: str
    face: int = -1
    value: float = 0.0
    pattern_name: str = ""


@dataclass
class AreaLoadTemperature:
    """Temperature-load data for area elements."""
    area_name: str
    load_pattern: str
    load_type: AreaTempLoadType = AreaTempLoadType.TEMPERATURE
    value: float = 0.0
    pattern_name: str = ""


@dataclass
class AreaSpring:
    """Spring data for area elements."""
    spring_type: AreaSpringType = AreaSpringType.SIMPLE_SPRING
    stiffness: float = 0.0
    simple_spring_type: AreaSimpleSpringType = AreaSimpleSpringType.TENSION_COMPRESSION
    link_prop: str = ""
    face: int = -1
    local_one_type: AreaSpringLocalOneType = AreaSpringLocalOneType.PARALLEL_TO_LOCAL_AXIS
    direction: int = 3
    outward: bool = True
    vector: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    angle: float = 0.0


@dataclass
class AreaAutoMesh:
    """Automatic meshing settings for area elements."""
    mesh_type: AreaMeshType = AreaMeshType.NO_MESH
    n1: int = 2
    n2: int = 2
    max_size1: float = 0.0
    max_size2: float = 0.0
    point_on_edge_from_line: bool = False
    point_on_edge_from_point: bool = False
    extend_cookie_cut_lines: bool = False
    rotation: float = 0.0
    max_size_general: float = 0.0
    local_axes_on_edge: bool = False
    local_axes_on_face: bool = False
    restraints_on_edge: bool = False
    restraints_on_face: bool = False
    group: str = "ALL"
    sub_mesh: bool = False
    sub_mesh_size: float = 0.0


@dataclass
class AreaLocalAxesAdvanced:
    """Advanced local-axis settings for area elements."""
    active: bool = False
    plane2: int = 31  # 31=3-1 plane, 32=3-2 plane
    pl_vect_opt: PlaneRefVectorOption = PlaneRefVectorOption.COORDINATE_DIRECTION
    pl_csys: str = "Global"
    pl_dir: Tuple[int, int] = (1, 2)  # Primary and secondary directions
    pl_pt: Tuple[str, str] = ("", "")  # Two point names
    pl_vect: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # User vector



@dataclass
class Area(LoadedFields):
    """
    Area element data object.

    Maps to SAP2000 `AreaObj`.
    """
    
    # Required attribute
    no: Union[int, str] = None
    
    # Definition by points or coordinates (choose one)
    points: Optional[List[str]] = None  # Point name list
    x_coords: Optional[List[float]] = None  # X-coordinate list
    y_coords: Optional[List[float]] = None  # Y-coordinate list
    z_coords: Optional[List[float]] = None  # Z-coordinate list
    
    # Section property
    section: str = "Default"
    
    # Thickness overwrite
    thickness_type: AreaThicknessType = AreaThicknessType.NO_OVERWRITE
    thickness_pattern: str = ""
    thickness_pattern_sf: float = 1.0
    thickness: Optional[List[float]] = None
    
    # Local axes
    local_axis_angle: float = 0.0
    local_axes_advanced: Optional[AreaLocalAxesAdvanced] = None
    
    # Automatic meshing
    auto_mesh: Optional[AreaAutoMesh] = None
    
    # Modifiers (10 values)
    modifiers: Optional[List[float]] = None
    
    # Additional mass
    mass_per_area: float = 0.0
    
    # Material overwrite
    material_overwrite: Optional[str] = None
    
    # Material temperature
    mat_temp: float = 0.0
    mat_temp_pattern: str = ""
    
    # Offsets
    offset_type: AreaOffsetType = AreaOffsetType.NO_OFFSET
    offset_pattern: str = ""
    offset_pattern_sf: float = 1.0
    offsets: Optional[List[float]] = None
    
    # Springs
    springs: Optional[List[AreaSpring]] = None
    
    # Edge constraint
    edge_constraint: bool = False
    
    # Groups
    groups: Optional[List[str]] = None
    
    # Selection state
    selected: bool = False
    
    # Other metadata
    coordinate_system: str = "Global"
    comment: str = ""
    guid: Optional[str] = None
    
    # Class metadata
    _object_type: ClassVar[str] = "AreaObj"

    # ==================== Creation methods ====================
    
    def _create(self, model) -> int:
        """
        Create an area object in SAP2000.
        
        Returns:
            `0` on success, nonzero on failure
        """
        from PySap2000.logger import get_logger
        _log = get_logger("area")

        from PySap2000.utils.validation import validate_object_name, validate_area_geometry
        validate_area_geometry(self)

        user_name = validate_object_name(self.no, allow_empty=True)

        # Check whether it already exists
        if user_name:
            try:
                existing = creation_names(model, self._object_type)
                if user_name in existing:
                    _log.warning(f"Area '{user_name}' already exists, skipped")
                    return CreateSkip.ALREADY_EXISTS
            except Exception as _com_exc:
                propagate_com_error(_com_exc, context="structure_core/area.py")
                pass

        if self.points is not None:
            return self._create_by_point(model, user_name)
        elif self.x_coords is not None:
            return self._create_by_coord(model, user_name)
        else:
            from PySap2000.exceptions import AreaError
            raise AreaError("Area creation requires points or coordinates")
    
    def _create_by_point(self, model, user_name: str) -> int:
        """Create an area object from point names"""
        from PySap2000.utils.validation import validate_object_name
        num_points = len(self.points)
        invalidate_table_metadata(model)
        return creation_write(lambda: model.AreaObj.AddByPoint(
            num_points,
            [validate_object_name(name) for name in self.points],
            "",
            self.section,
            user_name
        ), context="AreaObj.AddByPoint", assign_to=self)
    
    def _create_by_coord(self, model, user_name: str) -> int:
        """Create an area object from coordinates"""
        num_points = len(self.x_coords)
        invalidate_table_metadata(model)
        return creation_write(lambda: model.AreaObj.AddByCoord(
            num_points,
            self.x_coords,
            self.y_coords,
            self.z_coords,
            "",
            self.section,
            user_name,
            self.coordinate_system
        ), context="AreaObj.AddByCoord", assign_to=self)

    # ==================== Fetch methods ====================
    
    @classmethod
    @model_operation(read_only=True)
    def get_basic(cls, model, name: str) -> 'Area':
        """Read only connectivity and property assignment, without optional detail or calculations."""
        return cls(no=name)._get(model, include_details=False)

    @fresh_read
    def _get(self, model, *, include_details: bool = True) -> 'Area':
        """Fetch area-object data from SAP2000."""
        self._get_points(model)
        self._get_property(model)
        if not include_details:
            return self
        self._get_local_axes(model)
        self._get_auto_mesh(model)
        self._get_modifiers(model)
        self._get_mass(model)
        self._get_group_assign(model)
        self._get_selected(model)
        self._get_guid(model)
        return self
    
    def _get_points(self, model) -> Optional[List[str]]:
        """
        Get area-object point names
        API: GetPoints(Name, NumberPoints, Point[])
        """
        name = str(self.no)
        _, points = required_fields("AreaObj.GetPoints", name, lambda: model.AreaObj.GetPoints(name, 0, []),
                                    2, validate=lambda n, items: valid_names(n, items) and n >= 3)
        self.points = list(points)
        self._mark_loaded("points")
        return self.points

    def _get_property(self, model) -> str:
        """Get the assigned area property."""
        name = str(self.no)
        self.section, = required_fields("AreaObj.GetProperty", name, lambda: model.AreaObj.GetProperty(name, ""),
                                        1, validate=valid_name)
        self._mark_loaded("section")
        return self.section

    def _get_local_axes(self, model) -> float:
        """Get local-axis angle"""
        angle, advanced = self.get_local_axes(model)
        if advanced:
            self._get_local_axes_advanced(model)
        return angle
    
    def _get_local_axes_advanced(self, model) -> Optional[AreaLocalAxesAdvanced]:
        """
        Get advanced local-axis settings
        API: GetLocalAxesAdvanced(Name, Active, Plane2, PlVectOpt, PlCSys, PlDir[], PlPt[], PlVect[])
        """
        from PySap2000.area.local_axes import get_area_local_axes_advanced
        axes = get_area_local_axes_advanced(model, str(self.no))
        self.local_axes_advanced = AreaLocalAxesAdvanced(**vars(axes)) if axes.active else None
        self._mark_loaded("local_axes_advanced")
        return self.local_axes_advanced

    def _get_auto_mesh(self, model) -> AreaAutoMesh:
        """Get automatic meshing settings"""
        from PySap2000.area.auto_mesh import get_area_auto_mesh
        values = vars(get_area_auto_mesh(model, str(self.no))).copy()
        values["mesh_type"] = AreaMeshType(values["mesh_type"])
        self.auto_mesh = AreaAutoMesh(**values)
        self._mark_loaded("auto_mesh")
        return self.auto_mesh

    def _get_modifiers(self, model) -> List[float]:
        """Get modifiers"""
        from PySap2000.area.modifier import get_area_modifiers_tuple
        self.modifiers = list(get_area_modifiers_tuple(model, str(self.no)))
        self._mark_loaded("modifiers")
        return self.modifiers

    def _get_mass(self, model) -> float:
        """Get added mass"""
        from PySap2000.area.mass import get_area_mass
        self.mass_per_area = get_area_mass(model, str(self.no))
        self._mark_loaded("mass_per_area")
        return self.mass_per_area
    
    def _get_group_assign(self, model) -> Optional[List[str]]:
        """Get groups containing this area object"""
        state = group_state(model.AreaObj, str(self.no))
        self.groups = state["groups"]
        self._mark_loaded("groups")
        return self.groups
    
    def _get_selected(self, model) -> bool:
        """Get selection state"""
        name = str(self.no)
        self.selected, = required_values("AreaObj.GetSelected", name, lambda: model.AreaObj.GetSelected(name, False), boolean)
        self._mark_loaded("selected")
        return self.selected
    
    def _get_guid(self, model):
        """Get area-object GUID"""
        name = str(self.no)
        self.guid, = required_values("AreaObj.GetGUID", name, lambda: model.AreaObj.GetGUID(name, ""), valid_name)
        self._mark_loaded("guid")


    # ==================== Public query methods ====================
    
    @classmethod
    def get_all(cls, model, names: Optional[NameInput] = None) -> List['Area']:
        """
        Get all area objects
        
        Args:
            model: SapModel object
            names: Optional list of area-object names. If `None`, gets all area objects
            
        Returns:
            List of `Area` objects with populated data
            
        Example:
            # Get all area objects
            areas = Area.get_all(model)
            for a in areas:
                print(f"{a.no}: section={a.section}, points={a.points}")
            
            # Get specific area objects
            areas = Area.get_all(model, ["1", "2", "3"])
        """
        if names is None:
            names = cls.get_name_list(model)
        
        areas = []
        for name in normalize_names(names):
            area = cls(no=name)
            area._get(model)
            areas.append(area)
        
        return areas
    
    @classmethod
    def get_by_name(cls, model, name: str) -> 'Area':
        """
        Get area object by name
        
        Args:
            model: SapModel object
            name: Area object name
            
        Returns:
            Populated `Area` object
            
        Example:
            area = Area.get_by_name(model, "1")
            print(f"Section: {area.section}, Points: {area.points}")
        """
        area = cls(no=name)
        area._get(model)
        return area
    
    @staticmethod
    def get_count(model) -> int:
        """
        Get total number of area objects
        
        Args:
            model: SapModel object
            
        Returns:
            Area-object count
        """
        return model.AreaObj.Count()
    
    @staticmethod
    @model_operation(read_only=True)
    def get_name_list(model) -> List[str]:
        """
        Get all area-object names
        
        Args:
            model: SapModel object
            
        Returns:
            List of area-object names
        """
        return read_name_list(model, "AreaObj")
    
    @staticmethod
    @model_operation(read_only=True)
    def get_section_name_list(model) -> List[str]:
        """
        Get all area section-property names
        
        Args:
            model: SapModel object
            
        Returns:
            List of section-property names
        """
        return read_name_list(model, "PropArea")

    # ==================== Delete and update methods ====================
    
    def _delete(self, model) -> int:
        """
        Delete area object from SAP2000.
        
        Returns:
            `0` on success, nonzero on failure
        """
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        return com_ret(model.AreaObj.Delete(str(self.no), ItemType.OBJECT), context="AreaObj.Delete")
    
    def _update(self, model) -> int:
        """Update area-object properties to SAP2000"""
        from PySap2000.logger import get_logger
        _log = get_logger("area")
        ret = 0
        if self.section:
            try:
                existing = self.get_section_name_list(model)
                if self.section not in existing:
                    _log.warning(f"AreaSection '{self.section}' not found")
            except Exception as _com_exc:
                propagate_com_error(_com_exc, context="structure_core/area.py")
                pass
            invalidate_table_metadata(model)
            ret = com_ret(model.AreaObj.SetProperty(str(self.no), self.section, ItemType.OBJECT), context="AreaObj.SetProperty")
        return ret

    # ==================== Section-property methods ====================
    
    def set_property(
        self,
        model,
        prop_name: str,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area section property
        
        Args:
            model: SapModel object
            prop_name: Section-property name
            item_type: Item type
            
        Returns:
            `0` on success
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetProperty(str(self.no), prop_name, item_type),
                            lambda: fields(api.GetProperty(name), ("section",), "GetProperty"), context="AreaObj.SetProperty", item_type=item_type)
    
    def get_property(self, model) -> Optional[str]:
        """Get area section-property name"""
        return self._get_property(model)

    # ==================== Thickness methods ====================
    
    def set_thickness(
        self,
        model,
        thickness_type: AreaThicknessType,
        thickness_pattern: str,
        thickness_pattern_sf: float,
        thickness: List[float],
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area thickness override
        
        Args:
            model: SapModel object
            thickness_type: Thickness type
            thickness_pattern: Thickness-pattern name
            thickness_pattern_sf: Thickness-pattern scale factor
            thickness: Thickness values (one value per point)
            item_type: Item type
            
        Returns:
            `0` on success
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetThickness(str(self.no), thickness_type, thickness_pattern, thickness_pattern_sf, thickness, item_type),
                            lambda: area_thickness_state(api, name), context="AreaObj.SetThickness", item_type=item_type)
    
    def get_thickness(self, model) -> dict:
        """
        Get area thickness override
        
        Returns:
            Dictionary with thickness info
        """
        from PySap2000.area.thickness import get_area_thickness
        state = vars(get_area_thickness(model, str(self.no))).copy()
        state["thickness_type"] = AreaThicknessType(state["thickness_type"])
        for key, value in state.items():
            setattr(self, key, value)
        self._mark_loaded(*state)
        return state

    # ==================== Local-axis methods ====================
    
    def set_local_axes(
        self,
        model,
        angle: float,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area local-axis angle
        
        Args:
            model: SapModel object
            angle: Local-axis angle [deg]
            item_type: Item type
            
        Returns:
            `0` on success
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetLocalAxes(str(self.no), angle, item_type),
                            lambda: {"local_axis_angle": readback_data(api.GetLocalAxes(name), 2, context="GetLocalAxes")[0]}, context="AreaObj.SetLocalAxes", item_type=item_type)
    
    def get_local_axes(self, model) -> Tuple[float, bool]:
        """
        Get area local-axis angle
        
        Returns:
            (Angle, whether advanced settings exist) tuple
        """
        from PySap2000.area.local_axes import get_area_local_axes
        axes = get_area_local_axes(model, str(self.no))
        self.local_axis_angle = axes.angle
        self._mark_loaded("local_axis_angle")
        if axes.advanced:
            self._forget_loaded("local_axes_advanced")
        else:
            self.local_axes_advanced = None
            self._mark_loaded("local_axes_advanced")
        return axes.angle, axes.advanced
    
    def set_local_axes_advanced(
        self,
        model,
        active: bool,
        plane2: int = 31,
        pl_vect_opt: PlaneRefVectorOption = PlaneRefVectorOption.COORDINATE_DIRECTION,
        pl_csys: str = "Global",
        pl_dir: Tuple[int, int] = (1, 2),
        pl_pt: Tuple[str, str] = ("", ""),
        pl_vect: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set advanced area local axes
        
        Args:
            model: SapModel object
            active: Whether advanced local axes are enabled
            plane2: 31=3-1plane, 32=3-2plane
            pl_vect_opt: plane reference-vector option (1=coordinate direction, 2=two points, 3=user vector)
            pl_csys: Coordinate-system name
            pl_dir: primary and secondary directions (used for pl_vect_opt=1)
            pl_pt: two point names (used for pl_vect_opt=2)
            pl_vect: user vector (used for pl_vect_opt=3)
            item_type: Item type
            
        Returns:
            `0` on success
            
        Example:
            # Define by coordinate direction
            area.set_local_axes_advanced(model, True, 31, PlaneRefVectorOption.COORDINATE_DIRECTION,
                                         "Global", (2, 3))
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetLocalAxesAdvanced(str(self.no), active, plane2, int(pl_vect_opt), pl_csys, list(pl_dir), list(pl_pt), list(pl_vect), item_type),
                            lambda: area_advanced_state(api, name), context="AreaObj.SetLocalAxesAdvanced", item_type=item_type)
    
    def get_local_axes_advanced(self, model) -> Optional[AreaLocalAxesAdvanced]:
        """
        Get advanced area local-axis settings
        
        Returns:
            AreaLocalAxesAdvanced object, or `None` on failure
        """
        return self._get_local_axes_advanced(model)

    # ==================== Transformation-matrix methods ====================
    
    def get_transformation_matrix(self, model, is_global: bool = True) -> List[float]:
        """
        Get area transformation matrix
        
        The transformation matrix maps local coordinates to global (or current) coordinates.
        The matrix includes 9 direction-cosine values.
        
        Args:
            model: SapModel object
            is_global: True=global coordinate system, False=current coordinate system
            
        Returns:
            List of 9 direction-cosine values `[c0, c1, c2, c3, c4, c5, c6, c7, c8]`
            
        Example:
            matrix = area.get_transformation_matrix(model)
            if matrix:
                # Matrix equation: [GlobalX, GlobalY, GlobalZ] = [c0-c8] * [Local1, Local2, Local3]
                print(f"Transformation matrix: {matrix}")
        """
        from PySap2000.area.local_axes import get_area_transformation_matrix
        return list(get_area_transformation_matrix(model, str(self.no), is_global))


    # ==================== Auto-mesh methods ====================
    
    def set_auto_mesh(
        self,
        model,
        mesh_type: AreaMeshType,
        n1: int = 2,
        n2: int = 2,
        max_size1: float = 0.0,
        max_size2: float = 0.0,
        point_on_edge_from_line: bool = False,
        point_on_edge_from_point: bool = False,
        extend_cookie_cut_lines: bool = False,
        rotation: float = 0.0,
        max_size_general: float = 0.0,
        local_axes_on_edge: bool = False,
        local_axes_on_face: bool = False,
        restraints_on_edge: bool = False,
        restraints_on_face: bool = False,
        group: str = "ALL",
        sub_mesh: bool = False,
        sub_mesh_size: float = 0.0,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area automatic meshing
        
        Args:
            model: SapModel object
            mesh_type: Mesh type
            n1, n2: Division counts (used for MESH_BY_NUMBER)
            max_size1, max_size2: Maximum size (used for MESH_BY_MAX_SIZE)
            Other parameters: see SAP2000 API documentation
            item_type: Item type
            
        Returns:
            `0` on success
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetAutoMesh(str(self.no), int(mesh_type), n1, n2, max_size1, max_size2, point_on_edge_from_line, point_on_edge_from_point, extend_cookie_cut_lines, rotation, max_size_general, local_axes_on_edge, local_axes_on_face, restraints_on_edge, restraints_on_face, group, sub_mesh, sub_mesh_size, item_type),
                            lambda: area_mesh_state(api, name), context="AreaObj.SetAutoMesh", item_type=item_type)
    
    def get_auto_mesh(self, model) -> Optional[AreaAutoMesh]:
        """Get area automatic-meshing settings."""
        return self._get_auto_mesh(model)

    # ==================== Modifier methods ====================
    
    def set_modifiers(
        self,
        model,
        modifiers: List[float],
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area modifiers
        
        Args:
            model: SapModel object
            modifiers: 10modifier values
                [f11, f22, f12, m11, m22, m12, v13, v23, mass, weight]
            item_type: Item type
            
        Returns:
            `0` on success
        """
        # Ensure there are10values
        mod_list = list(modifiers)
        while len(mod_list) < 10:
            mod_list.append(1.0)
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: com_ret(model.AreaObj.SetModifiers(str(self.no), mod_list[:10], item_type)),
                            lambda: {"modifiers": modifier_state(api, name, 10)}, context="AreaObj.SetModifiers", item_type=item_type)
    
    def get_modifiers(self, model) -> Optional[List[float]]:
        """Get area modifiers."""
        return self._get_modifiers(model)
    
    def delete_modifiers(self, model, item_type: ItemType = ItemType.OBJECT) -> int:
        """Delete area modifiers (restore defaults)"""
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.DeleteModifiers(str(self.no), item_type),
                            lambda: {"modifiers": modifier_state(api, name, 10)}, context="AreaObj.DeleteModifiers", item_type=item_type)

    # ==================== Mass methods ====================
    
    def set_mass(
        self,
        model,
        mass_per_area: float,
        replace: bool = True,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set added area mass
        
        Args:
            model: SapModel object
            mass_per_area: Mass per unit area
            replace: Whether to replace existing mass (True=replace, False=add)
            item_type: Item type
            
        Returns:
            `0` on success
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetMass(str(self.no), mass_per_area, replace, item_type),
                            lambda: fields(api.GetMass(name), ("mass_per_area",), "GetMass"), context="AreaObj.SetMass", item_type=item_type)
    
    def get_mass(self, model) -> Optional[float]:
        """Get added area mass"""
        return self._get_mass(model)
    
    def delete_mass(self, model, item_type: ItemType = ItemType.OBJECT) -> int:
        """Delete added area mass"""
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.DeleteMass(str(self.no), item_type),
                            lambda: fields(api.GetMass(name), ("mass_per_area",), "GetMass"), context="AreaObj.DeleteMass", item_type=item_type)

    # ==================== Material-override methods ====================
    
    def set_material_overwrite(
        self,
        model,
        prop_name: str,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area material override
        
        Args:
            model: SapModel object
            prop_name: Material name
            item_type: Item type
            
        Returns:
            `0` on success
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetMaterialOverwrite(str(self.no), prop_name, item_type),
                            lambda: fields(api.GetMaterialOverwrite(name), ("material_overwrite",), "GetMaterialOverwrite"), context="AreaObj.SetMaterialOverwrite", item_type=item_type)
    
    def get_material_overwrite(self, model) -> str:
        """Get area material override"""
        name = str(self.no)
        self.material_overwrite, = required_values("AreaObj.GetMaterialOverwrite", name,
                                                   lambda: model.AreaObj.GetMaterialOverwrite(name, ""), text)
        self._mark_loaded("material_overwrite")
        return self.material_overwrite

    # ==================== Material-temperature methods ====================
    
    def set_mat_temp(
        self,
        model,
        temp: float,
        pattern_name: str = "",
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area material temperature
        
        Args:
            model: SapModel object
            temp: Temperature value
            pattern_name: Temperature-pattern name
            item_type: Item type
            
        Returns:
            `0` on success
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetMatTemp(str(self.no), temp, pattern_name, item_type),
                            lambda: fields(api.GetMatTemp(name), ("mat_temp", "mat_temp_pattern"), "GetMatTemp"), context="AreaObj.SetMatTemp", item_type=item_type)
    
    def get_mat_temp(self, model) -> Tuple[float, str]:
        """Get area material temperature"""
        name = str(self.no)
        self.mat_temp, self.mat_temp_pattern = required_values(
            "AreaObj.GetMatTemp", name, lambda: model.AreaObj.GetMatTemp(name, 0.0, ""), valid_numbers, text,
        )
        self._mark_loaded("mat_temp", "mat_temp_pattern")
        return self.mat_temp, self.mat_temp_pattern

    # ==================== Offset methods ====================
    
    def set_offsets(
        self,
        model,
        offset_type: AreaOffsetType,
        offset_pattern: str,
        offset_pattern_sf: float,
        offsets: List[float],
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area offsets
        
        Args:
            model: SapModel object
            offset_type: Offset type
            offset_pattern: Offset-pattern name
            offset_pattern_sf: Offset-pattern scale factor
            offsets: Offset values (one value per point)
            item_type: Item type
            
        Returns:
            `0` on success
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetOffsets(str(self.no), int(offset_type), offset_pattern, offset_pattern_sf, offsets, item_type),
                            lambda: area_offset_state(api, name), context="AreaObj.SetOffsets", item_type=item_type)
    
    def get_offsets(self, model) -> dict:
        """Get area offsets"""
        from PySap2000.area.offset import get_area_offset
        state = vars(get_area_offset(model, str(self.no))).copy()
        state["offset_type"] = AreaOffsetType(state["offset_type"])
        for key, value in state.items():
            setattr(self, key, value)
        self._mark_loaded(*state)
        return state

    # ==================== Spring methods ====================
    
    def set_spring(
        self,
        model,
        spring_type: AreaSpringType,
        stiffness: float,
        simple_spring_type: AreaSimpleSpringType = AreaSimpleSpringType.TENSION_COMPRESSION,
        link_prop: str = "",
        face: int = -1,
        local_one_type: AreaSpringLocalOneType = AreaSpringLocalOneType.PARALLEL_TO_LOCAL_AXIS,
        direction: int = 3,
        outward: bool = True,
        vector: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        angle: float = 0.0,
        replace: bool = True,
        csys: str = "Local",
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area springs
        
        Args:
            model: SapModel object
            spring_type: Spring type
            stiffness: Spring stiffness
            simple_spring_type: Simple spring type
            link_prop: Link-property name (used for LINK_PROPERTY type)
            face: Face (-1=bottom face, -2=top face)
            local_one_type: local-1 direction type
            direction: Direction
            outward: Whether outward
            vector: user vector
            angle: Angle
            replace: Whether to replace existing springs
            csys: Coordinate system
            item_type: Item type
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetSpring(
            str(self.no), int(spring_type), stiffness, int(simple_spring_type), link_prop,
            face, int(local_one_type), direction, outward, list(vector), angle, replace, csys, item_type),
            lambda: area_spring_state(model.AreaObj, str(self.no)), context="AreaObj.SetSpring", item_type=item_type)
    
    def get_spring(self, model) -> Optional[List[AreaSpring]]:
        """Get area springs."""
        state = area_spring_state(model.AreaObj, str(self.no))
        self.springs = state["springs"]
        self._mark_loaded("springs")
        return self.springs
    
    def delete_spring(self, model, item_type: ItemType = ItemType.OBJECT) -> int:
        """Delete area springs."""
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.DeleteSpring(str(self.no), item_type),
                            lambda: area_spring_state(api, name), context="AreaObj.DeleteSpring", item_type=item_type)


    # ==================== Edge-constraint methods ====================
    
    def set_edge_constraint(
        self,
        model,
        constraint_exists: bool,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area edge constraints
        
        Args:
            model: SapModel object
            constraint_exists: Whether edge constraints exist
            item_type: Item type
            
        Returns:
            `0` on success
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetEdgeConstraint(str(self.no), constraint_exists, item_type),
                            lambda: fields(api.GetEdgeConstraint(name), ("edge_constraint",), "GetEdgeConstraint"), context="AreaObj.SetEdgeConstraint", item_type=item_type)
    
    def get_edge_constraint(self, model) -> bool:
        """Get area edge constraints."""
        from PySap2000.area.edge_constraint import get_area_edge_constraint
        self.edge_constraint = get_area_edge_constraint(model, str(self.no))
        self._mark_loaded("edge_constraint")
        return self.edge_constraint

    # ==================== Group methods ====================
    
    def set_group_assign(
        self,
        model,
        group_name: str,
        remove: bool = False,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area group assignment
        
        Args:
            model: SapModel object
            group_name: Group name
            remove: Whether to remove from group (True=remove, False=add)
            item_type: Item type
            
        Returns:
            `0` on success
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetGroupAssign(str(self.no), group_name, remove, item_type),
                            lambda: group_state(api, name), context="AreaObj.SetGroupAssign", item_type=item_type)
    
    def get_group_assign(self, model) -> Optional[List[str]]:
        """Get groups containing this area object"""
        return self._get_group_assign(model)

    # ==================== Selection methods ====================
    
    def set_selected(
        self,
        model,
        selected: bool = True,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """Set selection state"""
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetSelected(str(self.no), selected, item_type),
                            lambda: fields(api.GetSelected(name), ("selected",), "GetSelected"), context="AreaObj.SetSelected", item_type=item_type)
    
    def get_selected(self, model) -> bool:
        """Get selection state"""
        return self._get_selected(model)

    # ==================== GUID methods ====================
    
    def set_guid(self, model, guid: str = "") -> int:
        """
        Set area GUID
        
        Args:
            model: SapModel object
            guid: GUID string. If empty, SAP2000 creates a new GUID
            
        Returns:
            `0` on success
        """
        api = model.AreaObj
        name = str(self.no)
        invalidate_table_metadata(model)
        return commit_write(self, lambda: model.AreaObj.SetGUID(str(self.no), guid),
                            lambda: guid_state(api, name), context="AreaObj.SetGUID")
    
    def get_guid(self, model) -> Optional[str]:
        """Get area-object GUID"""
        self._get_guid(model)
        return self.guid

    # ==================== Element methods ====================
    
    def get_elements(self, model) -> List[str]:
        """
        Get analysis-element names corresponding to this area object
        
        Returns:
            List of analysis-element names
        """
        from PySap2000.com_helper import required_names
        name = str(self.no)
        return required_names("AreaObj.GetElm", name, lambda: model.AreaObj.GetElm(name, 0, []))

    # ==================== Other methods ====================
    
    def change_name(self, model, new_name: str) -> int:
        """
        Change area-object name
        
        Args:
            model: SapModel object
            new_name: New name
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        ret = com_ret(model.AreaObj.ChangeName(str(self.no), new_name), context="AreaObj.ChangeName")
        if ret == 0:
            self.no = new_name
        return ret

    # ==================== Load methods ====================
    
    def set_load_gravity(
        self,
        model,
        load_pattern: str,
        x: float = 0.0,
        y: float = 0.0,
        z: float = -1.0,
        replace: bool = True,
        csys: str = "Global",
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area gravity load
        
        Args:
            model: SapModel object
            load_pattern: Load-pattern name
            x, y, z: gravity acceleration components (typically z=-1 indicates downward)
            replace: Whether to replace existing loads
            csys: Coordinate-system name
            item_type: Item type
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.SetLoadGravity(
            str(self.no), load_pattern, x, y, z, replace, csys, item_type
        ), context="AreaObj.SetLoadGravity")
    
    def get_load_gravity(
        self,
        model,
        item_type: ItemType = ItemType.OBJECT
    ) -> List[AreaLoadGravity]:
        """Get area gravity loads"""
        from PySap2000.loads.area_load import get_area_load_gravity
        rows = get_area_load_gravity(model, str(self.no), item_type)
        return [AreaLoadGravity(**vars(row)) for row in rows]
    
    def delete_load_gravity(
        self,
        model,
        load_pattern: str,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """Delete area gravity load"""
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.DeleteLoadGravity(str(self.no), load_pattern, item_type), context="AreaObj.DeleteLoadGravity")
    
    def set_load_uniform(
        self,
        model,
        load_pattern: str,
        value: float,
        direction: AreaLoadDir = AreaLoadDir.GRAVITY,
        replace: bool = True,
        csys: str = "Global",
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area uniform load
        
        Args:
            model: SapModel object
            load_pattern: Load-pattern name
            value: Load value (force per area)
            direction: Load direction
            replace: Whether to replace existing loads
            csys: Coordinate-system name
            item_type: Item type
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.SetLoadUniform(
            str(self.no), load_pattern, value, int(direction), replace, csys, item_type
        ), context="AreaObj.SetLoadUniform")
    
    def get_load_uniform(
        self,
        model,
        item_type: ItemType = ItemType.OBJECT
    ) -> List[AreaLoadUniform]:
        """Get area uniform loads"""
        from PySap2000.loads.area_load import get_area_load_uniform
        rows = get_area_load_uniform(model, str(self.no), item_type)
        return [AreaLoadUniform(**vars(row)) for row in rows]
    
    def delete_load_uniform(
        self,
        model,
        load_pattern: str,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """Delete area uniform load"""
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.DeleteLoadUniform(str(self.no), load_pattern, item_type), context="AreaObj.DeleteLoadUniform")
    
    def set_load_surface_pressure(
        self,
        model,
        load_pattern: str,
        face: int,
        value: float,
        pattern_name: str = "",
        replace: bool = True,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area surface-pressure load
        
        Args:
            model: SapModel object
            load_pattern: Load-pattern name
            face: Face (-1=bottom face, -2=top face)
            value: Pressure value
            pattern_name: Pattern name
            replace: Whether to replace existing loads
            item_type: Item type
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.SetLoadSurfacePressure(
            str(self.no), load_pattern, face, value, pattern_name, replace, item_type
        ), context="AreaObj.SetLoadSurfacePressure")
    
    def get_load_surface_pressure(
        self,
        model,
        item_type: ItemType = ItemType.OBJECT
    ) -> List[AreaLoadSurfacePressure]:
        """Get area surface-pressure loads"""
        from PySap2000.loads.area_load import get_area_load_surface_pressure
        rows = get_area_load_surface_pressure(model, str(self.no), item_type)
        return [AreaLoadSurfacePressure(**vars(row)) for row in rows]
    
    def delete_load_surface_pressure(
        self,
        model,
        load_pattern: str,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """Delete area surface-pressure load"""
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.DeleteLoadSurfacePressure(str(self.no), load_pattern, item_type), context="AreaObj.DeleteLoadSurfacePressure")


    def set_load_temperature(
        self,
        model,
        load_pattern: str,
        load_type: AreaTempLoadType,
        value: float,
        pattern_name: str = "",
        replace: bool = True,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area temperature load
        
        Args:
            model: SapModel object
            load_pattern: Load-pattern name
            load_type: Temperature-load type (1=temperature, 3=temperature gradient)
            value: Temperature value
            pattern_name: Pattern name
            replace: Whether to replace existing loads
            item_type: Item type
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.SetLoadTemperature(
            str(self.no), load_pattern, int(load_type), value, pattern_name, replace, item_type
        ), context="AreaObj.SetLoadTemperature")
    
    def get_load_temperature(
        self,
        model,
        item_type: ItemType = ItemType.OBJECT
    ) -> List[AreaLoadTemperature]:
        """Get area temperature loads"""
        from PySap2000.loads.area_load import get_area_load_temperature
        rows = get_area_load_temperature(model, str(self.no), item_type)
        return [AreaLoadTemperature(**vars(row)) for row in rows]
    
    def delete_load_temperature(
        self,
        model,
        load_pattern: str,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """Delete area temperature load"""
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.DeleteLoadTemperature(str(self.no), load_pattern, item_type), context="AreaObj.DeleteLoadTemperature")
    
    def set_load_pore_pressure(
        self,
        model,
        load_pattern: str,
        value: float,
        pattern_name: str = "",
        replace: bool = True,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area pore-pressure load
        
        Args:
            model: SapModel object
            load_pattern: Load-pattern name
            value: Pore-pressure value
            pattern_name: Pattern name
            replace: Whether to replace existing loads
            item_type: Item type
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.SetLoadPorePressure(
            str(self.no), load_pattern, value, pattern_name, replace, item_type
        ), context="AreaObj.SetLoadPorePressure")
    
    def get_load_pore_pressure(
        self,
        model,
        item_type: ItemType = ItemType.OBJECT
    ) -> List[dict]:
        """Get area pore-pressure loads"""
        from PySap2000.loads.area_load import get_area_load_pore_pressure
        rows = get_area_load_pore_pressure(model, str(self.no), item_type)
        return [vars(row).copy() for row in rows]
    
    def delete_load_pore_pressure(
        self,
        model,
        load_pattern: str,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """Delete area pore-pressure load"""
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.DeleteLoadPorePressure(str(self.no), load_pattern, item_type), context="AreaObj.DeleteLoadPorePressure")
    
    def set_load_strain(
        self,
        model,
        load_pattern: str,
        component: AreaStrainComponent,
        value: float,
        replace: bool = True,
        pattern_name: str = "",
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area strain load
        
        Args:
            model: SapModel object
            load_pattern: Load-pattern name
            component: Strain component
            value: Strain value
            replace: Whether to replace existing loads
            pattern_name: Pattern name
            item_type: Item type
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.SetLoadStrain(
            str(self.no), load_pattern, int(component), value, replace, pattern_name, item_type
        ), context="AreaObj.SetLoadStrain")
    
    def get_load_strain(
        self,
        model,
        item_type: ItemType = ItemType.OBJECT
    ) -> List[dict]:
        """Get area strain loads"""
        from PySap2000.loads.area_load import get_area_load_strain
        rows = get_area_load_strain(model, str(self.no), item_type)
        return [vars(row).copy() for row in rows]
    
    def delete_load_strain(
        self,
        model,
        load_pattern: str,
        component: AreaStrainComponent,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """Delete area strain load"""
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.DeleteLoadStrain(str(self.no), load_pattern, int(component), item_type), context="AreaObj.DeleteLoadStrain")
    
    def set_load_rotate(
        self,
        model,
        load_pattern: str,
        value: float,
        replace: bool = True,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area rotation load
        
        Args:
            model: SapModel object
            load_pattern: Load-pattern name
            value: rotation speed (rad/s)
            replace: Whether to replace existing loads
            item_type: Item type
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.SetLoadRotate(
            str(self.no), load_pattern, value, replace, item_type
        ), context="AreaObj.SetLoadRotate")
    
    def get_load_rotate(
        self,
        model,
        item_type: ItemType = ItemType.OBJECT
    ) -> List[dict]:
        """Get area rotation loads"""
        from PySap2000.loads.area_load import get_area_load_rotate
        rows = get_area_load_rotate(model, str(self.no), item_type)
        return [vars(row).copy() for row in rows]
    
    def delete_load_rotate(
        self,
        model,
        load_pattern: str,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """Delete area rotation load"""
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.DeleteLoadRotate(str(self.no), load_pattern, item_type), context="AreaObj.DeleteLoadRotate")
    
    def set_load_uniform_to_frame(
        self,
        model,
        load_pattern: str,
        value: float,
        direction: AreaLoadDir = AreaLoadDir.GRAVITY,
        dist_type: AreaDistType = AreaDistType.TWO_WAY,
        replace: bool = True,
        csys: str = "Global",
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area uniform load transferred to frame
        
        Args:
            model: SapModel object
            load_pattern: Load-pattern name
            value: Load value (force per area)
            direction: Load direction
            dist_type: distribution type (one-way / two-way)
            replace: Whether to replace existing loads
            csys: Coordinate-system name
            item_type: Item type
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.SetLoadUniformToFrame(
            str(self.no), load_pattern, value, int(direction), int(dist_type),
            replace, csys, item_type
        ), context="AreaObj.SetLoadUniformToFrame")
    
    def get_load_uniform_to_frame(
        self,
        model,
        item_type: ItemType = ItemType.OBJECT
    ) -> List[dict]:
        """Get area uniform loads transferred to frame."""
        from PySap2000.loads.area_load import get_area_load_uniform_to_frame
        rows = get_area_load_uniform_to_frame(model, str(self.no), item_type)
        return [vars(row).copy() for row in rows]
    
    def delete_load_uniform_to_frame(
        self,
        model,
        load_pattern: str,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """Delete area uniform load transferred to frame."""
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.DeleteLoadUniformToFrame(str(self.no), load_pattern, item_type), context="AreaObj.DeleteLoadUniformToFrame")
    
    def set_load_wind_pressure(
        self,
        model,
        load_pattern: str,
        wind_pressure_type: AreaWindPressureType,
        cp: float = 0.0,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """
        Set area wind-pressure load
        
        Args:
            model: SapModel object
            load_pattern: Load-pattern name
            wind_pressure_type: Wind-pressure type
            cp: Wind-pressure coefficient (used for `FROM_CP`)
            item_type: Item type
            
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.SetLoadWindPressure_1(
            str(self.no), load_pattern, int(wind_pressure_type), cp, item_type
        ), context="AreaObj.SetLoadWindPressure_1")
    
    def get_load_wind_pressure(
        self,
        model,
        item_type: ItemType = ItemType.OBJECT
    ) -> List[dict]:
        """Get area wind-pressure loads"""
        from PySap2000.loads.area_load import get_area_load_wind_pressure
        rows = get_area_load_wind_pressure(model, str(self.no), item_type)
        return [vars(row).copy() for row in rows]
    
    def delete_load_wind_pressure(
        self,
        model,
        load_pattern: str,
        item_type: ItemType = ItemType.OBJECT
    ) -> int:
        """Delete area wind-pressure load"""
        invalidate_table_metadata(model)
        return com_ret(model.AreaObj.DeleteLoadWindPressure(str(self.no), load_pattern, item_type), context="AreaObj.DeleteLoadWindPressure")
