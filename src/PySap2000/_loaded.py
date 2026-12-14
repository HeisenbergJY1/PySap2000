"""Field provenance for public SAP2000 object snapshots."""

from copy import copy
from dataclasses import fields, is_dataclass
from enum import Enum
from functools import wraps
from numbers import Integral, Real
from typing import Any, ClassVar, Dict, FrozenSet, Tuple


def _json_value(value):
    """Detach nested data and convert native enums and tuples to JSON values."""
    if value is None or type(value) in (str, int, float, bool):
        return value
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Real):
        return int(value) if isinstance(value, Integral) else float(value)
    if is_dataclass(value):
        return {f.name: _json_value(getattr(value, f.name)) for f in fields(value)
                if not f.name.startswith("_")}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


class LoadedFields:
    """Track fields populated by validated reads and successful calculations.

    Constructor arguments do not count as reads. A whole-object refresh replaces
    the field set. Individual property reads add to it for the same identity.
    """

    # Keep provenance out of dataclass constructors, equality, asdict and vars.
    __slots__ = ("_loaded",)
    _identity_field: ClassVar[str] = "no"
    _public_properties: ClassVar[Tuple[str, ...]] = ()

    @property
    def loaded_fields(self) -> FrozenSet[str]:
        """Public field names loaded for this object's current identifier."""
        snapshot = getattr(self, "_loaded", None)
        if snapshot is None or snapshot[0] != getattr(self, self._identity_field):
            return frozenset()
        return snapshot[1]

    def is_loaded(self, field: str) -> bool:
        """Return whether a read populated this field, even if its value is empty."""
        return field in self.loaded_fields

    def _mark_loaded(self, *names: str) -> None:
        key = self._identity_field
        self._loaded = (getattr(self, key), self.loaded_fields.union((key,), names))

    def _forget_loaded(self, *names: str) -> None:
        """Omit previously read fields invalidated by a related change."""
        self._loaded = (getattr(self, self._identity_field), self.loaded_fields.difference(names))

    def to_dict(self, loaded_only: bool = True) -> Dict[str, Any]:
        """Export current values as JSON data. Opt in to include unread defaults."""
        names = self.loaded_fields
        if not loaded_only:
            names = names.union(self._public_properties, (f.name for f in fields(self)))
        return {name: _json_value(getattr(self, name)) for name in sorted(names)
                if not name.startswith("_")}


def fresh_read(reader):
    """Stage a whole-object read so a failed refresh cannot mix two snapshots.

    Object readers replace field values, including containers, so a shallow
    copy preserves caller-supplied settings without copying nested geometry.
    """
    @wraps(reader)
    def refresh(self, *args, **kwargs):
        pending = copy(self)
        pending._loaded = None
        reader(pending, *args, **kwargs)
        vars(self).update(vars(pending))
        self._loaded = pending._loaded
        return self

    return refresh
