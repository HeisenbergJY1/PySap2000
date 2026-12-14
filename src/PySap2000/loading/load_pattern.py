# -*- coding: utf-8 -*-
"""
load_pattern.py - Load pattern definitions.

Wraps the SAP2000 `LoadPatterns` API.

Load patterns are the basis for load assignment, such as `DEAD` and `LIVE`.
Each load pattern can optionally create a corresponding linear static load case.

SAP2000 API:
- `LoadPatterns.Add` - add a load pattern
- `LoadPatterns.ChangeName` - rename a load pattern
- `LoadPatterns.Count` - get the number of load patterns
- `LoadPatterns.Delete` - delete a load pattern
- `LoadPatterns.GetLoadType` - get the load type
- `LoadPatterns.GetNameList` - get all load pattern names
- `LoadPatterns.GetSelfWTMultiplier` - get the self-weight multiplier
- `LoadPatterns.SetLoadType` - set the load type
- `LoadPatterns.SetSelfWTMultiplier` - set the self-weight multiplier

Usage:
    from PySap2000.loading import LoadPattern, LoadPatternType
    
    # Create a load pattern
    dead = LoadPattern(
        name="DEAD",
        load_type=LoadPatternType.DEAD,
        self_weight_multiplier=1.0
    )
    dead._create(model)
    
    # Get a load pattern
    lp = LoadPattern.get_by_name(model, "DEAD")
    print(f"Type: {lp.load_type.name}, SW: {lp.self_weight_multiplier}")
    
    # Get all load patterns
    all_patterns = LoadPattern.get_all(model)
"""

from dataclasses import dataclass
from enum import IntEnum
from typing import ClassVar, List

from PySap2000._creation import creation_write
from PySap2000._mutation import invalidate_creation_names, invalidate_table_metadata
from PySap2000.batch import CreateSkip
from PySap2000.com_helper import com_ret, read_name_list, required_fields, valid_numbers
from PySap2000.contracts import model_operation


class LoadPatternType(IntEnum):
    """
    Load pattern type.

    Matches the SAP2000 `eLoadPatternType` enum.
    """
    DEAD = 1                        # Dead load
    SUPERDEAD = 2                   # Super dead load
    LIVE = 3                        # Live load
    REDUCELIVE = 4                  # Reducible live load
    QUAKE = 5                       # Earthquake
    WIND = 6                        # Wind load
    SNOW = 7                        # Snow load
    OTHER = 8                       # Other
    MOVE = 9                        # Moving load
    TEMPERATURE = 10                # Temperature
    ROOFLIVE = 11                   # Roof live load
    NOTIONAL = 12                   # Notional load
    PATTERNLIVE = 13                # Pattern live load
    WAVE = 14                       # Wave
    BRAKING = 15                    # Braking force
    CENTRIFUGAL = 16                # Centrifugal force
    FRICTION = 17                   # Friction
    ICE = 18                        # Ice load
    WINDONLIVELOAD = 19             # Wind on live load
    HORIZONTALEARTHPRESSURE = 20    # Horizontal earth pressure
    VERTICALEARTHPRESSURE = 21      # Vertical earth pressure
    EARTHSURCHARGE = 22             # Earth surcharge
    DOWNDRAG = 23                   # Downdrag
    VEHICLECOLLISION = 24           # Vehicle collision
    VESSELCOLLISION = 25            # Vessel collision
    TEMPERATUREGRADIENT = 26        # Temperature gradient
    SETTLEMENT = 27                 # Settlement
    SHRINKAGE = 28                  # Shrinkage
    CREEP = 29                      # Creep
    WATERLOADPRESSURE = 30          # Water pressure
    LIVELOADSURCHARGE = 31          # Live load surcharge
    LOCKEDINFORCES = 32             # Locked-in forces
    PEDESTRIANLL = 33               # Pedestrian live load
    PRESTRESS = 34                  # Prestress
    HYPERSTATIC = 35                # Hyperstatic
    BOUYANCY = 36                   # Buoyancy
    STREAMFLOW = 37                 # Stream flow
    IMPACT = 38                     # Impact
    CONSTRUCTION = 39               # Construction


@dataclass
class LoadPattern:
    """
    Load pattern definition.

    Wraps SAP2000 `LoadPatterns`.
    
    Attributes:
        name: Load pattern name
        load_type: Load type (`LoadPatternType`)
        self_weight_multiplier: Self-weight multiplier
        add_load_case: Whether to automatically create a corresponding linear static load case
    """
    name: str = ""
    load_type: LoadPatternType = LoadPatternType.OTHER
    self_weight_multiplier: float = 0.0
    add_load_case: bool = True
    
    _object_type: ClassVar[str] = "LoadPatterns"
    
    def _create(self, model) -> int:
        """
        Create a load pattern.
        
        Args:
            model: SAP2000 SapModel object
            
        Returns:
            `0` if successful, `-1` if it already exists.
        """
        if self.name and self.name in self.get_name_list(model):
            return CreateSkip.ALREADY_EXISTS

        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        return creation_write(lambda: model.LoadPatterns.Add(
            self.name,
            int(self.load_type),
            self.self_weight_multiplier,
            self.add_load_case
        ), context="LoadPatterns.Add")
    
    def _get(self, model) -> int:
        kind, = required_fields(
            "LoadPatterns.GetLoadType", self.name, lambda: model.LoadPatterns.GetLoadType(self.name, 0), 1,
            validate=lambda v: type(v) is int and v in LoadPatternType._value2member_map_,
        )
        multiplier, = required_fields(
            "LoadPatterns.GetSelfWTMultiplier", self.name,
            lambda: model.LoadPatterns.GetSelfWTMultiplier(self.name, 0.0), 1, validate=valid_numbers,
        )
        self.load_type = LoadPatternType(kind)
        self.self_weight_multiplier = multiplier
        return 0

    def _delete(self, model) -> int:
        """
        Delete a load pattern.

        Note: A load pattern cannot be deleted if it is referenced by a load case
        or if it is the only remaining load pattern.
        
        Args:
            model: SAP2000 SapModel object
            
        Returns:
            `0` if successful.
        """
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        return com_ret(model.LoadPatterns.Delete(self.name), context="LoadPatterns.Delete")
    
    def change_name(self, model, new_name: str) -> int:
        """
        Rename a load pattern.
        
        Args:
            model: SAP2000 SapModel object
            new_name: New name
            
        Returns:
            `0` if successful.
        """
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        ret = com_ret(model.LoadPatterns.ChangeName(self.name, new_name), context="LoadPatterns.ChangeName")
        if ret == 0:
            self.name = new_name
        return ret
    
    def set_load_type(self, model, load_type: LoadPatternType) -> int:
        """
        Set the load pattern type.
        
        Args:
            model: SAP2000 SapModel object
            load_type: Load pattern type
            
        Returns:
            `0` if successful.
        """
        invalidate_table_metadata(model)
        ret = com_ret(model.LoadPatterns.SetLoadType(self.name, int(load_type)), context="LoadPatterns.SetLoadType")
        if ret == 0:
            self.load_type = load_type
        return ret
    
    def set_self_weight_multiplier(self, model, multiplier: float) -> int:
        """
        Set the self-weight multiplier.
        
        Args:
            model: SAP2000 SapModel object
            multiplier: Self-weight multiplier
            
        Returns:
            `0` if successful.
        """
        invalidate_table_metadata(model)
        ret = com_ret(model.LoadPatterns.SetSelfWTMultiplier(self.name, multiplier), context="LoadPatterns.SetSelfWTMultiplier")
        if ret == 0:
            self.self_weight_multiplier = multiplier
        return ret
    
    @staticmethod
    def get_count(model) -> int:
        """
        Get the number of load patterns.
        
        Args:
            model: SAP2000 SapModel object
            
        Returns:
            Load pattern count.
        """
        return model.LoadPatterns.Count()
    
    @staticmethod
    @model_operation(read_only=True)
    def get_name_list(model) -> List[str]:
        """
        Get the names of all load patterns.
        
        Args:
            model: SAP2000 SapModel object
            
        Returns:
            List of load pattern names.
        """
        return read_name_list(model, "LoadPatterns")
    
    @classmethod
    @model_operation(read_only=True)
    def get_by_name(cls, model, name: str) -> "LoadPattern":
        """Read a complete definition or raise COMError; use get_name_list for existence."""
        item = cls(name=name)
        item._get(model)
        return item

    @classmethod
    @model_operation(read_only=True)
    def get_all(cls, model) -> List["LoadPattern"]:
        return [cls.get_by_name(model, name) for name in cls.get_name_list(model)]
