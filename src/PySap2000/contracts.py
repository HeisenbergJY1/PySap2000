"""Explicit effect declarations for hosts. Absence means unclassified, not safe."""

from dataclasses import dataclass
from typing import Callable, Optional, Tuple, TypeVar

_F = TypeVar("_F", bound=Callable)


@dataclass(frozen=True)
class OperationContract:
    """Effects on SAP2000. Calculations are possible enrichments, not required inputs."""

    read_only: bool
    calculations: Tuple[str, ...] = ()


def model_operation(*, read_only: bool, calculations: Tuple[str, ...] = ()) -> Callable[[_F], _F]:
    """Attach metadata without wrapping the callable or changing its signature."""

    def declare(function: _F) -> _F:
        setattr(function, "__pysap_contract__", OperationContract(read_only, calculations))
        return function

    return declare


def get_operation_contract(function: Callable) -> Optional[OperationContract]:
    """Return an explicit declaration, or None. This is not an authorization check."""
    contract = getattr(function, "__pysap_contract__", None)
    return contract if isinstance(contract, OperationContract) else None
