# -*- coding: utf-8 -*-
"""
cable_results.py - Cable result data objects.

Uses SAP2000 line-element `Results.FrameForce` output for cable tension.
"""

from dataclasses import dataclass, field
from .metadata import ResultMetadata
from ._records import result_dataclass
from PySap2000.exceptions import ResultError
from typing import List, Dict, Any, Union


@result_dataclass
class CableForce:
    """Cable internal force result."""
    cable: str = ""
    station: float = 0.0
    load_case: str = ""
    tension: float = 0.0        # Cable force
    sag: Union[float, None] = None   # Not provided by FrameForce
    length: Union[float, None] = None # Not provided by FrameForce
    step_type: str = ""
    step_num: float = 0.0
    metadata: Union[ResultMetadata, None] = field(default=None)


@dataclass 
class CableDeformation:
    """Cable deformation result."""
    cable: str = ""
    load_case: str = ""
    axial_deform: float = 0.0   # Axial deformation
    sag: float = 0.0            # Sag


class CableResults:
    """Cable result query helper."""
    
    def __init__(self, model):
        self._model = model
    
    def get_forces(self, cable: str, load_case: str = "", load_combo: str = "") -> List[CableForce]:
        """Read cable tension from the line-element axial force result."""
        from .frame_results import get_frame_force
        from .setup import result_output_selection
        with result_output_selection(self._model, load_cases=[load_case] if load_case else None, load_combos=[load_combo] if load_combo else None):
            rows = get_frame_force(self._model, cable)
        return [CableForce(cable=row.obj, station=row.obj_sta, load_case=row.load_case, tension=row.p, step_type=row.step_type, step_num=row.step_num, metadata=row.metadata) for row in rows]
    
    def get_max_tension(self, load_case: str = "", load_combo: str = "") -> Dict[str, Any]:
        """Get the maximum cable force."""
        cables = self.get_name_list(self._model)
        
        max_val = float('-inf')
        max_cable = None
        
        for cable in cables:
            forces = self.get_forces(cable, load_case, load_combo)
            for force in forces:
                if force.tension > max_val:
                    max_val = force.tension
                    max_cable = cable
        
        if max_cable is None:
            raise ResultError("No cable force results are available")
        return {
            'max_tension': max_val,
            'cable': max_cable,
            'load_case': load_case or load_combo
        }
    
    @staticmethod
    def get_name_list(model) -> List[str]:
        """Get the names of all cable objects."""
        result = model.CableObj.GetNameList()
        from ._validation import result_count
        count = result_count(result, context="CableObj.GetNameList", array_indices=(1,))
        return list(result[1]) if count else []
