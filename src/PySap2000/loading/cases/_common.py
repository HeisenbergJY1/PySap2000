"""Validated native case reads. Lengths use the current SAP display system."""

from dataclasses import dataclass
from enum import IntEnum
from typing import Optional, Tuple

from PySap2000.com_helper import (
    integer,
    required_fields,
    required_rows,
    required_values,
    valid_columns,
    valid_numbers,
)
from PySap2000.exceptions import COMError


DIRECTIONS = ("U1", "U2", "U3", "R1", "R2", "R3")


def codes(*allowed):
    return lambda v: integer(v) and v in allowed


def positive_number(value):
    return valid_numbers(value) and value > 0


def ratio(value):
    return valid_numbers(value) and 0 <= value < 1


class CaseReader:
    """Bind operation, case name and native status to each validation error."""

    def __init__(self, model, interface, name):
        self.model = model
        self.interface = interface
        self.name = name

    def _call(self, method):
        api = getattr(self.model.LoadCases, self.interface)
        return getattr(api, method)(self.name)

    def _operation(self, method):
        return f"LoadCases.{self.interface}.{method}"

    def values(self, method, *checks):
        return required_values(self._operation(method), self.name, lambda: self._call(method), *checks)

    def rows(self, method, checks, factory):
        return tuple(
            required_rows(self._operation(method), self.name, lambda: self._call(method), checks, factory)
        )

    def interpolated(self, kind):
        method = "GetDampInterpolated"

        def valid(code, count, x, damping):
            return (
                integer(code)
                and code == kind
                and valid_columns(count, x, damping)
                and all(positive_number(v) and ratio(d) for v, d in zip(x or (), damping or ()))
            )

        _, _, x, damping = required_fields(
            self._operation(method), self.name, lambda: self._call(method), 4, validate=valid
        )
        return tuple(zip(x or (), damping or ()))

    def inconsistent(self, method, reason):
        raise COMError(
            reason,
            details={
                "operation": self._operation(method),
                "object": self.name,
                "native_return_code": 0,
                "return_code": 0,
                "malformed": True,
            },
        )


class DampingType(IntEnum):
    PROPORTIONAL = 1
    PROPORTIONAL_PERIOD = 2
    PROPORTIONAL_FREQUENCY = 3
    CONSTANT = 4
    INTERPOLATED_PERIOD = 5
    INTERPOLATED_FREQUENCY = 6


@dataclass(frozen=True)
class Damping:
    """Active inputs only. Points are (period or frequency, ratio), overrides (mode, ratio)."""

    kind: DampingType
    constant: Optional[float] = None
    mass_coefficient: Optional[float] = None
    stiffness_coefficient: Optional[float] = None
    points: Tuple[Tuple[float, float], ...] = ()
    overrides: Tuple[Tuple[int, float], ...] = ()

    @property
    def axis_unit(self) -> Optional[str]:
        return {2: "s", 3: "Hz", 5: "s", 6: "Hz"}.get(self.kind)


def read_damping(reader, *, modal):
    """The inactive CSI getters can fail, even on valid cases."""
    overrides = ()
    kind = None
    if modal:
        (code,) = reader.values("GetDampType", codes(*DampingType))
        kind = DampingType(code)
        overrides = reader.rows(
            "GetDampOverrides", (lambda i: integer(i) and i > 0, ratio), lambda i, d: (i, d)
        )
        if kind == DampingType.CONSTANT:
            (constant,) = reader.values("GetDampConstant", ratio)
            return Damping(kind, constant=constant, overrides=overrides)
        if kind in (DampingType.INTERPOLATED_PERIOD, DampingType.INTERPOLATED_FREQUENCY):
            return Damping(kind, points=reader.interpolated(kind), overrides=overrides)
    key = "GetDampProportional"
    code, a, b, x1, x2, d1, d2 = reader.values(key, codes(1, 2, 3), *([valid_numbers] * 6))
    if kind is not None and code != kind:
        reader.inconsistent(key, "Damping type changed during read")
    kind = DampingType(code)
    if kind == DampingType.PROPORTIONAL:
        return Damping(kind, mass_coefficient=a, stiffness_coefficient=b, overrides=overrides)
    if x1 <= 0 or x2 <= 0 or not ratio(d1) or not ratio(d2):
        reader.inconsistent(key, "Invalid proportional damping inputs")
    return Damping(kind, points=((x1, d1), (x2, d2)), overrides=overrides)
