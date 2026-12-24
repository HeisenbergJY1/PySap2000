"""Direct integration history settings and nonlinear solution controls."""

from dataclasses import dataclass
from enum import IntEnum
from typing import Optional

from PySap2000.com_helper import boolean, integer, text, valid_numbers
from ..load_case import LoadCaseType
from ._common import codes


class IntegrationMethod(IntEnum):
    NEWMARK = 1
    WILSON = 2
    COLLOCATION = 3
    HHT = 4
    CHUNG_HULBERT = 5


@dataclass(frozen=True)
class TimeIntegration:
    """Only parameters specified by the selected integration method are populated."""

    method: IntegrationMethod
    alpha: Optional[float]
    beta: Optional[float]
    gamma: Optional[float]
    theta: Optional[float]
    m: Optional[float]


@dataclass(frozen=True)
class DirectSolver:
    max_substep_s: float
    min_substep_s: float
    max_constant_stiffness_iterations: int
    max_newton_iterations: int
    convergence_tolerance: float
    event_stepping: bool
    event_tolerance: float
    max_line_searches: int
    line_search_tolerance: float
    line_search_step_factor: float


def read_direct_options(reader, kind):
    (initial,) = reader.values("GetInitialCase", text)
    code, alpha, beta, gamma, theta, m = reader.values(
        "GetTimeIntegration", codes(*IntegrationMethod), *([valid_numbers] * 5)
    )
    integration = TimeIntegration(
        IntegrationMethod(code),
        alpha if code in (4, 5) else None,
        beta if code in (1, 3, 5) else None,
        gamma if code in (1, 3, 5) else None,
        theta if code in (2, 3) else None,
        m if code == 5 else None,
    )
    if kind == LoadCaseType.LINEAR_DYNAMIC:
        return dict(initial_case=initial, integration=integration)
    (geom,) = reader.values("GetGeometricNonlinearity", codes(0, 1, 2))
    (mass,) = reader.values("GetMassSource", text)
    params = reader.values(
        "GetSolControlParameters",
        valid_numbers,
        valid_numbers,
        integer,
        integer,
        valid_numbers,
        boolean,
        valid_numbers,
        integer,
        valid_numbers,
        valid_numbers,
    )
    return dict(
        initial_case=initial,
        integration=integration,
        geometric_nonlinearity=geom,
        mass_source=mass,
        solver=DirectSolver(*params),
    )
