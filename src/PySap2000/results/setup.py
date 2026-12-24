# -*- coding: utf-8 -*-
"""
setup.py - Analysis result output settings.

Function wrappers for the SAP2000 `Results.Setup` API.

SAP2000 API:
- Results.Setup.DeselectAllCasesAndCombosForOutput
- Results.Setup.SetCaseSelectedForOutput / GetCaseSelectedForOutput
- Results.Setup.SetComboSelectedForOutput / GetComboSelectedForOutput
- Results.Setup.SetOptionBaseReactLoc / GetOptionBaseReactLoc
- Results.Setup.SetOptionBucklingMode / GetOptionBucklingMode
- Results.Setup.SetOptionDirectHist / GetOptionDirectHist
- Results.Setup.SetOptionModalHist / GetOptionModalHist
- Results.Setup.SetOptionModeShape / GetOptionModeShape
- Results.Setup.SetOptionMultiStepStatic / GetOptionMultiStepStatic
- Results.Setup.SetOptionMultiValuedCombo / GetOptionMultiValuedCombo
- Results.Setup.SetOptionNLStatic / GetOptionNLStatic
- Results.Setup.SetOptionPSD / GetOptionPSD
- Results.Setup.SetOptionSteadyState / GetOptionSteadyState
- Results.Setup.SetSectionCutSelectedForOutput / GetSectionCutSelectedForOutput
- Results.Setup.SelectAllSectionCutsForOutput
"""

from contextlib import contextmanager
from copy import deepcopy
from typing import Dict, Iterator, List, NamedTuple, Optional, Tuple
from PySap2000._names import normalize_names
from PySap2000._mutation import invalidate_table_metadata
from PySap2000.com_helper import (
    boolean, com_ret, integer, native_read, read_name_list, required_fields,
    required_values, valid_name, valid_numbers,
)
from PySap2000.contracts import model_operation
from PySap2000.exceptions import PySap2000Error, ResultError
from PySap2000.logger import get_logger
from ._read_context import _ReadContext, _UnitContext, _contexts, current_context, invalidate_selection


def deselect_all_cases_and_combos(model) -> int:
    """
    Deselect all cases and combinations for output.

    This is commonly called before querying results so the caller can select
    only the required cases or combinations.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        `0` if successful.
        
    Example:
        deselect_all_cases_and_combos(model)
        set_case_selected_for_output(model, "DEAD", True)
        results = get_joint_displ(model, "ALL", ItemTypeElm.GROUP_ELM)
    """
    invalidate_selection(model)
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.DeselectAllCasesAndCombosForOutput())


def set_case_selected_for_output(model, case_name: str, selected: bool = True) -> int:
    """
    Set whether a case is selected for output.
    
    Args:
        model: SAP2000 SapModel object
        case_name: Case name
        selected: `True` to select, `False` to deselect
        
    Returns:
        `0` if successful.
        
    Example:
        set_case_selected_for_output(model, "DEAD", True)
        set_case_selected_for_output(model, "MODAL", True)
    """
    invalidate_selection(model)
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetCaseSelectedForOutput(case_name, selected))


def get_case_selected_for_output(model, case_name: str) -> bool:
    """
    Get whether a case is selected for output.
    
    Args:
        model: SAP2000 SapModel object
        case_name: Case name
        
    Returns:
        `True` if selected, otherwise `False`.
    """
    return required_values("Results.Setup.GetCaseSelectedForOutput", case_name,
        lambda: model.Results.Setup.GetCaseSelectedForOutput(case_name, False), boolean)[0]


def set_combo_selected_for_output(model, combo_name: str, selected: bool = True) -> int:
    """
    Set whether a combination is selected for output.
    
    Args:
        model: SAP2000 SapModel object
        combo_name: Combination name
        selected: `True` to select, `False` to deselect
        
    Returns:
        `0` if successful.
        
    Example:
        set_combo_selected_for_output(model, "COMB1", True)
    """
    invalidate_selection(model)
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetComboSelectedForOutput(combo_name, selected))


def get_combo_selected_for_output(model, combo_name: str) -> bool:
    """
    Get whether a combination is selected for output.
    
    Args:
        model: SAP2000 SapModel object
        combo_name: Combination name
        
    Returns:
        `True` if selected, otherwise `False`.
    """
    return required_values("Results.Setup.GetComboSelectedForOutput", combo_name,
        lambda: model.Results.Setup.GetComboSelectedForOutput(combo_name, False), boolean)[0]


def select_cases_for_output(model, case_names: List[str]) -> int:
    """
    Convenience helper that clears all selections and selects the given cases.
    
    Args:
        model: SAP2000 SapModel object
        case_names: List of case names
        
    Returns:
        `0` if successful.
        
    Example:
        select_cases_for_output(model, ["DEAD", "LIVE"])
    """
    from PySap2000.com_helper import run_write_steps
    steps = [("DeselectAllCasesAndCombosForOutput", lambda: deselect_all_cases_and_combos(model))]
    steps.extend((name, lambda n=name: set_case_selected_for_output(model, n, True)) for name in normalize_names(case_names))
    return run_write_steps(steps, context="select_cases_for_output")


def select_combos_for_output(model, combo_names: List[str]) -> int:
    """
    Convenience helper that clears all selections and selects the given combinations.
    
    Args:
        model: SAP2000 SapModel object
        combo_names: List of combination names
        
    Returns:
        `0` if successful.
        
    Example:
        select_combos_for_output(model, ["COMB1", "COMB2"])
    """
    from PySap2000.com_helper import run_write_steps
    steps = [("DeselectAllCasesAndCombosForOutput", lambda: deselect_all_cases_and_combos(model))]
    steps.extend((name, lambda n=name: set_combo_selected_for_output(model, n, True)) for name in normalize_names(combo_names))
    return run_write_steps(steps, context="select_combos_for_output")


# =============================================================================
# Output selection state helpers
# =============================================================================

def get_output_selection_state(model) -> Dict[str, object]:
    """
    Capture the current selected output cases/combos and combo output option.

    Returns a plain dictionary suitable for `restore_output_selection_state`.
    """
    from ._validation import result_count

    def read_names(result, context):
        count = result_count(result, context=context, array_indices=(1,), string_indices=(1,))
        if com_ret(result, context=context) != 0:
            raise ResultError("Cannot snapshot result output selection", details={"context": context})
        return list(result[1]) if count else []

    case_names = read_names(model.LoadCases.GetNameList_1(0, []), "LoadCases.GetNameList_1")
    combo_names = read_names(model.RespCombo.GetNameList(0, []), "RespCombo.GetNameList")
    return {
        "cases": {name: get_case_selected_for_output(model, name) for name in case_names},
        "combos": {name: get_combo_selected_for_output(model, name) for name in combo_names},
        "multi_valued_combo_option": get_option_multi_valued_combo(model),
    }



def restore_output_selection_state(model, state: Dict[str, object]) -> int:
    """
    Restore a state captured by `get_output_selection_state`.

    Attempts every restoration step. Returns the first non-zero COM return
    code, or `0` if all calls succeed. If the first failure raises (including
    in strict mode), that exception is re-raised after the remaining steps.
    """
    steps = [lambda: deselect_all_cases_and_combos(model)]
    steps.extend(lambda n=name: set_case_selected_for_output(model, n, True)
                 for name, selected in dict(state.get("cases", {})).items() if selected)
    steps.extend(lambda n=name: set_combo_selected_for_output(model, n, True)
                 for name, selected in dict(state.get("combos", {})).items() if selected)
    if "multi_valued_combo_option" in state:
        steps.append(lambda: set_option_multi_valued_combo(model, int(state["multi_valued_combo_option"])))

    first_failure = None
    for step in steps:
        try:
            code = step()
            if code != 0 and first_failure is None:
                first_failure = code
        except Exception as error:
            # In strict mode COM errors raise; still attempt the remaining settings.
            if first_failure is None:
                first_failure = error
    if isinstance(first_failure, Exception):
        raise first_failure
    return first_failure or 0


def _requested_selection(state, load_cases, load_combos, option):
    target = {"cases": dict(state["cases"]), "combos": dict(state["combos"]),
              "multi_valued_combo_option": state["multi_valued_combo_option"]}
    if load_cases is not None or load_combos is not None:
        target["cases"] = dict.fromkeys(target["cases"], False)
        target["combos"] = dict.fromkeys(target["combos"], False)
        target["cases"].update(dict.fromkeys(normalize_names(load_cases) if load_cases is not None else (), True))
        target["combos"].update(dict.fromkeys(normalize_names(load_combos) if load_combos is not None else (), True))
    if option is not None:
        target["multi_valued_combo_option"] = option
    return target


def _checked_selection(code, operation):
    if code != 0:
        raise ResultError("Cannot configure result output selection",
                          details={"return_code": code, "context": operation})


@contextmanager
def _selection_scope(model, load_cases, load_combos, option, *, cache_units=False, restore_always=False,
                     nl_static_option=None):
    parent = current_context(model)
    state = parent.selection if parent is not None else None
    if state is None:
        state = get_output_selection_state(model)
        if parent is not None:
            parent.selection = state
    target = _requested_selection(state, load_cases, load_combos, option)
    # Capture both snapshots before changing either setting. Restore selection first.
    with nonlinear_output_scope(model, nl_static_option, preserve=restore_always):
        with _apply_selection(model, load_cases, load_combos, option, parent, state, target,
                              cache_units, restore_always):
            yield


@contextmanager
def _apply_selection(model, load_cases, load_combos, option, parent, state, target, cache_units, restore_always):
    requested = load_cases is not None or load_combos is not None or option is not None
    apply = requested and (parent is None or target != state)
    context = _ReadContext(model, target)
    if parent is not None:
        context.units = parent.units
    if cache_units and context.units is None:
        context.units = _UnitContext()
    token = _contexts.set((*_contexts.get(), context))

    def restore():
        if not restore_always and not apply and context.selection == state:
            return
        context.managed_write = True
        try:
            _checked_selection(restore_output_selection_state(model, state), "restore_output_selection_state")
        except BaseException:
            context.managed_write = False
            invalidate_selection(model, all_contexts=True)
            raise
        finally:
            context.managed_write = False

    try:
        try:
            if apply:
                context.managed_write = True
                try:
                    if load_cases is not None or load_combos is not None:
                        _checked_selection(deselect_all_cases_and_combos(model), "DeselectAllCasesAndCombosForOutput")
                        for name, selected in target["cases"].items():
                            if selected:
                                _checked_selection(set_case_selected_for_output(model, name, True), f"SetCaseSelectedForOutput({name})")
                        for name, selected in target["combos"].items():
                            if selected:
                                _checked_selection(set_combo_selected_for_output(model, name, True), f"SetComboSelectedForOutput({name})")
                    if option is not None:
                        _checked_selection(set_option_multi_valued_combo(model, option), "SetOptionMultiValuedCombo")
                finally:
                    context.managed_write = False
            yield
        except BaseException as original:
            try:
                restore()
            except Exception as failure:
                _record_restore_failure(original, "result output selection", failure)
                get_logger("results").error("Could not restore output selection", exc_info=True)
            raise
        else:
            try:
                restore()
            except BaseException as failure:
                _record_restore_failure(failure, "result output selection", failure)
                raise
    finally:
        # copy_context() inherits this object. Expire it before resetting the
        # owner's binding so copied contexts cannot reuse a completed scope.
        context.model = None
        context.selection = None
        _contexts.reset(token)


@contextmanager
def result_output_selection(
    model,
    load_cases: Optional[List[str]] = None,
    load_combos: Optional[List[str]] = None,
    multi_valued_combo_option: Optional[int] = None,
) -> Iterator[None]:
    """Temporarily select output, reusing equivalent nested selections.

    ``None`` for both lists preserves the current selection; either list supplied
    replaces both selections (an empty list selects nothing). With no arguments
    this remains a no-op. Nested changes restore their enclosing selection.
    Units are read afresh per query unless an explicit result_read_scope
    encloses this context.
    """
    if load_cases is None and load_combos is None and multi_valued_combo_option is None:
        yield
        return
    with _selection_scope(model, load_cases, load_combos, multi_valued_combo_option):
        yield


def _record_restore_failure(error, label, failure):
    details = getattr(failure, "details", None) or {}
    code = details.get("return_code")
    if details.get("restore_failures"):
        # A failing restore callback may itself have read and restored state.
        nested = dict(step=label, error_type=type(failure).__name__, message=str(failure),
                      details=deepcopy(details))
        error.restore_errors = [*getattr(error, "restore_errors", ()), nested]
    reason = f"return code {code}" if code is not None else f"{type(failure).__name__}: {failure}"
    error.restore_failures = [*getattr(error, "restore_failures", ()), f"{label}: {reason}"]
    if error is failure:
        error.restore_only = True
    if isinstance(error, PySap2000Error):
        if getattr(error, "restore_errors", None):
            error.details["restore_errors"] = error.restore_errors
        error.details.update(state_restored=False, restore_failures=error.restore_failures,
                             retryable=False, side_effects_possible=True)


@contextmanager
def nonlinear_output_scope(model, option: Optional[int] = None, *, preserve: bool = False):
    """Restore the enclosing NL static option. A second error stays on the primary exception."""
    if option is None and not preserve:
        yield
        return
    if option is not None and (type(option) is not int or option not in (1, 2, 3)):
        raise ValueError("Nonlinear static output option must be 1, 2 or 3")
    initial = get_option_nl_static(model)
    if initial not in (1, 2, 3):
        raise ResultError("Invalid nonlinear static output option")
    original = None
    try:
        if option is not None and option != initial:
            _checked_selection(set_option_nl_static(model, option), "SetOptionNLStatic")
        yield
    except BaseException as exc:
        original = exc
        raise
    finally:
        try:
            _checked_selection(set_option_nl_static(model, initial), "restore SetOptionNLStatic")
        except Exception as failure:
            _record_restore_failure(original if original is not None else failure,
                                    "nonlinear static output option", failure)
            if original is None:
                raise


@contextmanager
def result_read_scope(
    model,
    load_cases: Optional[List[str]] = None,
    load_combos: Optional[List[str]] = None,
    multi_valued_combo_option: Optional[int] = None,
    *, nl_static_option: Optional[int] = None, preserve_output: bool = False,
) -> Iterator[None]:
    """Read a batch with one output snapshot and one lazy display-unit read.

    All existing result functions and helper classes can be used in this scope;
    they keep their normal return types. Equivalent nested selections need no
    COM setup calls, while different selections restore the enclosing state.
    Omitting both lists uses the current output selection. Supplying either list
    replaces both case and combo selections; empty lists select nothing.

    Display units must stay fixed during a batch. Coordinate systems and source
    API names on result metadata retain each reader's own meaning. Result values
    are never cached. Public output setters invalidate the selection cache, but
    raw COM writes, model edits, and simultaneous access to the same model must
    be kept outside the scope. A copied execution context inherits the active
    scope, including units and selection invalidation, for the same model. It
    stops reusing that scope when the owning context manager exits.

    Example::

        with result_read_scope(model, load_cases=["DEAD"]):
            displacement = PointResults(model).get_displacement("1")
            forces = FrameResults(model).forces("BEAM")

    Set nl_static_option to 1, 2 or 3 for a temporary nonlinear static output
    mode. preserve_output=True restores both selection and nonlinear output
    even if the caller supplied no overrides. A failed snapshot leaves output
    untouched. Restore failures are attached to the original exception as
    restore_failures, or raised directly if the read succeeded.
    """
    with _selection_scope(model, load_cases, load_combos, multi_valued_combo_option,
                          cache_units=True, restore_always=preserve_output, nl_static_option=nl_static_option):
        yield


# =============================================================================
# Base reaction location options
# =============================================================================

def get_option_base_react_loc(model) -> Tuple[float, float, float]:
    """
    Get the reporting location for base reactions.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Tuple `(gx, gy, gz)` in global coordinates.
    """
    return required_values("Results.Setup.GetOptionBaseReactLoc", "options",
        lambda: model.Results.Setup.GetOptionBaseReactLoc(0.0, 0.0, 0.0),
        valid_numbers, valid_numbers, valid_numbers)


def set_option_base_react_loc(model, gx: float, gy: float, gz: float) -> int:
    """
    Set the reporting location for base reactions.
    
    Args:
        model: SAP2000 SapModel object
        gx: Global X coordinate
        gy: Global Y coordinate
        gz: Global Z coordinate
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetOptionBaseReactLoc(gx, gy, gz))


# =============================================================================
# Buckling mode options
# =============================================================================

class ModeRange(NamedTuple):
    """Native start and end mode indices plus the independent all-modes switch."""

    start: int
    end: int
    all_modes: bool = False


def _valid_range(start, end, all_modes):
    return (integer(start) and integer(end) and boolean(all_modes)
            and (all_modes or 1 <= start <= end))


def get_mode_shape_range(model) -> ModeRange:
    """Return the full vibration-mode selection for lossless restoration."""
    return ModeRange(*required_fields(
        "Results.Setup.GetOptionModeShape", "options",
        lambda: model.Results.Setup.GetOptionModeShape(0, 0, False), 3, validate=_valid_range,
    ))


def get_buckling_mode_range(model) -> ModeRange:
    """Return the full buckling-mode selection for lossless restoration."""
    return ModeRange(*required_fields(
        "Results.Setup.GetOptionBucklingMode", "options",
        lambda: model.Results.Setup.GetOptionBucklingMode(0, 0, False), 3, validate=_valid_range,
    ))


@model_operation(read_only=True)
def get_section_cut_names(model) -> List[str]:
    """Return verified section-cut names in the native order."""
    return read_name_list(model, "SectCut")


@model_operation(read_only=True)
def get_analysis_point_names(model) -> List[str]:
    """Include analysis points generated during meshing, even without objects."""
    return read_name_list(model, "PointElm")


def _apply_output_option(model, label, getter, setter, target):
    _checked_selection(native_read(label, "options", lambda: setter(model, *target)), label)
    actual = getter(model)
    actual = actual if isinstance(actual, ModeRange) else (actual,)
    if actual != target:
        raise ResultError("Result option readback differs from the request",
                          details={"context": label, "expected": target, "actual": actual})


@contextmanager
def result_options_scope(
    model, *, modal_history: Optional[int] = None, direct_history: Optional[int] = None,
    multi_step_static: Optional[int] = None, nl_static: Optional[int] = None,
    mode_shape: Optional[ModeRange] = None, buckling_mode: Optional[ModeRange] = None,
    section_cuts: Optional[List[str]] = None,
) -> Iterator[None]:
    """Temporarily configure output alongside result_read_scope.

    Modes are 1 (envelope), 2 (step-by-step), 3 (last step). Named cuts are
    enabled without deselecting other cuts. Only requested options are captured.
    Verify every switch and restoration. A failed restoration is attached to
    the primary exception as restore_failures, or raised when the query succeeded.
    """
    plan = []
    for label, requested, getter, setter in (
        ("ModalHist", modal_history, get_option_modal_hist, set_option_modal_hist),
        ("DirectHist", direct_history, get_option_direct_hist, set_option_direct_hist),
        ("MultiStepStatic", multi_step_static, get_option_multi_step_static, set_option_multi_step_static),
        ("NLStatic", nl_static, get_option_nl_static, set_option_nl_static),
    ):
        if requested is None:
            continue
        if not integer(requested) or requested not in (1, 2, 3):
            raise ValueError(f"{label} requires 1, 2 or 3")
        previous = getter(model)
        if previous not in (1, 2, 3):
            raise ResultError(f"Invalid initial {label} output mode")
        plan.append((label, getter, setter, (previous,), (requested,)))
    for label, requested, getter, setter in (
        ("ModeShape", mode_shape, get_mode_shape_range, set_option_mode_shape),
        ("BucklingMode", buckling_mode, get_buckling_mode_range, set_option_buckling_mode),
    ):
        if requested is None:
            continue
        if not isinstance(requested, ModeRange) or not _valid_range(*requested):
            raise ValueError(f"{label} requires a valid ModeRange")
        plan.append((label, getter, setter, getter(model), requested))
    if section_cuts is not None:
        if (not isinstance(section_cuts, (tuple, list)) or not all(map(valid_name, section_cuts))
                or len(set(section_cuts)) != len(section_cuts)):
            raise ValueError("Expected distinct section cut names")
        for name in section_cuts:
            def get_cut(m, cut=name):
                return get_section_cut_selected_for_output(m, cut)

            def set_cut(m, flag, cut=name):
                return set_section_cut_selected_for_output(m, cut, flag)

            plan.append((f"SectionCut({name})", get_cut, set_cut, (get_cut(model),), (True,)))

    # Finish all snapshots before the first write. SAP can change state even
    # when returning a failed setter status, so register the undo first.
    undo = []
    primary = None
    try:
        for label, getter, setter, previous, requested in plan:
            if previous != requested:
                undo.append((label, getter, setter, previous))
                _apply_output_option(model, label, getter, setter, requested)
        yield
    except BaseException as exc:
        primary = exc
        raise
    finally:
        failed = None
        for label, getter, setter, previous in reversed(undo):
            try:
                _apply_output_option(model, label, getter, setter, previous)
            except Exception as exc:
                if failed is None:
                    failed = exc
                _record_restore_failure(primary if primary is not None else failed, label, exc)
        if primary is None and failed is not None:
            raise failed


def get_option_buckling_mode(model) -> int:
    """
    Get the buckling mode result option.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Buckling mode number (1-based).
    """
    return get_buckling_mode_range(model).start


def set_option_buckling_mode(model, buckling_mode_num: int, end_mode: int = None, all_modes: bool = False) -> int:
    """Select one buckling mode, a range, or all modes for result output."""
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetOptionBucklingMode(
        buckling_mode_num, buckling_mode_num if end_mode is None else end_mode, all_modes
    ), context="Results.Setup.SetOptionBucklingMode")


# =============================================================================
# Direct-history options
# =============================================================================

def get_option_direct_hist(model) -> int:
    """
    Get the direct-integration time-history result option.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Option value:
        `1` = Envelopes
        `2` = Step-by-Step
        `3` = Last Step
    """
    return required_values("Results.Setup.GetOptionDirectHist", "options",
        lambda: model.Results.Setup.GetOptionDirectHist(0), integer)[0]


def set_option_direct_hist(model, value: int) -> int:
    """
    Set the direct-integration time-history result option.
    
    Args:
        model: SAP2000 SapModel object
        value: Option value
            `1` = Envelopes
            `2` = Step-by-Step
            `3` = Last Step
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetOptionDirectHist(value))


# =============================================================================
# Modal-history options
# =============================================================================

def get_option_modal_hist(model) -> int:
    """
    Get the modal time-history result option.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Option value:
        `1` = Envelopes
        `2` = Step-by-Step
        `3` = Last Step
    """
    return required_values("Results.Setup.GetOptionModalHist", "options",
        lambda: model.Results.Setup.GetOptionModalHist(0), integer)[0]


def set_option_modal_hist(model, value: int) -> int:
    """
    Set the modal time-history result option.
    
    Args:
        model: SAP2000 SapModel object
        value: Option value
            `1` = Envelopes
            `2` = Step-by-Step
            `3` = Last Step
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetOptionModalHist(value))


# =============================================================================
# Mode-shape options
# =============================================================================

def get_option_mode_shape(model) -> Tuple[int, int]:
    """
    Get the mode-shape result option.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Tuple `(start_mode, end_mode)`. Use `get_mode_shape_range` for all three fields.
    """
    return get_mode_shape_range(model)[:2]


def set_option_mode_shape(model, mode_num: int, run_case_num: int = 1, all_modes: Optional[bool] = None) -> int:
    """
    Set the mode-shape result option.
    
    Args:
        model: SAP2000 SapModel object
        mode_num: Mode number (1-based)
        run_case_num: End mode (legacy argument name, 1-based)
        all_modes: Report all calculated modes regardless of the range
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    if all_modes is not None:
        return com_ret(model.Results.Setup.SetOptionModeShape(mode_num, run_case_num, all_modes),
                       context="Results.Setup.SetOptionModeShape")
    return com_ret(model.Results.Setup.SetOptionModeShape(mode_num, run_case_num),
                   context="Results.Setup.SetOptionModeShape")


# =============================================================================
# Multi-step static options
# =============================================================================

def get_option_multi_step_static(model) -> int:
    """
    Get the multi-step static result option.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Option value:
        `1` = Envelopes
        `2` = Step-by-Step
        `3` = Last Step
    """
    return required_values("Results.Setup.GetOptionMultiStepStatic", "options",
        lambda: model.Results.Setup.GetOptionMultiStepStatic(0), integer)[0]


def set_option_multi_step_static(model, value: int) -> int:
    """
    Set the multi-step static result option.
    
    Args:
        model: SAP2000 SapModel object
        value: Option value
            `1` = Envelopes
            `2` = Step-by-Step
            `3` = Last Step
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetOptionMultiStepStatic(value))


# =============================================================================
# Multi-valued combo options
# =============================================================================

def get_option_multi_valued_combo(model) -> int:
    """
    Get the multi-valued combination result option.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Option value:
        `1` = Envelopes
        `2` = Multiple Values if Possible
        `3` = Correspondence
    """
    return required_values("Results.Setup.GetOptionMultiValuedCombo", "options",
        lambda: model.Results.Setup.GetOptionMultiValuedCombo(0), integer)[0]


def set_option_multi_valued_combo(model, value: int) -> int:
    """
    Set the multi-valued combination result option.
    
    Args:
        model: SAP2000 SapModel object
        value: Option value
            `1` = Envelopes
            `2` = Multiple Values if Possible
            `3` = Correspondence
        
    Returns:
        `0` if successful.
    """
    invalidate_selection(model)
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetOptionMultiValuedCombo(value))


# =============================================================================
# Nonlinear static options
# =============================================================================

def get_option_nl_static(model) -> int:
    """
    Get the nonlinear static result option.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Option value:
        `1` = Envelopes
        `2` = Step-by-Step
        `3` = Last Step
    """
    return required_values("Results.Setup.GetOptionNLStatic", "options",
        lambda: model.Results.Setup.GetOptionNLStatic(0), integer)[0]


def set_option_nl_static(model, value: int) -> int:
    """
    Set the nonlinear static result option.
    
    Args:
        model: SAP2000 SapModel object
        value: Option value
            `1` = Envelopes
            `2` = Step-by-Step
            `3` = Last Step
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetOptionNLStatic(value))


# =============================================================================
# PSD options
# =============================================================================

def get_option_psd(model) -> int:
    """
    Get the power spectral density result option.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Option value:
        `1` = RMS
        `2` = sqrt(PSD)
    """
    return required_values("Results.Setup.GetOptionPSD", "options",
        lambda: model.Results.Setup.GetOptionPSD(0), integer)[0]


def set_option_psd(model, value: int) -> int:
    """
    Set the power spectral density result option.
    
    Args:
        model: SAP2000 SapModel object
        value: Option value
            `1` = RMS
            `2` = sqrt(PSD)
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetOptionPSD(value))


# =============================================================================
# Steady-state options
# =============================================================================

def get_option_steady_state(model) -> int:
    """
    Get the steady-state result option.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Option value:
        `1` = Envelopes
        `2` = At Frequencies
    """
    return required_values("Results.Setup.GetOptionSteadyState", "options",
                           lambda: model.Results.Setup.GetOptionSteadyState(0, 0), integer, integer)[0]


def set_option_steady_state(model, value: int, steady_state_option: int = 1) -> int:
    """Set the output mode and steady-state component option."""
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetOptionSteadyState(value, steady_state_option), context="Results.Setup.SetOptionSteadyState")


# =============================================================================
# Section-cut options
# =============================================================================

def get_section_cut_selected_for_output(model, name: str) -> bool:
    """
    Get whether a section cut is selected for output.
    
    Args:
        model: SAP2000 SapModel object
        name: Section-cut name
        
    Returns:
        `True` if selected, otherwise `False`.
    """
    return required_values("Results.Setup.GetSectionCutSelectedForOutput", name,
        lambda: model.Results.Setup.GetSectionCutSelectedForOutput(name, False), boolean)[0]


def set_section_cut_selected_for_output(model, name: str, selected: bool = True) -> int:
    """
    Set whether a section cut is selected for output.
    
    Args:
        model: SAP2000 SapModel object
        name: Section-cut name
        selected: `True` to select, `False` to deselect
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SetSectionCutSelectedForOutput(name, selected))


def select_all_section_cuts_for_output(model, selected: bool = True) -> int:
    """
    Select or deselect all section cuts for output.
    
    Args:
        model: SAP2000 SapModel object
        selected: `True` to select all, `False` to deselect all
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.Results.Setup.SelectAllSectionCutsForOutput(selected))
