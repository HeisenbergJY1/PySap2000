# -*- coding: utf-8 -*-
"""
analyze.py - Analysis control functions

Core wrapper functions around the SAP2000 `Analyze` API.

SAP2000 API:
- Analyze.RunAnalysis
- Analyze.CreateAnalysisModel
- Analyze.DeleteResults
- Analyze.GetActiveDOF / SetActiveDOF
- Analyze.GetCaseStatus
- Analyze.GetRunCaseFlag / SetRunCaseFlag
- Analyze.GetSolverOption_3 / SetSolverOption_3
- Analyze.ModifyUndeformedGeometry
- Analyze.ModifyUndeformedGeometryModeShape
- Analyze.MergeAnalysisResults
"""

from PySap2000._names import normalize_names
from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import (
    boolean,
    com_ret,
    integer,
    required_fields,
    required_values,
    text,
    valid_names,
    vector,
)
from PySap2000.contracts import model_operation

from typing import List
from PySap2000.exceptions import AnalysisError
from PySap2000.logger import get_logger
from .enums import CaseStatus, SolverType, SolverProcessType
from .data_classes import ActiveDOF, SolverOption, CaseStatusInfo, RunCaseFlag



# =============================================================================
# Core analysis functions
# =============================================================================

@model_operation(read_only=False)
def run_analysis(model, case_names=None, *, verify: bool = True) -> int:
    """Run selected cases and optionally verify they all finished.

    ``None`` preserves existing run flags. A string names one case. Explicit
    selections and restored flags are always read back; ``verify`` only controls
    the completion check. Save the model first; this helper never chooses a path.
    """
    filename = model.GetModelFilename(True)
    if not isinstance(filename, str) or not filename.strip():
        raise AnalysisError("Save the model before running analysis")
    original = {row.name: row.run for row in get_run_case_flag(model)}
    selected = ([name for name, enabled in original.items() if enabled]
                if case_names is None else normalize_names(case_names))
    if not selected:
        raise AnalysisError("No analysis cases selected")
    if any(name not in original for name in selected):
        raise AnalysisError("Unknown analysis case", details={"cases": [name for name in selected if name not in original]})

    def checked(raw, context):
        code = com_ret(raw, context=context)
        if code != 0:
            raise AnalysisError("Analysis operation failed", details={"context": context, "return_code": code})

    def check_flags(expected, phase):
        # A zero setter return code is not proof that the flag changed.
        actual = {row.name: row.run for row in get_run_case_flag(model, expected_cases=list(original))}
        mismatches = [name for name in expected if actual[name] != expected[name]]
        if mismatches:
            raise AnalysisError(f"Analysis run flag {phase} mismatch", details={
                "cases": mismatches, "retryable": False,
            })

    def restore():
        failures = []
        for name, enabled in original.items():
            try:
                invalidate_table_metadata(model)
                checked(model.Analyze.SetRunCaseFlag(name, bool(enabled), False), f"restore {name}")
            except Exception as exc:
                failures.append(exc)
        if failures:
            raise AnalysisError("Could not restore all analysis run flags", details={
                "state_restored": False, "retryable": False, "errors": [str(e) for e in failures],
            }) from failures[0]
        try:
            check_flags(original, "restoration")
        except Exception as exc:
            if hasattr(exc, "details"):
                exc.details.update(state_restored=False, retryable=False)
            raise

    try:
        if case_names is not None:
            invalidate_table_metadata(model)
            checked(model.Analyze.SetRunCaseFlag("", False, True), "SetRunCaseFlag(all)")
            for name in selected:
                invalidate_table_metadata(model)
                checked(model.Analyze.SetRunCaseFlag(name, True, False), f"SetRunCaseFlag({name})")
            requested = set(selected)
            check_flags({name: name in requested for name in original}, "selection")
        invalidate_table_metadata(model)
        code = com_ret(model.Analyze.RunAnalysis(), context="Analyze.RunAnalysis")
        if code != 0:
            return_code = code
        else:
            return_code = 0
            if verify:
                statuses = {row.name: row.status for row in get_case_status(model, expected_cases=list(original))}
                unfinished = [name for name in selected if statuses.get(name) != int(CaseStatus.FINISHED)]
                if unfinished:
                    raise AnalysisError("Some analysis cases did not finish", details={"cases": unfinished})
    except BaseException as primary:
        if case_names is not None:
            try:
                restore()
            except Exception as cleanup:
                if hasattr(primary, "details"):
                    primary.details.update(state_restored=False, retryable=False, restoration_error=str(cleanup))
                get_logger("analyze").error("Could not restore analysis run flags", exc_info=True)
        raise
    else:
        if case_names is not None:
            restore()
        return return_code


def create_analysis_model(model) -> int:
    """
    Create analysis model
    
    If the analysis model already exists and is up to date, no action is taken.
    Manual calls are usually unnecessary because `RunAnalysis` creates it automatically.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.Analyze.CreateAnalysisModel(), context="Analyze.CreateAnalysisModel")


def delete_results(model, case_name: str) -> int:
    """
    Delete analysis results for a specific case
    
    Args:
        model: SAP2000 SapModel object
        case_name: Case name
        
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.Analyze.DeleteResults(case_name, False), context="Analyze.DeleteResults")


def delete_all_results(model) -> int:
    """
    Delete analysis results for all cases
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.Analyze.DeleteResults("", True), context="Analyze.DeleteResults")


# =============================================================================
# Active degrees of freedom
# =============================================================================

def get_active_dof(model) -> ActiveDOF:
    """
    Get active model degrees of freedom
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        `ActiveDOF` instance
        
    Example:
        dof = get_active_dof(model)
        if dof:
            print(f"UX: {dof.ux}, UY: {dof.uy}, UZ: {dof.uz}")
    """
    flags, = required_values("Analyze.GetActiveDOF", "model", lambda: model.Analyze.GetActiveDOF([False] * 6),
                             vector(6, boolean))
    return ActiveDOF.from_list(list(flags))


def set_active_dof(model, dof: ActiveDOF) -> int:
    """
    Set active model degrees of freedom
    
    Args:
        model: SAP2000 SapModel object
        dof: `ActiveDOF` instance
        
    Returns:
        `0` on success
        
    Example:
        # Set to a 2D plane frame
        set_active_dof(model, ActiveDOF.plane_xz())
        
        # Custom setting
        dof = ActiveDOF(ux=True, uy=True, uz=True, rx=False, ry=False, rz=False)
        set_active_dof(model, dof)
    """
    invalidate_table_metadata(model)
    result = model.Analyze.SetActiveDOF(dof.to_list())
    return com_ret(result)


# =============================================================================
# Case status and run flags
# =============================================================================

def _read_case_map(model, method, expected_cases, valid_value):
    expected = None if expected_cases is None else set(normalize_names(expected_cases))

    def valid(n, names, values):
        return (valid_names(n, names) and isinstance(values, (tuple, list)) and len(values) == n
                and all(map(valid_value, values)) and (expected is None or set(names) == expected))

    _, names, values = required_fields("Analyze." + method, "cases",
                                       lambda: getattr(model.Analyze, method)(0, [], []), 3, validate=valid)
    return zip(names, values)


@model_operation(read_only=True)
def get_case_status(model, *, expected_cases=None) -> List[CaseStatusInfo]:
    """
    Get analysis status for all cases
    
    Args:
        model: SAP2000 SapModel object
        expected_cases: Optional complete inventory; a mismatch raises COMError.
        
    Returns:
        List of `CaseStatusInfo`
        
    Example:
        statuses = get_case_status(model)
        for s in statuses:
            print(f"{s.name}: {s.status.name}, Finished: {s.is_finished}")
    """
    statuses = set(CaseStatus)
    rows = _read_case_map(model, "GetCaseStatus", expected_cases,
                          lambda value: type(value) is int and value in statuses)
    return [CaseStatusInfo(name=name, status=CaseStatus(status)) for name, status in rows]


@model_operation(read_only=True)
def get_run_case_flag(model, *, expected_cases=None) -> List[RunCaseFlag]:
    """
    Get run flags for all cases
    
    Args:
        model: SAP2000 SapModel object
        expected_cases: Optional complete inventory; a mismatch raises COMError.
        
    Returns:
        List of `RunCaseFlag`
        
    Example:
        flags = get_run_case_flag(model)
        for f in flags:
            print(f"{f.name}: {'Run' if f.run else 'Do not run'}")
    """
    rows = _read_case_map(model, "GetRunCaseFlag", expected_cases, lambda value: type(value) is bool)
    return [RunCaseFlag(name=name, run=flag) for name, flag in rows]


def set_run_case_flag(model, case_name: str, run: bool) -> int:
    """
    Set run flag for a specific case
    
    Args:
        model: SAP2000 SapModel object
        case_name: Case name
        run: Whether to run
        
    Returns:
        `0` on success
        
    Example:
        # Disable the MODAL case
        set_run_case_flag(model, "MODAL", False)
    """
    invalidate_table_metadata(model)
    return com_ret(model.Analyze.SetRunCaseFlag(case_name, run, False), context="Analyze.SetRunCaseFlag")


def set_run_case_flag_all(model, run: bool) -> int:
    """
    Set run flag for all cases
    
    Args:
        model: SAP2000 SapModel object
        run: Whether to run
        
    Returns:
        `0` on success
        
    Example:
        # Disable all cases
        set_run_case_flag_all(model, False)
        # Then enable only required cases
        set_run_case_flag(model, "DEAD", True)
    """
    invalidate_table_metadata(model)
    return com_ret(model.Analyze.SetRunCaseFlag("", run, True), context="Analyze.SetRunCaseFlag")


# =============================================================================
# Solver options
# =============================================================================

def get_solver_option(model) -> SolverOption:
    """
    Get solver options
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        `SolverOption` instance
    """
    solver, process, *settings = required_values(
        "Analyze.GetSolverOption_3", "model", lambda: model.Analyze.GetSolverOption_3(0, 0, 0, 0, 0, ""),
        lambda x: integer(x) and x in set(SolverType), lambda x: integer(x) and x in set(SolverProcessType),
        integer, integer, integer, text,
    )
    return SolverOption(SolverType(solver), SolverProcessType(process), *settings)


def set_solver_option(model, option: SolverOption) -> int:
    """
    Set solver options
    
    Args:
        model: SAP2000 SapModel object
        option: `SolverOption` instance
        
    Returns:
        `0` on success
        
    Example:
        opt = SolverOption(
            solver_type=SolverType.MULTI_THREADED,
            num_parallel_runs=4
        )
        set_solver_option(model, opt)
    """
    invalidate_table_metadata(model)
    return com_ret(model.Analyze.SetSolverOption_3(
        int(option.solver_type),
        int(option.process_type),
        option.num_parallel_runs,
        option.response_file_size_max_mb,
        option.num_analysis_threads,
        option.stiff_case
    ), context="Analyze.SetSolverOption_3")


# =============================================================================
# Geometry modification
# =============================================================================

def modify_undeformed_geometry(
    model,
    case_name: str,
    scale_factor: float,
    stage: int = 0,
    original: bool = False
) -> int:
    """
    Modify undeformed geometry based on case results
    
    Args:
        model: SAP2000 SapModel object
        case_name: Case name
        scale_factor: Scale factor
        stage: Stage number (for staged construction)
        original: Whether to use original geometry
        
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.Analyze.ModifyUndeformedGeometry(
        case_name, scale_factor, stage, original
    ), context="Analyze.ModifyUndeformedGeometry")


def restore_undeformed_geometry(model) -> int:
    """
    Restore the original undeformed model geometry.

    This is a convenience wrapper around SAP2000
    `Analyze.ModifyUndeformedGeometry` with `Original=True`.
    """
    return modify_undeformed_geometry(model, "", 1.0, 0, True)


def modify_undeformed_geometry_mode_shape(
    model,
    case_name: str,
    mode: int,
    max_disp: float,
    direction: int,
    original: bool = False
) -> int:
    """
    Modify undeformed geometry based on mode shape
    
    Args:
        model: SAP2000 SapModel object
        case_name: Modal case name
        mode: Mode number
        max_disp: Maximum displacement
        direction: Direction (`1=UX`, `2=UY`, `3=UZ`, `4=RX`, `5=RY`, `6=RZ`)
        original: Whether to use original geometry
        
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.Analyze.ModifyUndeformedGeometryModeShape(
        case_name, mode, max_disp, direction, original
    ), context="Analyze.ModifyUndeformedGeometryModeShape")


def merge_analysis_results(model, file_name: str) -> int:
    """
    Merge analysis result files
    
    Args:
        model: SAP2000 SapModel object
        file_name: Result file path
        
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    return com_ret(model.Analyze.MergeAnalysisResults(file_name), context="Analyze.MergeAnalysisResults")
