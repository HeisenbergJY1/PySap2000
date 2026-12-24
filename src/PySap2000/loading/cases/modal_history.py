"""Modal time history settings."""

from dataclasses import dataclass

from PySap2000.com_helper import integer, text, valid_numbers
from ..load_case import LoadCaseType, TimeHistorySubType
from ._common import codes


@dataclass(frozen=True)
class ModalSolver:
    static_period_s: float
    max_substep_s: float
    min_substep_s: float
    force_tolerance: float
    energy_tolerance: float
    max_iterations: int
    min_iterations: int
    convergence_factor: float


def read_modal_options(reader, kind):
    (modal,) = reader.values("GetModalCase", text)
    if kind == LoadCaseType.LINEAR_HISTORY:
        (motion,) = reader.values("GetMotionType", codes(*TimeHistorySubType))
        return dict(modal_case=modal, motion_type=TimeHistorySubType(motion))
    (initial,) = reader.values("GetInitialCase", text)
    params = reader.values("GetSolControlParameters", *([valid_numbers] * 5), integer, integer, valid_numbers)
    return dict(modal_case=modal, initial_case=initial, solver=ModalSolver(*params))
