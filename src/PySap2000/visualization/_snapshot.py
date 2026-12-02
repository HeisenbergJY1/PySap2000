"""Compatible scene metadata carrying extraction diagnostics."""
from dataclasses import dataclass

from PySap2000.geometry._snapshot import ExtractionIssue
from .scene import SceneMetadata


@dataclass(frozen=True)
class SnapshotMetadata(SceneMetadata):
    issues: tuple[ExtractionIssue, ...] = ()

    @property
    def complete(self) -> bool:
        return not self.issues

    @property
    def skipped_objects(self) -> tuple[ExtractionIssue, ...]:
        return tuple(issue for issue in self.issues if issue.skipped)
