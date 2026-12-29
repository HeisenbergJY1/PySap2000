# -*- coding: utf-8 -*-
"""
frame.py - Frame element data object.

Maps to SAP2000 `FrameObj`.

This is a pure data class that only contains core CRUD behavior.
For extended behavior such as loads, releases, and modifiers, use:
- `loads/frame_load.py` for loads
- the `frame/` package for sections, releases, modifiers, and related helpers

API Reference:
    - AddByCoord(xi, yi, zi, xj, yj, zj, Name, PropName, UserName, CSys) -> Long
    - AddByPoint(Point1, Point2, Name, PropName, UserName) -> Long
    - GetPoints(Name, Point1, Point2) -> Long
    - GetSection(Name, PropName, SAuto) -> Long
    - SetSection(Name, PropName, ItemType) -> Long
    - Count() -> Long
    - GetNameList() -> (NumberNames, MyName[], ret)
    - Delete(Name) -> Long

Usage:
    from PySap2000.structure_core import Frame
    
    # Create a frame by point names
    frame = Frame(no=1, start_point="1", end_point="2", section="W14X30")
    frame._create(model)
    
    # Create a frame by coordinates
    frame = Frame(
        no=2, 
        start_x=0, start_y=0, start_z=0,
        end_x=10, end_y=0, end_z=0,
        section="W14X30"
    )
    frame._create(model)
    
    # Fetch a frame
    frame = Frame.get_by_name(model, "1")
    print(f"Section: {frame.section}")
"""

import math
from dataclasses import dataclass, field
from typing import ClassVar, List, Optional, Tuple, Union

from PySap2000._creation import creation_names, creation_write, invalidate_creation_names
from PySap2000._names import NameInput, normalize_names
from PySap2000._loaded import LoadedFields, fresh_read
from PySap2000._mutation import invalidate_table_metadata
from PySap2000.batch import CreateSkip
from PySap2000.com_helper import (
    com_ret,
    propagate_com_error,
    read_name_list,
    required_fields,
    valid_name,
    valid_numbers,
)
from PySap2000.contracts import model_operation

# Import enums from the frame package to avoid duplication.
from PySap2000.frame.enums import (
    SECTION_TYPE_NAMES,
    FrameReleaseType,
    FrameSectionType,
    FrameType,
    ItemType,
)


# Map section types to SAP2000 getter methods.
SECTION_TYPE_METHOD_MAP = {
    FrameSectionType.I_SECTION: 'GetISection_1',
    FrameSectionType.PIPE: 'GetPipe',
    FrameSectionType.BOX: 'GetTube_1',
    FrameSectionType.CIRCLE: 'GetCircle',
    FrameSectionType.RECTANGULAR: 'GetRectangle',
}


@dataclass
class Frame(LoadedFields):
    """
    Frame element data object.

    Maps to SAP2000 `FrameObj`.
    
    Attributes:
        no: Frame identifier or name
        start_point: Start point name (I-End)
        end_point: End point name (J-End)
        section: Section name
        s_auto: Auto-select list name
        material: Material name
    """
    
    # Required attribute
    no: Union[int, str] = None
    
    # Definition by points
    start_point: Optional[Union[int, str]] = None
    end_point: Optional[Union[int, str]] = None
    
    # Definition by coordinates
    start_x: Optional[float] = None
    start_y: Optional[float] = None
    start_z: Optional[float] = None
    end_x: Optional[float] = None
    end_y: Optional[float] = None
    end_z: Optional[float] = None
    
    # Section and material
    section: str = ""
    s_auto: str = ""
    section_type: Optional[FrameSectionType] = None
    section_type_name: str = ""
    material: Optional[str] = None
    
    # Frame properties
    type: FrameType = FrameType.BEAM
    local_axis_angle: float = 0.0
    advanced_axes: bool = False
    
    # End releases (U1, U2, U3, R1, R2, R3)
    release_i: Tuple[bool, ...] = field(default_factory=lambda: (False,)*6)
    release_j: Tuple[bool, ...] = field(default_factory=lambda: (False,)*6)
    
    # Read-only attributes
    length: Optional[float] = field(default=None, repr=False)
    weight: Optional[float] = None  # Mass [kg]; None until calculated
    guid: Optional[str] = None
    
    # Optional attributes
    coordinate_system: str = "Global"
    comment: str = ""
    material_overwrite: Optional[str] = None  # Read only when requested from the assignment table.

    # Class metadata
    _object_type: ClassVar[str] = "FrameObj"
    
    # ==================== Core CRUD Methods ====================
    
    def _create(self, model) -> int:
        """
        Create the frame in SAP2000.
        
        Returns:
            `0` on success
        """
        from PySap2000.logger import get_logger
        _log = get_logger("frame")

        from PySap2000.utils.validation import validate_object_name, validate_line_geometry
        validate_line_geometry(self)

        user_name = validate_object_name(self.no, allow_empty=True)
        section = self.section if self.section else "Default"

        # Check whether the frame name already exists
        if user_name:
            try:
                existing = creation_names(model, self._object_type)
                if user_name in existing:
                    _log.warning(f"Frame '{user_name}' already exists, skipped")
                    return CreateSkip.ALREADY_EXISTS
            except Exception as _com_exc:
                propagate_com_error(_com_exc, context="structure_core/frame.py")
                pass

        # Create by coordinates
        if self.start_x is not None and self.end_x is not None:
            # Check whether the section exists
            self._check_section_exists(model, section, _log)
            invalidate_table_metadata(model)
            return creation_write(lambda: model.FrameObj.AddByCoord(
                self.start_x, self.start_y or 0, self.start_z or 0,
                self.end_x, self.end_y or 0, self.end_z or 0,
                "", section, user_name, self.coordinate_system
            ), context="FrameObj.AddByCoord", assign_to=self)
        
        # Create by points
        if self.start_point is not None and self.end_point is not None:
            # Check whether the points exist
            self._check_points_exist(model, _log)
            # Check whether the section exists
            self._check_section_exists(model, section, _log)

            invalidate_table_metadata(model)
            return creation_write(lambda: model.FrameObj.AddByPoint(
                str(self.start_point), str(self.end_point),
                "", section, user_name
            ), context="FrameObj.AddByPoint", assign_to=self)
        
        from PySap2000.exceptions import FrameError
        raise FrameError("Frame creation requires points or coordinates")

    def _check_points_exist(self, model, _log):
        """Warn if end points are missing from the model."""
        try:
            names = creation_names(model, "PointObj")
            for pt, label in [(self.start_point, "start_point"), (self.end_point, "end_point")]:
                if str(pt) not in names:
                    _log.warning(f"Point {pt} ({label}) not found")
        except Exception as _com_exc:
            propagate_com_error(_com_exc, context="structure_core/frame.py")
            pass

    def _check_section_exists(self, model, section, _log):
        """Warn if the section is missing from the model."""
        if section == "Default":
            return
        try:
            names = creation_names(model, "PropFrame")
            if section not in names:
                _log.warning(f"Section '{section}' not found")
        except Exception as _com_exc:
            propagate_com_error(_com_exc, context="structure_core/frame.py")
            pass
    
    @fresh_read
    def _get(self, model, *, include_details: bool = True, calculate_weight: bool = True) -> 'Frame':
        """Read basic data, optionally enriching it with detail and mass.

        Existing callers keep the full read. Use ``get_basic`` when only
        connectivity and section assignment are needed.
        """
        no_str = str(self.no)
        start, end = self.get_endpoints(model, no_str)
        section, auto = required_fields("FrameObj.GetSection", no_str, lambda: model.FrameObj.GetSection(no_str),
                                        2, validate=lambda name, auto: valid_name(name) and isinstance(auto, str))
        self.start_point, self.end_point = start, end
        self.section, self.s_auto = section, auto or ""
        self._mark_loaded("start_point", "end_point", "section", "s_auto")
        if include_details:
            self._get_section_type(model)
            self._get_local_axes(model)
            self._get_releases(model)
            self._get_guid(model)
            self._calculate_length(model)
        if calculate_weight:
            self._calculate_weight(model)
        else:
            self.weight = None
        return self

    def _delete(self, model) -> int:
        """Delete the frame from SAP2000."""
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        return com_ret(model.FrameObj.Delete(str(self.no)), context="FrameObj.Delete")

    def change_name(self, model, new_name: str) -> int:
        """
        Change the frame name.

        Args:
            model: `SapModel` object
            new_name: New frame name

        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        ret = com_ret(model.FrameObj.ChangeName(str(self.no), new_name), context="FrameObj.ChangeName")
        if ret == 0:
            self.no = new_name
        return ret
    
    def _update(self, model) -> int:
        """Update the assigned frame section."""
        from PySap2000.logger import get_logger
        _log = get_logger("frame")
        if self.section:
            self._check_section_exists(model, self.section, _log)
            invalidate_table_metadata(model)
            return com_ret(model.FrameObj.SetSection(str(self.no), self.section, ItemType.OBJECT), context="FrameObj.SetSection")
        return 0
    
    # ==================== Internal Helpers ====================
    
    def _get_section_type(self, model):
        """Fetch the section type."""
        from PySap2000.section.frame_section import read_section_type
        kind = read_section_type(model, self.section)
        try:
            self.section_type = FrameSectionType(kind)
        except ValueError:
            self.section_type = None
            self.section_type_name = f"Unknown type ({kind})"
        else:
            self.section_type_name = SECTION_TYPE_NAMES.get(self.section_type, self.section_type.name)
        self._mark_loaded("section_type", "section_type_name")

    def _get_local_axes(self, model):
        name = str(self.no)
        self.local_axis_angle, self.advanced_axes = required_fields(
            "FrameObj.GetLocalAxes", name, lambda: model.FrameObj.GetLocalAxes(name), 2,
            validate=lambda angle, advanced: valid_numbers(angle) and isinstance(advanced, bool),
        )
        self._mark_loaded("local_axis_angle", "advanced_axes")

    def _get_releases(self, model):
        from PySap2000.frame.release import get_frame_release

        release = get_frame_release(model, str(self.no))
        self.release_i, self.release_j = release.release_i, release.release_j
        self._mark_loaded("release_i", "release_j")

    def _get_guid(self, model):
        name = str(self.no)
        self.guid, = required_fields("FrameObj.GetGUID", name, lambda: model.FrameObj.GetGUID(name),
                                     1, validate=valid_name)
        self._mark_loaded("guid")

    def _calculate_length(self, model, point_cache: dict = None):
        """Compute length without loading point selection/GUID state or rounding."""
        coordinates = []
        for name in (str(self.start_point), str(self.end_point)):
            point = point_cache.get(name) if point_cache is not None else None
            if point is None:
                point = required_fields("PointObj.GetCoordCartesian", name,
                                        lambda: model.PointObj.GetCoordCartesian(name), 3, validate=valid_numbers)
                if point_cache is not None:
                    point_cache[name] = point
            coordinates.append(point)
        length = math.dist(*coordinates)
        if not math.isfinite(length):
            raise ValueError(f"Frame {self.no}: coordinates must be finite")
        self.length = length
        self._mark_loaded("length")

    def _calculate_weight(self, model, *, _units_context: bool = False) -> float:
        """Read mass in kg using the same validated path as model statistics."""
        return self.calculate_weights_batch(model, [self])[str(self.no)]

    # ==================== Static Methods ====================
    
    @staticmethod
    @model_operation(read_only=True)
    def get_endpoints(model, name: str) -> Tuple[str, str]:
        """Read the two required endpoint names without a section or coordinates."""
        name = str(name)
        return required_fields("FrameObj.GetPoints", name, lambda: model.FrameObj.GetPoints(name),
                               2, validate=lambda a, b: valid_name(a) and valid_name(b))

    @staticmethod
    def get_count(model) -> int:
        """Return the total number of frames."""
        return model.FrameObj.Count()
    
    @staticmethod
    @model_operation(read_only=True)
    def get_name_list(model) -> List[str]:
        """Return the list of all frame names."""
        return read_name_list(model, "FrameObj")
    
    @staticmethod
    @model_operation(read_only=True)
    def get_section_name_list(model) -> List[str]:
        """Return the list of all frame section names."""
        return read_name_list(model, "PropFrame")
    
    # ==================== Class Methods ====================
    
    @classmethod
    @model_operation(read_only=True, calculations=('length', 'mass_kg'))
    def get_by_name(cls, model, name: str, *, include_details: bool = True,
                    calculate_weight: bool = True) -> 'Frame':
        """Read a frame, keeping the historical full read by default."""
        return cls(no=name)._get(model, include_details=include_details,
                                 calculate_weight=calculate_weight)

    @classmethod
    @model_operation(read_only=True)
    def get_basic(cls, model, name: str) -> 'Frame':
        """Read only endpoints and section assignment (two COM calls)."""
        return cls.get_by_name(model, name, include_details=False, calculate_weight=False)

    @classmethod
    @model_operation(read_only=True, calculations=('length',))
    def get_all(cls, model, names: Optional[NameInput] = None, *, include_length: bool = True,
                include_material_overwrite: bool = False) -> List['Frame']:
        """
        Fetch all frames using the Database Tables API.

        Compared with per-object COM calls, this approach dramatically reduces
        call count and is much faster for large models.
        
        Args:
            model: `SapModel` object
            names: Optional frame name list; `None` fetches all frames
            include_length: False skips the joint-coordinate table and length calculation.
            include_material_overwrite: Read MatProp with AnalSect in the same projection.
            
        Returns:
            List of `Frame` objects
            
        Example:
            frames = Frame.get_all(model)
            for f in frames:
                print(f"{f.no}: {f.section}, L={f.length}")
        """
        from PySap2000.database_tables import DatabaseTables
        from PySap2000.database_tables._required import object_rows
        from PySap2000.structure_core.point import Point
        target = cls.get_name_list(model) if names is None else normalize_names(names)
        if not target:
            return []
        with DatabaseTables.read_scope(model):
            links = object_rows(model, "Connectivity - Frame", "Frame", ("JointI", "JointJ"), target)
            fields = ("AnalSect", "MatProp") if include_material_overwrite else ("AnalSect",)
            sections = object_rows(model, "Frame Section Assignments", "Frame", fields, target, optional=("AutoSelect",))
            if include_material_overwrite:
                from PySap2000.statistics.frame_quantity import material_overwrite
            frames = []
            for name, row in links.items():
                assignment = sections[name]
                frame = cls(no=name, start_point=row["JointI"], end_point=row["JointJ"],
                            section=assignment["AnalSect"], s_auto=assignment.get("AutoSelect") or "")
                frame._mark_loaded("start_point", "end_point", "section")
                if include_material_overwrite:
                    frame.material_overwrite = material_overwrite(assignment["MatProp"])
                    frame._mark_loaded("material_overwrite")
                if "AutoSelect" in assignment:
                    frame._mark_loaded("s_auto")
                frames.append(frame)
            if include_length:
                joints = {row[key] for row in links.values() for key in ("JointI", "JointJ")}
                coords = {p.no: (p.x, p.y, p.z) for p in Point.get_all(model, names=list(joints))}
                for frame in frames:
                    frame._calculate_length(model, point_cache=coords)
        return frames

    # ==================== Batch Methods ====================
    
    @classmethod
    @model_operation(read_only=True, calculations=('mass_kg',))
    def calculate_weights_batch(cls, model, frames: List['Frame'] = None) -> dict:
        """Return masses in kg, sharing section/material reads within this call.

        Values are committed to supplied objects only after the entire read
        succeeds. Display units are never changed. Model assignments (including overrides) are
        authoritative; missing required data raises a contextual error.
        """
        from PySap2000.statistics._usage import calculate
        from PySap2000.statistics.frame_mass import FrameMass
        if frames is not None and not frames:
            return {}
        weights = {}
        calculate(model, "Frame", None if frames is None else [str(f.no) for f in frames],
                  None, FrameMass(), object_weights=weights)
        if frames is not None:
            for frame in frames:
                frame.weight = weights[str(frame.no)]
                frame._mark_loaded("weight")
        return weights

    @classmethod
    def create_batch(
        cls, 
        model, 
        frames: List['Frame']
    ) -> Tuple[List['Frame'], List[Tuple[str, str]]]:
        """
        Create frames in batch mode.
        
        Args:
            model: `SapModel` object
            frames: Frames to create
            
        Returns:
            Tuple of successful frames and failed `(name, error)` pairs
            
        Example:
            frames = [
                Frame(no="F1", start_point="1", end_point="2", section="W14X30"),
                Frame(no="F2", start_point="2", end_point="3", section="W14X30"),
            ]
            succeeded, failed = Frame.create_batch(model, frames)
            print(f"Succeeded: {len(succeeded)}, Failed: {len(failed)}")
        """
        succeeded = []
        failed = []
        
        from PySap2000._creation import creation_scope, created, invalidate_creation_names
        with creation_scope(model):
            for frame in frames:
                try:
                    ret = frame._create(model)
                    if ret == 0:
                        created(model, frame)
                        succeeded.append(frame)
                    else:
                        if ret is not CreateSkip.ALREADY_EXISTS:
                            invalidate_creation_names(model)
                        failed.append((str(frame.no), f"Return code: {ret}"))
                except Exception as e:
                    invalidate_creation_names(model)
                    propagate_com_error(e, context="structure_core/frame.py")
                    failed.append((str(frame.no), str(e)))
            
        return succeeded, failed
    
    @classmethod
    def delete_batch(
        cls, 
        model, 
        names: NameInput
    ) -> Tuple[List[str], List[Tuple[str, str]]]:
        """
        Delete frames in batch mode.
        
        Args:
            model: `SapModel` object
            names: One frame name or an iterable of names to delete
            
        Returns:
            Tuple of successful names and failed `(name, error)` pairs
            
        Example:
            succeeded, failed = Frame.delete_batch(model, ["F1", "F2", "F3"])
        """
        succeeded = []
        failed = []
        
        for name in normalize_names(names):
            try:
                invalidate_table_metadata(model)
                invalidate_creation_names(model)
                ret = com_ret(model.FrameObj.Delete(str(name)), context="FrameObj.Delete")
                if ret == 0:
                    succeeded.append(name)
                else:
                    failed.append((name, f"Return code: {ret}"))
            except Exception as e:
                propagate_com_error(e, context="structure_core/frame.py")
                failed.append((name, str(e)))
        
        return succeeded, failed
    
    @classmethod
    def set_section_batch(
        cls, 
        model, 
        names: NameInput,
        section: str
    ) -> Tuple[List[str], List[Tuple[str, str]]]:
        """
        Assign a section to multiple frames.
        
        Args:
            model: `SapModel` object
            names: One frame name or an iterable of names
            section: Section name
            
        Returns:
            Tuple of successful names and failed `(name, error)` pairs
            
        Example:
            succeeded, failed = Frame.set_section_batch(
                model, 
                ["F1", "F2", "F3"], 
                "W21X44"
            )
        """
        from PySap2000.utils.validation import validate_object_name
        section = validate_object_name(section)
        succeeded = []
        failed = []
        
        for name in normalize_names(names):
            try:
                invalidate_table_metadata(model)
                ret = com_ret(model.FrameObj.SetSection(str(name), section, ItemType.OBJECT), context="FrameObj.SetSection")
                if ret == 0:
                    succeeded.append(name)
                else:
                    failed.append((name, f"Return code: {ret}"))
            except Exception as e:
                propagate_com_error(e, context="structure_core/frame.py")
                failed.append((name, str(e)))
        
        return succeeded, failed
