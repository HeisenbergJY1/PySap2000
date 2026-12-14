# -*- coding: utf-8 -*-
"""
model_extractor.py - Extract geometry data from SAP2000

Extracts element geometry from a SAP2000 model and converts it to a standard `Model3D` object.

Optimized version: uses `database_tables` for batch reads, greatly reducing API calls.
"""

from typing import List, Optional
from .element_geometry import Model3D, FrameElement3D, CableElement3D, Point3D
from ..section.frame_section import FrameSection, FrameSectionType, read_section_type, read_shape
from ..com_helper import (
    boolean, integer, optional_text, required_fields, required_values, valid_columns,
    valid_names, valid_numbers,
)
from ..config import config
from ..logger import get_logger

_logger = get_logger("geometry")


def _print_progress(current: int, total: int, bar_width: int = 30):
    """
    Print an aligned progress bar using block symbols.
    
    Args:
        current: Current progress
        total: Total count
        bar_width: Progress bar width (number of blocks)
    """
    if total == 0:
        return
    
    progress = current / total
    filled = int(bar_width * progress)
    
    # Build progress bar: `█` = completed, `░` = remaining
    bar = "█" * filled + "░" * (bar_width - filled)
    percent = int(progress * 100)
    
    # Compute total digit width for fixed-width alignment
    total_width = len(str(total))
    
    # Fixed-width formatting for alignment
    _logger.info(f"  [{bar}] {percent:3d}% ({current:>{total_width}}/{total})")


class ModelExtractor:
    """SAP2000 model geometry extractor"""
    
    def __init__(self, sap_model, unit_scale: Optional[float] = None):
        """
        Args:
            sap_model: SAP2000 `SapModel` object
            unit_scale: Optional explicit scale; otherwise infer metres from model units.
        """
        from PySap2000.global_parameters.units import Units
        from PySap2000.utils.validation import validate_positive
        self.model = sap_model
        if unit_scale is None:
            unit = Units.get_length_unit(Units.get_present_units(sap_model))
            unit_scale = {"m": 1.0, "mm": 0.001, "cm": 0.01, "in": 0.0254, "ft": 0.3048}[unit]
        self.unit_scale = validate_positive(unit_scale, "unit_scale")
    
    def extract_frame_elements(self, frame_names: List[str] = None, group_name: str = None) -> Model3D:
        """Extract the requested frame objects with shared endpoint/property reads."""
        from ._snapshot import ModelSnapshot
        with ModelSnapshot(self.model, group=group_name, unit_scale=self.unit_scale,
                           object_names={"frame": frame_names}) as snapshot:
            return self._extract_snapshot(snapshot, ("frame",), "SAP2000_Frame_Model")

    def extract_cable_elements(self, cable_names: List[str] = None, group_name: str = None) -> Model3D:
        """Extract the requested cable objects with shared endpoint/property reads."""
        from ._snapshot import ModelSnapshot
        with ModelSnapshot(self.model, group=group_name, unit_scale=self.unit_scale,
                           object_names={"cable": cable_names}) as snapshot:
            return self._extract_snapshot(snapshot, ("cable",), "SAP2000_Cable_Model")

    def extract_all_elements(self, group_name: str = None) -> Model3D:
        """Extract frames and cables, reading each shared joint only once."""
        from ._snapshot import ModelSnapshot
        with ModelSnapshot(self.model, group=group_name, unit_scale=self.unit_scale,
                           object_names={"frame": None, "cable": None}) as snapshot:
            return self._extract_snapshot(snapshot)

    # ==================== Batch extraction methods (optimized) ====================
    
    def extract_frame_elements_batch(self, group_name: str = None) -> Model3D:
        """Extract frame geometry using one operation-local model snapshot."""
        from ._snapshot import ModelSnapshot
        with ModelSnapshot(self.model, group=group_name, unit_scale=self.unit_scale) as snapshot:
            return self._extract_snapshot(snapshot, ("frame",), "SAP2000_Frame_Model")

    def extract_cable_elements_batch(self, group_name: str = None) -> Model3D:
        """Extract cable geometry using one operation-local model snapshot."""
        from ._snapshot import ModelSnapshot
        with ModelSnapshot(self.model, group=group_name, unit_scale=self.unit_scale) as snapshot:
            return self._extract_snapshot(snapshot, ("cable",), "SAP2000_Cable_Model")

    def extract_all_elements_batch(self, group_name: str = None) -> Model3D:
        """Share joint, connectivity and section reads across frames and cables."""
        from ._snapshot import ModelSnapshot
        with ModelSnapshot(self.model, group=group_name, unit_scale=self.unit_scale) as snapshot:
            return self._extract_snapshot(snapshot)

    def _extract_snapshot(self, snapshot, kinds=("frame", "cable"), model_name="SAP2000_Complete_Model", *, progress=None):
        from PySap2000.utils.progress import progress_reporter
        reporter = progress_reporter(progress)
        model_3d = Model3D(model_name=model_name)
        previous = getattr(self, "_active_snapshot", None)
        self._active_snapshot = snapshot
        try:
            for kind in kinds:
                reporter("Reading SAP2000 " + kind + " connectivity")
                connectivity = snapshot.connectivity(kind)
                for name, (joint_i, joint_j) in reporter.items("Reading SAP2000 " + kind + " geometry", connectivity.items()):
                    section_name = snapshot.section_name(kind, name)
                    groups = snapshot.groups(kind, name)
                    common = dict(
                        name=name,
                        point_i=Point3D(*snapshot.points[joint_i]),
                        point_j=Point3D(*snapshot.points[joint_j]),
                        section_name=section_name,
                        group=groups[0] if groups else "",
                    )
                    if kind == "frame":
                        section_type, params, material = self._get_section_info(section_name) if section_name else ("Unknown", {}, "")
                        element = FrameElement3D(
                            **common, section_type=section_type,
                            section_params=self._scale_section_params(params),
                            material=snapshot.material_override(name) or material,
                            local_axis_angle=snapshot.local_axis(kind, name),
                        )
                    else:
                        material, area, diameter = snapshot.cable_section(section_name) if section_name else ("", 0.0, 0.0)
                        if not section_name:
                            snapshot.issue("cable", name, "Cable property unavailable; displaying chord only")
                        element = CableElement3D(
                            **common, material=material, area=area, diameter=diameter,
                            section_type="Circle", section_params={"diameter": diameter},
                        )
                    model_3d.add_element(element)
        finally:
            self._active_snapshot = previous
        model_3d.issues = tuple(snapshot.issues)
        return model_3d

    def _scale_section_params(self, params: dict) -> dict:
        """
        Recursively scale section parameters
        
        For standard sections, scales numeric parameters directly.
        For SD and nonprismatic sections, recursively scales nested coordinates and dimensions.
        
        Args:
            params: Section parameter dictionary
            
        Returns:
            Scaled parameter dictionary
        """
        scale = self.unit_scale
        
        # SD sections: scale `points` coordinates in `shapes`
        if "shapes" in params:
            scaled_shapes = []
            for shape in params["shapes"]:
                scaled_shape = dict(shape)
                if "points" in scaled_shape and scaled_shape["points"]:
                    scaled_shape["points"] = [
                        (p[0] * scale, p[1] * scale) for p in scaled_shape["points"]
                    ]
                if "inner_points" in scaled_shape and scaled_shape["inner_points"]:
                    scaled_shape["inner_points"] = [
                        (p[0] * scale, p[1] * scale) for p in scaled_shape["inner_points"]
                    ]
                scaled_shapes.append(scaled_shape)
            return {"shapes": scaled_shapes}
        
        # Nonprismatic sections: recursively scale `start_section` and `end_section`
        if "segments" in params and "start_section" in params:
            scaled = dict(params)
            # Segment lengths also need scaling
            scaled_segments = []
            for seg in params.get("segments", []):
                s = dict(seg)
                s["length"] = s.get("length", 0) * scale
                scaled_segments.append(s)
            scaled["segments"] = scaled_segments
            
            for key in ("start_section", "end_section"):
                if key in scaled and scaled[key]:
                    sec = dict(scaled[key])
                    sec["params"] = self._scale_section_params(sec.get("params", {}))
                    scaled[key] = sec
            return scaled
        
        # Standard sections: scale numeric values directly
        return {k: v * scale if isinstance(v, (int, float)) else v
                for k, v in params.items()}
    
    def _get_frame_local_axis_angle(self, frame_name: str) -> float:
        """
        Get frame local-axis rotation angle
        
        Args:
            frame_name: Frame name
            
        Returns:
            Rotation angle (degrees)
        """
        name = str(frame_name)
        return required_values("FrameObj.GetLocalAxes", name,
                               lambda: self.model.FrameObj.GetLocalAxes(name, 0.0, False), valid_numbers, boolean)[0]
    
    def _get_section_info(self, section_name: str) -> tuple:
        snapshot = getattr(self, "_active_snapshot", None)
        if snapshot is not None:
            return snapshot.frame_section(section_name, lambda: self._read_section_info(section_name))
        return self._read_section_info(section_name)

    def _section_failure(self, section_name, exc):
        snapshot = getattr(self, "_active_snapshot", None)
        if snapshot is not None:
            snapshot.issue("section", section_name, exc)
        if config.strict_mode:
            raise exc

    def _read_section_info(self, section_name: str) -> tuple:
        """
        Get section type, parameters, and material
        
        Returns:
            (section_type, section_params, material)
        """
        try:
            section_name = str(section_name)
            kind = read_section_type(self.model, section_name)
            if kind == FrameSectionType.SD:
                return self._get_sd_section_info(section_name)
            if kind == FrameSectionType.VARIABLE:
                return self._get_nonprismatic_section_info(section_name)
            data = read_shape(self.model, section_name, kind, allow_empty_material=True)
            if data is None:
                raise ValueError(f"Unsupported frame section type {kind}")
            profile = {
                FrameSectionType.CIRCLE: "Circle", FrameSectionType.RECTANGULAR: "Rect",
                FrameSectionType.PIPE: "Pipe", FrameSectionType.BOX: "Box",
                FrameSectionType.I_SECTION: "I", FrameSectionType.CHANNEL: "Channel",
                FrameSectionType.T_SECTION: "Tee", FrameSectionType.ANGLE: "Angle",
                FrameSectionType.DOUBLE_ANGLE: "DblAngle",
            }.get(kind)
            if profile is None:
                return "Unknown", {}, data["material"]
            aliases = {"bottom_flange_width": "bottom_width", "back_to_back_distance": "separation",
                       "mirror_about_2": "mirror", "mirror_about_3": "mirror"}
            if profile == "I":
                aliases["width"] = "top_width"
            if profile == "Circle":
                aliases["outer_diameter"] = "diameter"
            params = {aliases.get(key, key): value for key, value in data.items()
                      if key not in {"file_name", "material", "color", "notes", "guid", "fillet_radius"}}
            return profile, params, data["material"]
        except Exception as exc:
            self._section_failure(section_name, exc)
            _logger.warning("Failed to read section %s: %s", section_name, exc)
            return "Unknown", {}, ""

    def _get_sd_section_info(self, section_name: str) -> tuple:
        """
        Get shape information for an SD (Section Designer) section
        
        Uses `GetSDSection` to get all sub-shape names,
        then calls matching `Get*` methods to extract profile data.
        
        Args:
            section_name: SD section name
            
        Returns:
            ("SD", {"shapes": [...]}, material)
        """
        try:
            def valid(material, count, names, kinds, design, color, notes, guid):
                return (optional_text(material) and valid_names(count, names) and valid_columns(count, kinds)
                        and all(map(integer, kinds or ())) and integer(design) and integer(color)
                        and optional_text(notes) and optional_text(guid))

            material, num_shapes, shape_names, shape_types, *_ = required_fields(
                "PropFrame.GetSDSection", section_name,
                lambda: self.model.PropFrame.GetSDSection(section_name, "", 0, [], [], 0, 0, "", ""),
                8, validate=valid,
            )
            material = material or ""
            shapes = []
            sd_shape = self.model.PropFrame.SDShape
            
            for i in range(num_shapes):
                s_name = shape_names[i]
                s_type = shape_types[i]
                
                shape_data = self._get_sd_shape_points(
                    sd_shape, section_name, s_name, s_type
                )
                if shape_data:
                    shapes.append(shape_data)
                else:
                    snapshot = getattr(self, "_active_snapshot", None)
                    if snapshot is not None:
                        snapshot.issue("section-shape", f"{section_name}/{s_name}",
                                       f"profile unavailable or unsupported (type {s_type})", skipped=True)
            
            if shapes:
                return ("SD", {"shapes": shapes}, material)
            else:
                return ("Unknown", {}, material)
                
        except Exception as e:
            self._section_failure(section_name, e)
            _logger.warning(f"Warning: Failed to get SD section '{section_name}'  info: {e}")
            return ("Unknown", {}, "")
    
    def _get_sd_shape_points(
        self, sd_shape, section_name: str, shape_name: str, shape_type: int
    ) -> Optional[dict]:
        """
        Get profile points for a single sub-shape in an SD section
        
        Args:
            sd_shape: `PropFrame.SDShape` COM object
            section_name: SD section name
            shape_name: Sub-shape name
            shape_type: Sub-shape type ID
            
        Returns:
            {"shape_type": int, "shape_name": str, "points": [...], "inner_points": [...]} or `None`
        """
        from .section_profile import (
            AngleProfile, BoxProfile, ChannelProfile, CircleProfile, DblAngleProfile,
            IProfile, PipeProfile, RectProfile, TeeProfile, _transform_points,
        )
        target = f"{section_name}/{shape_name}"
        result = {"shape_type": shape_type, "shape_name": shape_name}

        def read(method, *validators):
            return required_values("PropFrame.SDShape." + method, target,
                                   lambda: getattr(sd_shape, method)(section_name, shape_name), *validators)

        try:
            # Only out/in-out fields appear in COM replies. Name and ShapeName are inputs.
            header = (optional_text, optional_text, integer)
            if shape_type == 201:
                def valid(mat, overwrite, count, xs, ys, radii, color, reinforcement, rebar):
                    return (optional_text(mat) and optional_text(overwrite) and valid_columns(count, xs, ys, radii)
                            and count >= 3 and valid_numbers(*xs, *ys, *radii) and integer(color)
                            and boolean(reinforcement) and optional_text(rebar))

                _, _, _, xs, ys, *_ = required_fields(
                    "PropFrame.SDShape.GetPolygon", target,
                    lambda: sd_shape.GetPolygon(section_name, shape_name), 9, validate=valid,
                )
                result["points"] = list(zip(xs, ys))
                return result
            if shape_type == 101:
                _, _, _, xc, yc, height, width, rotation, _, _ = read(
                    "GetSolidRect", *header, *([valid_numbers] * 5), boolean, optional_text,
                )
                profile = RectProfile(width, height)
            elif shape_type == 102:
                _, _, _, xc, yc, diameter, *_ = read(
                    "GetSolidCircle", *header, *([valid_numbers] * 3), boolean, integer,
                    valid_numbers, valid_numbers, optional_text, optional_text,
                )
                rotation = 0.0
                profile = CircleProfile(diameter)
            elif shape_type == 8:
                _, _, xc, yc, thickness, width, rotation = read(
                    "GetPlate", optional_text, integer, *([valid_numbers] * 5),
                )
                profile = RectProfile(width, thickness)
            elif shape_type == 7:
                _, _, _, xc, yc, diameter, thickness = read("GetPipe", *header, *([valid_numbers] * 4))
                rotation = 0.0
                profile = PipeProfile(diameter, thickness)
            elif shape_type == 1:
                _, _, _, xc, yc, h, bf, tf, tw, bfb, tfb, rotation = read(
                    "GetISection", *header, *([valid_numbers] * 9),
                )
                profile = IProfile(h, bf, bfb, tw, tf, tfb)
            elif shape_type in (2, 3, 4, 5, 6):
                method, factory = {
                    2: ("GetChannel", ChannelProfile), 3: ("GetTee", TeeProfile),
                    4: ("GetAngle", AngleProfile), 5: ("GetDblAngle", DblAngleProfile),
                    6: ("GetTube", BoxProfile),
                }[shape_type]
                _, _, _, xc, yc, *dimensions, rotation = read(
                    method, *header, *([valid_numbers] * (8 if shape_type == 5 else 7)),
                )
                profile = factory(*dimensions)
            else:
                return None
            result["points"] = _transform_points(profile.get_profile_points(), xc, yc, rotation)
            if shape_type in (6, 7):
                result["inner_points"] = _transform_points(profile.get_inner_profile_points(), xc, yc, rotation)
            return result
        except Exception as exc:
            self._section_failure(target, exc)
            _logger.warning("Failed to read SD shape %s: %s", target, exc)
            return None

    def _get_nonprismatic_section_info(self, section_name: str) -> tuple:
        """
        Get section information for a nonprismatic section
        
        A nonprismatic section contains multiple segments, each with start/end sections.
        Returns start/end section profile data for rendering.
        
        Args:
            section_name: Nonprismatic section name
            
        Returns:
            ("NonPrismatic", {"segments": [...], "start_section": {...}, "end_section": {...}}, material)
        """
        try:
            section = FrameSection(name=section_name)
            section._get_nonprismatic(self.model)
            num_segments = section.np_num_segments
            start_secs, end_secs = section.np_start_secs, section.np_end_secs
            lengths, length_types = section.np_lengths, section.np_length_types
            ei33, ei22 = section.np_ei33, section.np_ei22

            # Build segment information
            segments = []
            for i in range(num_segments):
                segments.append({
                    "start_sec": start_secs[i],
                    "end_sec": end_secs[i],
                    "length": lengths[i],
                    "length_type": length_types[i],
                    "ei33": ei33[i],
                    "ei22": ei22[i],
                })
            
            # Get start section (first segment) and end section (last segment)
            first_sec_name = start_secs[0] if start_secs else ""
            last_sec_name = end_secs[-1] if end_secs else ""
            
            start_info = self._get_section_info(first_sec_name) if first_sec_name else ("Unknown", {}, "")
            end_info = self._get_section_info(last_sec_name) if last_sec_name else ("Unknown", {}, "")
            
            material = start_info[2] or end_info[2] or ""
            
            params = {
                "segments": segments,
                "start_section": {
                    "name": first_sec_name,
                    "type": start_info[0],
                    "params": start_info[1],
                },
                "end_section": {
                    "name": last_sec_name,
                    "type": end_info[0],
                    "params": end_info[1],
                },
            }
            
            return ("NonPrismatic", params, material)
            
        except Exception as e:
            self._section_failure(section_name, e)
            _logger.warning(f"Warning: Failed to get nonprismatic section '{section_name}'  info: {e}")
            return ("Unknown", {}, "")
