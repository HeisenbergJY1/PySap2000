"""Structured outcomes for non-transactional object creation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import IntEnum
from typing import Literal, Optional

from .contracts import model_operation


@model_operation(read_only=True)
def occupied_creation_names(model, kind: str) -> set[str]:
    """Read the current creation namespace, including cables and tendons for frames."""
    from ._creation import creation_names

    interfaces = {"point": ("PointObj",), "area": ("AreaObj",),
                  "frame": ("FrameObj", "CableObj", "TendonObj")}
    if kind not in interfaces:
        raise ValueError(f"Unsupported geometry kind: {kind}")
    # A verified Add can reuse this fresh snapshot in its own duplicate check.
    return {name for interface in interfaces[kind] for name in creation_names(model, interface, refresh=True)}


class CreateSkip(IntEnum):
    """A verified business decision; a plain COM -1 is never this marker."""

    ALREADY_EXISTS = -1


@dataclass(frozen=True)
class BatchItemResult:
    """One attempt. `return_code` is the wrapper status, not necessarily a COM code."""

    index: int
    object_type: str
    name: str
    status: Literal["created", "skipped", "failed"]
    return_code: int
    requested_name: Optional[str] = None
    actual_name: Optional[str] = None
    operation: Optional[str] = None
    native_return_code: Optional[int] = None
    message: str = ""
    completed_steps: tuple[str, ...] = ()
    verification_status: str = "not_requested"
    actual_points: tuple[str, ...] = ()
    connectivity_attempted: bool = False

    @property
    def success(self) -> bool:
        return self.status != "failed"

    @property
    def write_completed(self) -> bool:
        """At least one write confirmed, not necessarily the whole operation."""
        return self.status == "created" or bool(self.completed_steps)

    def to_dict(self) -> dict:
        return {
            **asdict(self),
            "success": self.success,
            "write_completed": self.write_completed,
            "completed_steps": list(self.completed_steps),
            "actual_points": list(self.actual_points),
        }


@dataclass(frozen=True)
class BatchResult:
    items: tuple[BatchItemResult, ...] = ()
    interrupted: bool = False

    @property
    def attempted(self) -> int:
        return len(self.items)

    @property
    def created(self) -> int:
        return sum(item.status == "created" for item in self.items)

    @property
    def skipped(self) -> int:
        return sum(item.status == "skipped" for item in self.items)

    @property
    def failed(self) -> int:
        return sum(item.status == "failed" for item in self.items)

    @property
    def failed_indices(self) -> tuple[int, ...]:
        return tuple(item.index for item in self.items if not item.success)

    @property
    def success(self) -> bool:
        return not self.interrupted and self.failed == 0

    @property
    def partial_success(self) -> bool:
        return not self.success and any(item.write_completed for item in self.items)

    @property
    def return_code(self) -> int:
        return next(
            (item.return_code for item in self.items if not item.success), -1 if self.interrupted else 0
        )

    def to_dict(self) -> dict:
        return {
            "attempted": self.attempted,
            "created": self.created,
            "skipped": self.skipped,
            "failed": self.failed,
            "success": self.success,
            "return_code": self.return_code,
            "partial_success": self.partial_success,
            "interrupted": self.interrupted,
            "failed_indices": list(self.failed_indices),
            "items": [item.to_dict() for item in self.items],
        }
