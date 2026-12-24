"""Type-directed dispatch for all four CSI history interfaces."""

from dataclasses import dataclass
from typing import NamedTuple, Optional, Tuple, Union

from PySap2000.com_helper import integer, text, valid_name, valid_numbers
from PySap2000.contracts import model_operation
from ..load_case import LoadCase, LoadCaseType, TimeHistorySubType
from ._common import CaseReader, Damping, DIRECTIONS, positive_number, read_damping
from .direct_history import DirectSolver, TimeIntegration, read_direct_options
from .modal_history import ModalSolver, read_modal_options

_INTERFACES = {
    LoadCaseType.LINEAR_HISTORY: "ModHistLinear",
    LoadCaseType.NONLINEAR_HISTORY: "ModHistNonlinear",
    LoadCaseType.LINEAR_DYNAMIC: "DirHistLinear",
    LoadCaseType.NONLINEAR_DYNAMIC: "DirHistNonlinear",
}


class HistoryStep(NamedTuple):
    output_steps: int
    dt_s: float


@dataclass(frozen=True)
class HistoryLoad:
    load_type: str
    load_name: str
    function: str
    scale_factor: float
    time_scale: float
    arrival_time_s: float
    coordinate_system: Optional[str]
    angle_deg: Optional[float]

    @property
    def scale_unit(self) -> str:
        if self.load_type == "Accel" and self.load_name.startswith("U"):
            return "length/s^2"
        return "dimensionless"


@dataclass(frozen=True)
class TimeHistoryDefinition:
    """One native history case. Inapplicable method-specific settings are None."""

    name: str
    case_type: LoadCaseType
    output_steps: int
    dt_s: float
    loads: Tuple[HistoryLoad, ...]
    damping: Damping
    modal_case: Optional[str] = None
    initial_case: Optional[str] = None
    motion_type: Optional[TimeHistorySubType] = None
    integration: Optional[TimeIntegration] = None
    geometric_nonlinearity: Optional[int] = None
    mass_source: Optional[str] = None
    solver: Optional[Union[ModalSolver, DirectSolver]] = None


def _history_reader(model, name):
    kind = LoadCase.get_by_name(model, name).case_type
    if kind not in _INTERFACES:
        raise ValueError(f"Expected a time history case: {name!r}")
    return kind, CaseReader(model, _INTERFACES[kind], name)


def _step(reader):
    return HistoryStep(*reader.values("GetTimeStep", lambda n: integer(n) and n > 0, positive_number))


@model_operation(read_only=True)
def get_time_history_step(model, name: str) -> HistoryStep:
    """Read the saved output grid without loading excitations, damping or solution controls."""
    _, reader = _history_reader(model, name)
    return _step(reader)


def _load(kind, name, function, sf, tf, arrival, axes, angle):
    if kind == "Accel":
        if name not in DIRECTIONS:
            raise ValueError("Invalid acceleration direction")
        return HistoryLoad(kind, name, function, sf, tf, arrival, axes or "Global", angle)
    return HistoryLoad(kind, name, function, sf, tf, arrival, None, None)


@model_operation(read_only=True)
def get_time_history_definition(model, name: str) -> TimeHistoryDefinition:
    """Read the active linear/nonlinear modal or direct-integration definition."""
    kind, reader = _history_reader(model, name)
    grid = _step(reader)
    loads = reader.rows(
        "GetLoads",
        (
            lambda k: k in ("Load", "Accel"),
            valid_name,
            valid_name,
            valid_numbers,
            positive_number,
            valid_numbers,
            text,
            valid_numbers,
        ),
        _load,
    )
    modal = kind in (LoadCaseType.LINEAR_HISTORY, LoadCaseType.NONLINEAR_HISTORY)
    settings = read_modal_options(reader, kind) if modal else read_direct_options(reader, kind)
    return TimeHistoryDefinition(
        name, kind, grid.output_steps, grid.dt_s, loads, read_damping(reader, modal=modal), **settings
    )
