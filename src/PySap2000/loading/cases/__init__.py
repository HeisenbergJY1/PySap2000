"""Typed case definitions. Existing creation helpers remain in loading.load_case."""

from ._common import Damping, DampingType
from .direct_history import DirectSolver, IntegrationMethod, TimeIntegration
from .modal_history import ModalSolver
from .response_spectrum import (
    DirectionCombination,
    ModalCombination,
    RigidCombination,
    ResponseSpectrumDefinition,
    SpectrumLoad,
    get_response_spectrum_definition,
)
from .time_history import (
    HistoryLoad,
    HistoryStep,
    TimeHistoryDefinition,
    get_time_history_step,
    get_time_history_definition,
)

__all__ = [
    "Damping",
    "DampingType",
    "DirectSolver",
    "IntegrationMethod",
    "TimeIntegration",
    "ModalSolver",
    "DirectionCombination",
    "ModalCombination",
    "RigidCombination",
    "ResponseSpectrumDefinition",
    "SpectrumLoad",
    "HistoryLoad",
    "HistoryStep",
    "TimeHistoryDefinition",
    "get_time_history_step",
    "get_time_history_definition",
    "get_response_spectrum_definition",
]
