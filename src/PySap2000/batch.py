"""Structured outcomes for non-transactional batch object operations."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from typing import Literal


@dataclass(frozen=True)
class BatchItemResult:
    index: int
    object_type: str
    name: str
    status: Literal["created", "skipped", "failed"]
    return_code: int


@dataclass(frozen=True)
class BatchResult:
    items: tuple[BatchItemResult, ...] = ()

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
    def success(self) -> bool:
        return self.failed == 0

    @property
    def return_code(self) -> int:
        return next((item.return_code for item in self.items if item.status == "failed"), 0)

    def to_dict(self) -> dict:
        return {"attempted": self.attempted, "created": self.created,
                "skipped": self.skipped, "failed": self.failed,
                "success": self.success, "return_code": self.return_code,
                "items": [asdict(item) for item in self.items]}
