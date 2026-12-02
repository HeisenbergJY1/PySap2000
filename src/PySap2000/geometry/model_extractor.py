# -*- coding: utf-8 -*-
"""
model_extractor.py - Extract geometry data from SAP2000

Extracts element geometry from a SAP2000 model and converts it to a standard `Model3D` object.

Optimized version: uses `database_tables` for batch reads, greatly reducing API calls.
"""

from typing import List, Optional
from .element_geometry import Model3D, FrameElement3D, CableElement3D, Point3D
from ..section.frame_section import FrameSection
from ..com_helper import com_ret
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

    def _extract_snapshot(self, snapshot, kinds=("frame", "cable"), model_name="SAP2000_Complete_Model"):
        model_3d = Model3D(model_name=model_name)
        previous = getattr(self, "_active_snapshot", None)
        self._active_snapshot = snapshot
        try:
            for kind in kinds:
                for name, (joint_i, joint_j) in snapshot.connectivity(kind).items():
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
        try:
            ret = self.model.FrameObj.GetLocalAxes(str(frame_name), 0.0, False)
            if isinstance(ret, (list, tuple)) and len(ret) >= 1:
                return float(ret[0])
        except Exception:
            pass
        return 0.0
    
    def _get_section_info(self, section_name: str) -> tuple:
        snapshot = getattr(self, "_active_snapshot", None)
        if snapshot is not None:
            return snapshot.frame_section(section_name, lambda: self._read_section_info(section_name))
        return self._read_section_info(section_name)

    def _checked_section_result(self, result, section_name):
        if com_ret(result, context=f"section({section_name})") != 0:
            raise ValueError(f"section {section_name} read failed")
        return result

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
            # Ensure `section_name` is a string
            section_name = str(section_name)
            
            # Get section type.
            ret = self._checked_section_result(self.model.PropFrame.GetTypeOAPI(section_name), section_name)
            if not isinstance(ret, (list, tuple)) or len(ret) < 2 or ret[-1] != 0:
                return ("Unknown", {}, "")
            
            type_val = ret[0]
            
            # Circle section (9)
            if type_val == 9:
                ret = self._checked_section_result(self.model.PropFrame.GetCircle(section_name), section_name)
                if isinstance(ret, (list, tuple)) and ret[-1] == 0 and len(ret) >= 3:
                    material = ret[1] or "" if len(ret) >= 2 else ""
                    return ("Circle", {"diameter": ret[2]}, material)
            
            # Rectangle section (8)
            elif type_val == 8:
                ret = self._checked_section_result(self.model.PropFrame.GetRectangle(section_name), section_name)
                if isinstance(ret, (list, tuple)) and ret[-1] == 0 and len(ret) >= 4:
                    material = ret[1] or "" if len(ret) >= 2 else ""
                    return ("Rect", {"height": ret[2], "width": ret[3]}, material)
            
            # Pipe section (7)
            elif type_val == 7:
                ret = self._checked_section_result(self.model.PropFrame.GetPipe(section_name), section_name)
                if isinstance(ret, (list, tuple)) and ret[-1] == 0 and len(ret) >= 4:
                    material = ret[1] or "" if len(ret) >= 2 else ""
                    return ("Pipe", {
                        "outer_diameter": ret[2],
                        "wall_thickness": ret[3]
                    }, material)
            
            # Box section (6)
            elif type_val == 6:
                ret = self._checked_section_result(self.model.PropFrame.GetTube_1(section_name), section_name)
                if isinstance(ret, (list, tuple)) and ret[-1] == 0 and len(ret) >= 6:
                    material = ret[1] or "" if len(ret) >= 2 else ""
                    return ("Box", {
                        "height": ret[2],
                        "width": ret[3],
                        "flange_thickness": ret[4],
                        "web_thickness": ret[5]
                    }, material)
            
            # I-section (1)
            elif type_val == 1:
                ret = self._checked_section_result(self.model.PropFrame.GetISection_1(section_name), section_name)
                if isinstance(ret, (list, tuple)) and ret[-1] == 0 and len(ret) >= 8:
                    material = ret[1] or "" if len(ret) >= 2 else ""
                    return ("I", {
                        "height": ret[2],
                        "top_width": ret[3],
                        "flange_thickness": ret[4],
                        "web_thickness": ret[5],
                        "bottom_width": ret[6],
                        "bottom_flange_thickness": ret[7]
                    }, material)
            
            # Channel section (2)
            elif type_val == 2:
                ret = self._checked_section_result(self.model.PropFrame.GetChannel_2(section_name), section_name)
                if isinstance(ret, (list, tuple)) and ret[-1] == 0 and len(ret) >= 7:
                    material = ret[1] or "" if len(ret) >= 2 else ""
                    return ("Channel", {
                        "height": ret[2],
                        "width": ret[3],
                        "flange_thickness": ret[4],
                        "web_thickness": ret[5],
                        "mirror": ret[6]
                    }, material)
            
            # Tee section (3)
            elif type_val == 3:
                ret = self._checked_section_result(self.model.PropFrame.GetTee_1(section_name), section_name)
                if isinstance(ret, (list, tuple)) and ret[-1] == 0 and len(ret) >= 7:
                    material = ret[1] or "" if len(ret) >= 2 else ""
                    return ("Tee", {
                        "height": ret[2],
                        "width": ret[3],
                        "flange_thickness": ret[4],
                        "web_thickness": ret[5],
                        "mirror": ret[6]
                    }, material)
            
            # Angle section (4)
            elif type_val == 4:
                ret = self._checked_section_result(self.model.PropFrame.GetAngle_1(section_name), section_name)
                if isinstance(ret, (list, tuple)) and ret[-1] == 0 and len(ret) >= 6:
                    material = ret[1] or "" if len(ret) >= 2 else ""
                    return ("Angle", {
                        "height": ret[2],
                        "width": ret[3],
                        "flange_thickness": ret[4],
                        "web_thickness": ret[5]
                    }, material)
            
            # Double-angle section (5)
            elif type_val == 5:
                ret = self._checked_section_result(self.model.PropFrame.GetDblAngle_2(section_name), section_name)
                if isinstance(ret, (list, tuple)) and ret[-1] == 0 and len(ret) >= 8:
                    material = ret[1] or "" if len(ret) >= 2 else ""
                    return ("DblAngle", {
                        "height": ret[2],
                        "width": ret[3],
                        "flange_thickness": ret[4],
                        "web_thickness": ret[5],
                        "separation": ret[6]
                    }, material)
            
            # SD section (13) - Section Designer custom section
            elif type_val == 13:
                return self._get_sd_section_info(section_name)
            
            # Nonprismatic section (14)
            elif type_val == 14:
                return self._get_nonprismatic_section_info(section_name)
            
            # Unknown/unmatched type: use `FrameSection` for material fallback
            material = ""
            try:
                section = FrameSection.get_by_name(self.model, section_name)
                material = section.material or ""
            except Exception:
                pass
            return ("Unknown", {}, material)
            
        except Exception as e:
            self._section_failure(section_name, e)
            _logger.warning(f"Warning: Failed to get section '{section_name}'  info: {e}")
            return ("Unknown", {}, "")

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
        from .section_profile import (
            CircleProfile, RectProfile, IProfile, PipeProfile, BoxProfile,
            ChannelProfile, TeeProfile, AngleProfile, DblAngleProfile,
            rotate_profile_points, _transform_points
        )
        
        try:
            ret = self.model.PropFrame.GetSDSection(
                section_name, "", 0, [], [], 0, 0, "", ""
            )
            self._checked_section_result(ret, section_name)
            if not isinstance(ret, (list, tuple)) or len(ret) < 5:
                return ("Unknown", {}, "")
            
            material = ret[0] or ""
            num_shapes = ret[1]
            shape_names = ret[2] if ret[2] else []
            shape_types = ret[3] if ret[3] else []
            
            shapes = []
            sd_shape = self.model.PropFrame.SDShape
            
            for i in range(num_shapes):
                s_name = shape_names[i] if i < len(shape_names) else ""
                s_type = shape_types[i] if i < len(shape_types) else 0
                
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
    ) -> dict:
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
            CircleProfile, RectProfile, IProfile, PipeProfile, BoxProfile,
            ChannelProfile, TeeProfile, AngleProfile,
            _transform_points
        )
        
        try:
            # 1 = I-section
            if shape_type == 1:
                r = sd_shape.GetISection(section_name, shape_name, "", "", 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
                self._checked_section_result(r, f"{section_name}/{shape_name}")
                if isinstance(r, (list, tuple)) and len(r) >= 14 and r[-1] == 0:
                    xc, yc = r[4], r[5]
                    h, bf, tf, tw, bfb, tfb = r[6], r[7], r[8], r[9], r[10], r[11]
                    rot = r[12]
                    profile = IProfile(h, bf, bfb, tw, tf, tfb)
                    pts = _transform_points(profile.get_profile_points(), xc, yc, rot)
                    return {"shape_type": shape_type, "shape_name": shape_name, "points": pts}
            
            # 2 = Channel
            elif shape_type == 2:
                r = sd_shape.GetChannel(section_name, shape_name, "", "", 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
                self._checked_section_result(r, f"{section_name}/{shape_name}")
                if isinstance(r, (list, tuple)) and len(r) >= 12 and r[-1] == 0:
                    xc, yc = r[4], r[5]
                    h, bf, tf, tw = r[6], r[7], r[8], r[9]
                    rot = r[10]
                    profile = ChannelProfile(h, bf, tf, tw)
                    pts = _transform_points(profile.get_profile_points(), xc, yc, rot)
                    return {"shape_type": shape_type, "shape_name": shape_name, "points": pts}
            
            # 3 = Tee
            elif shape_type == 3:
                r = sd_shape.GetTee(section_name, shape_name, "", "", 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
                self._checked_section_result(r, f"{section_name}/{shape_name}")
                if isinstance(r, (list, tuple)) and len(r) >= 12 and r[-1] == 0:
                    xc, yc = r[4], r[5]
                    h, bf, tf, tw = r[6], r[7], r[8], r[9]
                    rot = r[10]
                    profile = TeeProfile(h, bf, tf, tw)
                    pts = _transform_points(profile.get_profile_points(), xc, yc, rot)
                    return {"shape_type": shape_type, "shape_name": shape_name, "points": pts}
            
            # 4 = Angle
            elif shape_type == 4:
                r = sd_shape.GetAngle(section_name, shape_name, "", "", 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
                self._checked_section_result(r, f"{section_name}/{shape_name}")
                if isinstance(r, (list, tuple)) and len(r) >= 12 and r[-1] == 0:
                    xc, yc = r[4], r[5]
                    h, bf, tf, tw = r[6], r[7], r[8], r[9]
                    rot = r[10]
                    profile = AngleProfile(h, bf, tf, tw)
                    pts = _transform_points(profile.get_profile_points(), xc, yc, rot)
                    return {"shape_type": shape_type, "shape_name": shape_name, "points": pts}
            
            # 5 = Double Angle
            elif shape_type == 5:
                r = sd_shape.GetDblAngle(section_name, shape_name, "", "", 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
                self._checked_section_result(r, f"{section_name}/{shape_name}")
                if isinstance(r, (list, tuple)) and len(r) >= 13 and r[-1] == 0:
                    xc, yc = r[4], r[5]
                    h, w, tf, tw, dis = r[6], r[7], r[8], r[9], r[10]
                    rot = r[11]
                    from .section_profile import DblAngleProfile
                    profile = DblAngleProfile(h, w, tf, tw, dis)
                    pts = _transform_points(profile.get_profile_points(), xc, yc, rot)
                    return {"shape_type": shape_type, "shape_name": shape_name, "points": pts}
            
            # 6 = Box/Tube
            elif shape_type == 6:
                r = sd_shape.GetTube(section_name, shape_name, "", "", 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
                self._checked_section_result(r, f"{section_name}/{shape_name}")
                if isinstance(r, (list, tuple)) and len(r) >= 12 and r[-1] == 0:
                    xc, yc = r[4], r[5]
                    h, w, tf, tw = r[6], r[7], r[8], r[9]
                    rot = r[10]
                    profile = BoxProfile(h, w, tf, tw)
                    outer = _transform_points(profile.get_profile_points(), xc, yc, rot)
                    inner = _transform_points(profile.get_inner_profile_points(), xc, yc, rot)
                    return {"shape_type": shape_type, "shape_name": shape_name,
                            "points": outer, "inner_points": inner}
            
            # 7 = Pipe
            elif shape_type == 7:
                r = sd_shape.GetPipe(section_name, shape_name, "", "", 0, 0.0, 0.0, 0.0, 0.0)
                self._checked_section_result(r, f"{section_name}/{shape_name}")
                if isinstance(r, (list, tuple)) and len(r) >= 9 and r[-1] == 0:
                    xc, yc = r[4], r[5]
                    diameter, thickness = r[6], r[7]
                    profile = PipeProfile(diameter, thickness)
                    outer = _transform_points(profile.get_profile_points(), xc, yc, 0)
                    inner = _transform_points(profile.get_inner_profile_points(), xc, yc, 0)
                    return {"shape_type": shape_type, "shape_name": shape_name,
                            "points": outer, "inner_points": inner}
            
            # 8 = Plate
            elif shape_type == 8:
                r = sd_shape.GetPlate(section_name, shape_name, "", 0, 0.0, 0.0, 0.0, 0.0, 0.0)
                self._checked_section_result(r, f"{section_name}/{shape_name}")
                if isinstance(r, (list, tuple)) and len(r) >= 9 and r[-1] == 0:
                    xc, yc = r[3], r[4]
                    thickness, w = r[5], r[6]
                    rot = r[7]
                    profile = RectProfile(w, thickness)
                    pts = _transform_points(profile.get_profile_points(), xc, yc, rot)
                    return {"shape_type": shape_type, "shape_name": shape_name, "points": pts}
            
            # 101 = Solid Rectangle
            elif shape_type == 101:
                r = sd_shape.GetSolidRect(section_name, shape_name, "", "", 0, 0.0, 0.0, 0.0, 0.0, 0.0, False, "")
                self._checked_section_result(r, f"{section_name}/{shape_name}")
                if isinstance(r, (list, tuple)) and len(r) >= 10 and r[-1] == 0:
                    xc, yc = r[4], r[5]
                    h, w = r[6], r[7]
                    rot = r[8]
                    profile = RectProfile(w, h)
                    pts = _transform_points(profile.get_profile_points(), xc, yc, rot)
                    return {"shape_type": shape_type, "shape_name": shape_name, "points": pts}
            
            # 102 = Solid Circle
            elif shape_type == 102:
                r = sd_shape.GetSolidCircle(section_name, shape_name, "", "", 0, 0.0, 0.0, 0.0, False, 0, 0.0, 0.0, "", "")
                self._checked_section_result(r, f"{section_name}/{shape_name}")
                if isinstance(r, (list, tuple)) and len(r) >= 8 and r[-1] == 0:
                    xc, yc = r[4], r[5]
                    diameter = r[6]
                    profile = CircleProfile(diameter)
                    pts = _transform_points(profile.get_profile_points(), xc, yc, 0)
                    return {"shape_type": shape_type, "shape_name": shape_name, "points": pts}
            
            # 201 = Polygon
            elif shape_type == 201:
                r = sd_shape.GetPolygon(section_name, shape_name, "", "", 0, [], [], [], 0, False, "")
                self._checked_section_result(r, f"{section_name}/{shape_name}")
                if isinstance(r, (list, tuple)) and len(r) >= 6 and r[-1] == 0:
                    num_pts = r[2]
                    x_arr = r[3] if r[3] else []
                    y_arr = r[4] if r[4] else []
                    if num_pts > 0 and len(x_arr) >= num_pts and len(y_arr) >= num_pts:
                        pts = [(x_arr[j], y_arr[j]) for j in range(num_pts)]
                        return {"shape_type": shape_type, "shape_name": shape_name, "points": pts}
            
            # Other types (stiffeners, references, etc.) are skipped
            
        except Exception as e:
            self._section_failure(section_name, e)
            _logger.warning(f"  Warning: Failed to get SD sub-shape '{shape_name}' (type={shape_type}): {e}")
        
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
            ret = self.model.PropFrame.GetNonPrismatic(
                section_name, 0, [], [], [], [], [], [], 0, "", ""
            )
            self._checked_section_result(ret, section_name)
            if not isinstance(ret, (list, tuple)) or len(ret) < 7:
                return ("Unknown", {}, "")
            
            num_segments = ret[0]
            start_secs = list(ret[1]) if ret[1] else []
            end_secs = list(ret[2]) if ret[2] else []
            lengths = list(ret[3]) if ret[3] else []
            length_types = list(ret[4]) if ret[4] else []
            ei33 = list(ret[5]) if ret[5] else []
            ei22 = list(ret[6]) if ret[6] else []
            
            # Build segment information
            segments = []
            for i in range(num_segments):
                segments.append({
                    "start_sec": start_secs[i] if i < len(start_secs) else "",
                    "end_sec": end_secs[i] if i < len(end_secs) else "",
                    "length": lengths[i] if i < len(lengths) else 0,
                    "length_type": length_types[i] if i < len(length_types) else 1,
                    "ei33": ei33[i] if i < len(ei33) else 1,
                    "ei22": ei22[i] if i < len(ei22) else 1,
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
