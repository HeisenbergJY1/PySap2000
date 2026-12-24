"""Response-spectrum case definitions, distinct from spectrum functions."""

from dataclasses import dataclass
from enum import IntEnum
from typing import Optional, Tuple

from PySap2000.com_helper import text, valid_name, valid_numbers
from PySap2000.contracts import model_operation
from ..load_case import LoadCase, LoadCaseType
from ._common import CaseReader, Damping, DIRECTIONS, codes, read_damping


class DirectionCombination(IntEnum):
    SRSS = 1
    ABS = 2
    CQC3 = 3


class ModalCombination(IntEnum):
    CQC = 1
    SRSS = 2
    ABS = 3
    GMC = 4
    NRC_10_PERCENT = 5
    DOUBLE_SUM = 6


class RigidCombination(IntEnum):
    SRSS = 1
    ABS = 2


@dataclass(frozen=True)
class SpectrumLoad:
    direction: str
    function: str
    scale_factor: float
    coordinate_system: str
    angle_deg: float

    @property
    def scale_unit(self) -> str:
        return "length/s^2" if self.direction.startswith("U") else "dimensionless"


@dataclass(frozen=True)
class ResponseSpectrumDefinition:
    """Eccentricity is a ratio. Individual diaphragm overrides are native lengths."""

    name: str
    modal_case: str
    loads: Tuple[SpectrumLoad, ...]
    damping: Damping
    direction_combination: DirectionCombination
    direction_factor: Optional[float]
    modal_combination: ModalCombination
    frequency_1_hz: Optional[float]
    frequency_2_hz: Optional[float]
    rigid_combination: RigidCombination
    duration_s: Optional[float]
    eccentricity: float
    diaphragm_overrides: Tuple[Tuple[str, float], ...]


@model_operation(read_only=True)
def get_response_spectrum_definition(model, name: str) -> ResponseSpectrumDefinition:
    """Read one spectrum case. U1–U3 factors use current length/s², R1–R3 are unitless."""
    if LoadCase.get_by_name(model, name).case_type != LoadCaseType.RESPONSE_SPECTRUM:
        raise ValueError(f"Expected a response spectrum case: {name!r}")
    reader = CaseReader(model, "ResponseSpectrum", name)
    loads = reader.rows(
        "GetLoads",
        (lambda d: d in DIRECTIONS, valid_name, valid_numbers, text, valid_numbers),
        lambda d, f, s, cs, a: SpectrumLoad(d, f, s, cs or "Global", a),
    )
    (modal,) = reader.values("GetModalCase", text)
    direction, sf = reader.values("GetDirComb", codes(*DirectionCombination), valid_numbers)
    method, f1, f2, rigid, td = reader.values(
        "GetModalComb_1",
        codes(*ModalCombination),
        valid_numbers,
        valid_numbers,
        codes(*RigidCombination),
        valid_numbers,
    )
    (ecc,) = reader.values("GetEccentricity", valid_numbers)
    overrides = reader.rows(
        "GetDiaphragmEccentricityOverride", (valid_name, valid_numbers), lambda n, d: (n, d)
    )
    return ResponseSpectrumDefinition(
        name=name,
        modal_case=modal,
        loads=loads,
        damping=read_damping(reader, modal=True),
        direction_combination=DirectionCombination(direction),
        direction_factor=sf if direction == DirectionCombination.ABS else None,
        modal_combination=ModalCombination(method),
        frequency_1_hz=f1 if method == ModalCombination.GMC else None,
        frequency_2_hz=f2 if method == ModalCombination.GMC else None,
        rigid_combination=RigidCombination(rigid),
        duration_s=td if method == ModalCombination.DOUBLE_SUM else None,
        eccentricity=ecc,
        diaphragm_overrides=overrides,
    )
