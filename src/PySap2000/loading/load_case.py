# -*- coding: utf-8 -*-
"""
load_case.py - Load case definitions.

Wraps the SAP2000 `LoadCases` API.

Load cases define how the structure is analyzed. Each case type has its own
subtypes and parameter sets.

SAP2000 API structure:
- `LoadCases` (base API)
  - `ChangeName`, `Count`, `Delete`, `GetNameList_1`, `GetTypeOAPI_2`, `SetDesignType`
- `LoadCases.StaticLinear`
- `LoadCases.StaticNonlinear`
- `LoadCases.ModalEigen`
- `LoadCases.ModalRitz`
- `LoadCases.ResponseSpectrum`
- `LoadCases.DirHistLinear`
- `LoadCases.DirHistNonlinear`
- `LoadCases.ModHistLinear`
- `LoadCases.ModHistNonlinear`
- `LoadCases.Buckling`
- `LoadCases.SteadyState`
- `LoadCases.PSD`
- `LoadCases.Moving`
- `LoadCases.HyperStatic`
- `LoadCases.StaticLinearMultistep`
- `LoadCases.StaticNonlinearMultistep`
- `LoadCases.StaticNonlinearStaged`

Usage:
    from PySap2000.loading import LoadCase, LoadCaseType
    
    # Get all load cases
    all_cases = LoadCase.get_all(model)
    
    # Filter by type
    static_cases = LoadCase.get_name_list(model, LoadCaseType.LINEAR_STATIC)
    
    # Get load case information
    case = LoadCase.get_by_name(model, "DEAD")
    print(f"Type: {case.case_type.name}")
"""

from dataclasses import dataclass
from enum import IntEnum
from typing import ClassVar, List, Optional, Tuple

from PySap2000._mutation import invalidate_creation_names, invalidate_table_metadata
from PySap2000.com_helper import (
    boolean,
    checked_result,
    com_ret,
    integer,
    read_name_list,
    required_fields,
    required_rows,
    required_values,
    text,
    valid_name,
    valid_numbers,
)
from PySap2000.contracts import model_operation

from .load_pattern import LoadPatternType


class LoadCaseType(IntEnum):
    """
    Load case type.

    Matches the SAP2000 `eLoadCaseType` enum.
    """
    LINEAR_STATIC = 1               # Linear static
    NONLINEAR_STATIC = 2            # Nonlinear static
    MODAL = 3                       # Modal
    RESPONSE_SPECTRUM = 4           # Response spectrum
    LINEAR_HISTORY = 5              # Modal linear time history
    NONLINEAR_HISTORY = 6           # Modal nonlinear time history
    LINEAR_DYNAMIC = 7              # Direct-integration linear time history
    NONLINEAR_DYNAMIC = 8           # Direct-integration nonlinear time history
    MOVING_LOAD = 9                 # Moving load
    BUCKLING = 10                   # Buckling
    STEADY_STATE = 11               # Steady state
    POWER_SPECTRAL_DENSITY = 12     # Power spectral density
    LINEAR_STATIC_MULTISTEP = 13    # Multi-step linear static
    HYPERSTATIC = 14                # Hyperstatic
    EXTERNAL_RESULTS = 15           # External results
    STAGED_CONSTRUCTION = 16        # Staged construction
    NONLINEAR_STATIC_MULTISTEP = 17 # Multi-step nonlinear static


class ModalSubType(IntEnum):
    """
    Modal load case subtype.

    Only applies to `LoadCaseType.MODAL`.
    """
    EIGEN = 1   # Eigen modal
    RITZ = 2    # Ritz modal


class TimeHistorySubType(IntEnum):
    """
    Time-history load case subtype.

    Only applies to `LoadCaseType.LINEAR_HISTORY`.
    """
    TRANSIENT = 1   # Transient
    PERIODIC = 2    # Periodic


class DesignTypeOption(IntEnum):
    """
    Design type option.
    """
    PROGRAM_DETERMINED = 0  # Program determined
    USER_SPECIFIED = 1      # User specified


@dataclass
class LoadCaseLoad:
    """
    Single load definition inside a load case.

    Used for load settings in `StaticLinear` and similar case types.
    
    Attributes:
        load_type: `"Load"` (load pattern) or `"Accel"` (acceleration)
        load_name: Load pattern name or direction (`UX`, `UY`, `UZ`, `RX`, `RY`, `RZ`)
        scale_factor: Scale factor
    """
    load_type: str = "Load"     # "Load" or "Accel"
    load_name: str = ""         # Pattern name or direction
    scale_factor: float = 1.0


@dataclass
class StaticNonlinearLoadApplication:
    """
    Load application control for `LoadCases.StaticNonlinear`.

    The field names match the SAP2000 OAPI argument order:
    `SetLoadApplication(Name, LoadControl, DispType, Displ, Monitor, DOF,
    PointName, GDispl)`.
    """
    load_control: int = 1
    disp_type: int = 1
    displ: float = 0.0
    monitor: int = 0
    dof: int = 0
    point_name: str = ""
    gdispl: str = ""


@dataclass
class StaticNonlinearResultsSaved:
    """
    Result-save settings for `LoadCases.StaticNonlinear`.
    """
    save_multiple_steps: bool = False
    min_saved_states: int = 0
    max_saved_states: int = 0
    positive_only: bool = False


@dataclass
class LoadCase:
    """
    Load case definition.

    Wraps SAP2000 `LoadCases`.

    This is a base class that provides common operations across all load case
    types. Detailed setup for specific case types must still be done through
    the corresponding sub-APIs.
    
    Attributes:
        name: Case name
        case_type: Case type (`LoadCaseType`)
        sub_type: Subtype, only meaningful for modal and linear-history cases
        design_type: Design type (`LoadPatternType`)
        design_type_option: Design type option
        is_auto: Whether the case is auto-created
    """
    name: str = ""
    case_type: LoadCaseType = LoadCaseType.LINEAR_STATIC
    sub_type: int = 0
    design_type: LoadPatternType = LoadPatternType.DEAD
    design_type_option: DesignTypeOption = DesignTypeOption.PROGRAM_DETERMINED
    is_auto: bool = False
    
    _object_type: ClassVar[str] = "LoadCases"

    
    def _get(self, model) -> int:
        """
        Retrieve load case data from the model.
        
        Args:
            model: SAP2000 SapModel object
            
        Returns:
            `0` if successful.
        """
        kind, sub, design, option, auto = required_fields(
            "LoadCases.GetTypeOAPI_2", self.name,
            lambda: model.LoadCases.GetTypeOAPI_2(self.name, 0, 0, 0, 0, 0), 5,
            validate=lambda k, s, d, o, a: (
                all(type(value) is int for value in (k, s, d, o))
                and k in set(LoadCaseType) and d in set(LoadPatternType) and o in set(DesignTypeOption)
                and type(a) in (int, bool) and a in (0, 1)
            ),
        )
        self.case_type, self.sub_type = LoadCaseType(kind), sub
        self.design_type, self.design_type_option = LoadPatternType(design), DesignTypeOption(option)
        self.is_auto = bool(auto)
        return 0

    def _delete(self, model) -> int:
        """
        Delete the load case.
        
        Args:
            model: SAP2000 SapModel object
            
        Returns:
            `0` if successful.
        """
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        return com_ret(model.LoadCases.Delete(self.name), context="LoadCases.Delete")
    
    def change_name(self, model, new_name: str) -> int:
        """
        Rename the load case.
        
        Args:
            model: SAP2000 SapModel object
            new_name: New name
            
        Returns:
            `0` if successful.
        """
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        ret = com_ret(model.LoadCases.ChangeName(self.name, new_name), context="LoadCases.ChangeName")
        if ret == 0:
            self.name = new_name
        return ret
    
    def set_design_type(
        self, 
        model, 
        design_type_option: DesignTypeOption,
        design_type: LoadPatternType = LoadPatternType.DEAD
    ) -> int:
        """
        Set the design type.
        
        Args:
            model: SAP2000 SapModel object
            design_type_option: Design type option (`program determined` or `user specified`)
            design_type: Design type, only used when `design_type_option=USER_SPECIFIED`
            
        Returns:
            `0` if successful.
        """
        invalidate_table_metadata(model)
        ret = com_ret(model.LoadCases.SetDesignType(
            self.name,
            int(design_type_option),
            int(design_type)
        ), context="LoadCases.SetDesignType")
        if ret == 0:
            self.design_type_option = design_type_option
            if design_type_option == DesignTypeOption.USER_SPECIFIED:
                self.design_type = design_type
        return ret
    
    @staticmethod
    def get_count(model, case_type: Optional[LoadCaseType] = None) -> int:
        """
        Get the number of load cases.
        
        Args:
            model: SAP2000 SapModel object
            case_type: Optional case type filter
            
        Returns:
            Load case count.
        """
        if case_type is None:
            return model.LoadCases.Count()
        else:
            return model.LoadCases.Count(int(case_type))
    
    @staticmethod
    @model_operation(read_only=True)
    def get_name_list(
        model, 
        case_type: Optional[LoadCaseType] = None
    ) -> List[str]:
        """
        Get the list of load case names.
        
        Args:
            model: SAP2000 SapModel object
            case_type: Optional case type filter
            
        Returns:
            List of load case names.
        """
        if case_type is not None:
            return read_name_list(model, "LoadCases", int(case_type), method="GetNameList_1")
        return read_name_list(model, "LoadCases", method="GetNameList_1")
    
    @classmethod
    @model_operation(read_only=True)
    def get_by_name(cls, model, name: str) -> "LoadCase":
        """
        Get an existing load case by name. Check the catalog first for optional lookups.
        
        Args:
            model: SAP2000 SapModel object
            name: Case name
            
        Returns:
            `LoadCase` instance. Invalid types or failed reads raise `COMError`.
        """
        case = cls(name=name)
        case._get(model)
        return case

    @classmethod
    def get_all(
        cls, 
        model, 
        case_type: Optional[LoadCaseType] = None
    ) -> List["LoadCase"]:
        """
        Get all load cases.
        
        Args:
            model: SAP2000 SapModel object
            case_type: Optional case type filter
            
        Returns:
            List of `LoadCase`.
        """
        names = cls.get_name_list(model, case_type)
        result = []
        for name in names:
            case = cls.get_by_name(model, name)
            if case:
                result.append(case)
        return result
    
    def get_modal_sub_type(self) -> Optional[ModalSubType]:
        """
        Get the modal subtype.

        Only valid when `case_type == MODAL`.
        
        Returns:
            `ModalSubType` or `None`.
        """
        if self.case_type == LoadCaseType.MODAL and self.sub_type in (1, 2):
            return ModalSubType(self.sub_type)
        return None
    
    def get_time_history_sub_type(self) -> Optional[TimeHistorySubType]:
        """
        Get the time-history subtype.

        Only valid when `case_type == LINEAR_HISTORY`.
        
        Returns:
            `TimeHistorySubType` or `None`.
        """
        if self.case_type == LoadCaseType.LINEAR_HISTORY and self.sub_type in (1, 2):
            return TimeHistorySubType(self.sub_type)
        return None


# =============================================================================
# Static case creation helpers
# =============================================================================

def create_static_linear_case(model, name: str) -> int:
    """
    Create a linear static load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.StaticLinear.SetCase(name), context="LoadCases.StaticLinear.SetCase")


def create_static_nonlinear_case(model, name: str) -> int:
    """
    Create a nonlinear static load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.StaticNonlinear.SetCase(name), context="LoadCases.StaticNonlinear.SetCase")


# =============================================================================
# Modal case creation helpers
# =============================================================================

@dataclass(frozen=True)
class ModalLoad:
    load_type: str
    load_name: str
    target_participation: float
    static_correction: Optional[bool] = None
    max_cycles: Optional[int] = None


@dataclass(frozen=True)
class ModalDefinition:
    """Native modal settings, including ordered acceleration or load starting vectors."""
    subtype: ModalSubType
    initial_case: str
    max_modes: int
    min_modes: int
    loads: Tuple[ModalLoad, ...]
    shift_frequency: Optional[float] = None
    cutoff_frequency: Optional[float] = None
    tolerance: Optional[float] = None
    auto_frequency_shift: Optional[int] = None


@model_operation(read_only=True)
def get_modal_definition(model, name: str) -> ModalDefinition:
    """Read a complete Eigen or Ritz definition using its native subtype."""
    case = LoadCase.get_by_name(model, name)
    subtype = case.get_modal_sub_type()
    if subtype is None:
        raise ValueError(f"Expected an Eigen or Ritz modal case: {name!r}")
    return _modal_definition(model, name, subtype)


def _modal_definition(model, name, subtype):
    eigen = subtype == ModalSubType.EIGEN
    interface = "ModalEigen" if eigen else "ModalRitz"
    prefix = f"LoadCases.{interface}."

    def api():
        return getattr(model.LoadCases, interface)

    initial, = required_values(prefix + "GetInitialCase", name, lambda: api().GetInitialCase(name, ""), text)
    maximum, minimum = required_fields(
        prefix + "GetNumberModes", name, lambda: api().GetNumberModes(name, 0, 0), 2,
        validate=lambda high, low: integer(high) and integer(low) and 0 <= low <= high and high > 0,
    )
    if eigen:
        validators = (valid_name, valid_name, valid_numbers, boolean)
        def make_row(kind, load, target, correction):
            return ModalLoad(kind, load, target, static_correction=correction)
    else:
        validators = (valid_name, valid_name, integer, valid_numbers)
        def make_row(kind, load, cycles, target):
            return ModalLoad(kind, load, target, max_cycles=cycles)
    rows = required_rows(prefix + "GetLoads", name, lambda: api().GetLoads(name, 0, [], [], [], []),
                         validators, make_row)
    parameters = ()
    if eigen:
        parameters = required_values(
            prefix + "GetParameters", name, lambda: api().GetParameters(name, 0., 0., 0., 0),
            valid_numbers, valid_numbers, valid_numbers, integer,
        )
    return ModalDefinition(subtype, initial, maximum, minimum, tuple(rows), *parameters)


def create_modal_eigen_case(model, name: str) -> int:
    """
    Create an eigen modal load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.ModalEigen.SetCase(name), context="LoadCases.ModalEigen.SetCase")


def create_modal_ritz_case(model, name: str) -> int:
    """
    Create a Ritz modal load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.ModalRitz.SetCase(name), context="LoadCases.ModalRitz.SetCase")


# =============================================================================
# Dynamic case creation helpers
# =============================================================================

def create_response_spectrum_case(model, name: str) -> int:
    """
    Create a response-spectrum load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.ResponseSpectrum.SetCase(name), context="LoadCases.ResponseSpectrum.SetCase")


def create_buckling_case(model, name: str) -> int:
    """
    Create a buckling load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.Buckling.SetCase(name), context="LoadCases.Buckling.SetCase")


# =============================================================================
# Time-history case creation helpers
# =============================================================================

def create_direct_history_linear_case(model, name: str) -> int:
    """
    Create a direct-integration linear time-history load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.DirHistLinear.SetCase(name), context="LoadCases.DirHistLinear.SetCase")


def create_direct_history_nonlinear_case(model, name: str) -> int:
    """
    Create a direct-integration nonlinear time-history load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.DirHistNonlinear.SetCase(name), context="LoadCases.DirHistNonlinear.SetCase")


def create_modal_history_linear_case(model, name: str) -> int:
    """
    Create a modal linear time-history load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.ModHistLinear.SetCase(name), context="LoadCases.ModHistLinear.SetCase")


def create_modal_history_nonlinear_case(model, name: str) -> int:
    """
    Create a modal nonlinear time-history load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.ModHistNonlinear.SetCase(name), context="LoadCases.ModHistNonlinear.SetCase")


# =============================================================================
# Other case creation helpers
# =============================================================================

def create_steady_state_case(model, name: str) -> int:
    """
    Create a steady-state load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.SteadyState.SetCase(name), context="LoadCases.SteadyState.SetCase")


def create_psd_case(model, name: str) -> int:
    """
    Create a power spectral density load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.PSD.SetCase(name), context="LoadCases.PSD.SetCase")


def create_moving_load_case(model, name: str) -> int:
    """
    Create a moving load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.Moving.SetCase(name), context="LoadCases.Moving.SetCase")


def create_hyperstatic_case(model, name: str) -> int:
    """
    Create a hyperstatic load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.HyperStatic.SetCase(name), context="LoadCases.HyperStatic.SetCase")


# =============================================================================
# Multi-step case creation helpers
# =============================================================================

def create_static_linear_multistep_case(model, name: str) -> int:
    """
    Create a multi-step linear static load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.StaticLinearMultistep.SetCase(name), context="LoadCases.StaticLinearMultistep.SetCase")


def create_static_nonlinear_multistep_case(model, name: str) -> int:
    """
    Create a multi-step nonlinear static load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.StaticNonlinearMultistep.SetCase(name), context="LoadCases.StaticNonlinearMultistep.SetCase")


def create_staged_construction_case(model, name: str) -> int:
    """
    Create a staged-construction load case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.LoadCases.StaticNonlinearStaged.SetCase(name), context="LoadCases.StaticNonlinearStaged.SetCase")


# =============================================================================
# Static-case load-setting helpers
# =============================================================================

@model_operation(read_only=True)
def get_static_linear_loads(
    model, 
    name: str
) -> Tuple[List[LoadCaseLoad], int]:
    """
    Get load definitions for a linear static case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        
    Returns:
        Tuple `(loads, return_code)`.
    """
    return _read_case_loads(model, name, "StaticLinear"), 0


def set_static_linear_loads(
    model, 
    name: str, 
    loads: List[LoadCaseLoad]
) -> int:
    """
    Set load definitions for a linear static case.
    
    Args:
        model: SAP2000 SapModel object
        name: Case name
        loads: List of load definitions
        
    Returns:
        `0` if successful.
    """
    if not loads:
        return -1
    
    num_loads = len(loads)
    load_types = [load.load_type for load in loads]
    load_names = [load.load_name for load in loads]
    scale_factors = [load.scale_factor for load in loads]
    
    invalidate_table_metadata(model)
    return checked_result(model.LoadCases.StaticLinear.SetLoads(
        name, num_loads, load_types, load_names, scale_factors
    ), context="LoadCases.StaticLinear.SetLoads")


# =============================================================================
# Nonlinear static case setting helpers
# =============================================================================

def _read_case_loads(model, name, interface) -> List[LoadCaseLoad]:
    """One exact native layout shared by static, buckling and inspection reads."""
    def valid(n, types, names, factors):
        return (type(n) is int and n >= 0
                and all(isinstance(c, (tuple, list)) and len(c) == n for c in (types, names, factors))
                and all(isinstance(t, str) and t.casefold() in ("load", "accel") for t in types)
                and all(map(valid_name, names)) and valid_numbers(*factors))

    _, *columns = required_fields(
        f"LoadCases.{interface}.GetLoads", name,
        lambda: getattr(model.LoadCases, interface).GetLoads(name, 0, [], [], []), 4, validate=valid,
    )
    return [LoadCaseLoad(*row) for row in zip(*columns)]


def _set_load_case_loads(load_case_api, name: str, loads: List[LoadCaseLoad]) -> int:
    if not loads:
        return -1

    return checked_result(load_case_api.SetLoads(
        name,
        len(loads),
        [load.load_type for load in loads],
        [load.load_name for load in loads],
        [load.scale_factor for load in loads],
    ), context="LoadCases.SetLoads")


def get_static_nonlinear_initial_case(
    model,
    name: str,
) -> Tuple[Optional[str], int]:
    """
    Get the initial case for a nonlinear static case.

    Returns:
        Tuple `(initial_case, return_code)`.
    """
    values = required_values(
        "LoadCases.StaticNonlinear.GetInitialCase", name,
        lambda: model.LoadCases.StaticNonlinear.GetInitialCase(name, ""),
        text,
    )
    return values[0] or None, 0


def set_static_nonlinear_initial_case(model, name: str, initial_case: str) -> int:
    """
    Set the initial case for a nonlinear static case.
    """
    invalidate_table_metadata(model)
    return com_ret(model.LoadCases.StaticNonlinear.SetInitialCase(name, initial_case), context="LoadCases.StaticNonlinear.SetInitialCase")


def get_static_nonlinear_geometric_nonlinearity(
    model,
    name: str,
) -> Tuple[int, int]:
    """
    Get the geometric nonlinearity option for a nonlinear static case.

    SAP2000 uses `1` for P-Delta.
    """
    values = required_values(
        "LoadCases.StaticNonlinear.GetGeometricNonlinearity", name,
        lambda: model.LoadCases.StaticNonlinear.GetGeometricNonlinearity(name, 0),
        integer,
    )
    return values[0], 0


def set_static_nonlinear_geometric_nonlinearity(model, name: str, nl_geom_type: int) -> int:
    """
    Set the geometric nonlinearity option for a nonlinear static case.
    """
    invalidate_table_metadata(model)
    return com_ret(model.LoadCases.StaticNonlinear.SetGeometricNonlinearity(name, int(nl_geom_type)), context="LoadCases.StaticNonlinear.SetGeometricNonlinearity")


@model_operation(read_only=True)
def get_static_nonlinear_loads(
    model,
    name: str,
) -> Tuple[List[LoadCaseLoad], int]:
    """
    Get load definitions for a nonlinear static case.
    """
    return _read_case_loads(model, name, "StaticNonlinear"), 0


def set_static_nonlinear_loads(
    model,
    name: str,
    loads: List[LoadCaseLoad],
) -> int:
    """
    Set load definitions for a nonlinear static case.
    """
    if not loads:
        return -1
    invalidate_table_metadata(model)
    return _set_load_case_loads(model.LoadCases.StaticNonlinear, name, loads)


def get_static_nonlinear_load_application(
    model,
    name: str,
) -> Tuple[StaticNonlinearLoadApplication, int]:
    """
    Get load application control for a nonlinear static case.
    """
    values = required_values(
        "LoadCases.StaticNonlinear.GetLoadApplication", name,
        lambda: model.LoadCases.StaticNonlinear.GetLoadApplication(name, 0, 0, 0.0, 0, 0, "", ""),
        integer, integer, valid_numbers, integer, integer, text, text,
    )
    return StaticNonlinearLoadApplication(*values), 0


def set_static_nonlinear_load_application(
    model,
    name: str,
    application: StaticNonlinearLoadApplication,
) -> int:
    """
    Set load application control for a nonlinear static case.
    """
    invalidate_table_metadata(model)
    return com_ret(model.LoadCases.StaticNonlinear.SetLoadApplication(
        name,
        int(application.load_control),
        int(application.disp_type),
        float(application.displ),
        int(application.monitor),
        int(application.dof),
        application.point_name,
        application.gdispl,
    ), context="LoadCases.StaticNonlinear.SetLoadApplication")


def get_static_nonlinear_modal_case(
    model,
    name: str,
) -> Tuple[Optional[str], int]:
    """
    Get the modal case used by a nonlinear static case.
    """
    values = required_values(
        "LoadCases.StaticNonlinear.GetModalCase", name,
        lambda: model.LoadCases.StaticNonlinear.GetModalCase(name, ""),
        text,
    )
    return values[0] or None, 0


def set_static_nonlinear_modal_case(model, name: str, modal_case: str) -> int:
    """
    Set the modal case used by a nonlinear static case.
    """
    invalidate_table_metadata(model)
    return com_ret(model.LoadCases.StaticNonlinear.SetModalCase(name, modal_case), context="LoadCases.StaticNonlinear.SetModalCase")


def get_static_nonlinear_results_saved(
    model,
    name: str,
) -> Tuple[StaticNonlinearResultsSaved, int]:
    """
    Get result-save settings for a nonlinear static case.
    """
    values = required_values(
        "LoadCases.StaticNonlinear.GetResultsSaved", name,
        lambda: model.LoadCases.StaticNonlinear.GetResultsSaved(name, False, 0, 0, False),
        boolean, integer, integer, boolean,
    )
    return StaticNonlinearResultsSaved(*values), 0


def set_static_nonlinear_results_saved(
    model,
    name: str,
    results_saved: StaticNonlinearResultsSaved,
) -> int:
    """
    Set result-save settings for a nonlinear static case.
    """
    invalidate_table_metadata(model)
    return com_ret(model.LoadCases.StaticNonlinear.SetResultsSaved(
        name,
        bool(results_saved.save_multiple_steps),
        int(results_saved.min_saved_states),
        int(results_saved.max_saved_states),
        bool(results_saved.positive_only),
    ), context="LoadCases.StaticNonlinear.SetResultsSaved")


# =============================================================================
# Buckling case setting helpers
# =============================================================================

@model_operation(read_only=True)
def get_buckling_loads(
    model,
    name: str,
) -> Tuple[List[LoadCaseLoad], int]:
    """
    Get load definitions for a buckling case.
    """
    return _read_case_loads(model, name, "Buckling"), 0


def set_buckling_loads(
    model,
    name: str,
    loads: List[LoadCaseLoad],
) -> int:
    """
    Set load definitions for a buckling case.
    """
    if not loads:
        return -1
    invalidate_table_metadata(model)
    return _set_load_case_loads(model.LoadCases.Buckling, name, loads)
