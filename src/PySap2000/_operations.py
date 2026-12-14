"""Checked, non-transactional object mutations. Preflight precedes every write."""
from dataclasses import asdict, dataclass
from typing import Literal, Optional

from ._mutation import invalidate_creation_names, invalidate_table_metadata
from ._names import normalize_names
from .com_helper import com_ret, execute_verified_write, native_return_code, valid_numbers
from .exceptions import COMError, ObjectError
from .utils.validation import validate_object_name


@dataclass(frozen=True)
class OperationResult:
    operation: str
    object_type: str
    name: str
    status: Literal["updated", "deleted", "renamed", "skipped", "partial", "failed", "unknown"]
    return_code: int
    actual_name: Optional[str] = None
    completed_steps: tuple[str, ...] = ()
    failed_step: Optional[str] = None
    verified: bool = False

    @property
    def success(self):
        return self.status in ("updated", "deleted", "renamed", "skipped")

    def to_dict(self):
        return dict(asdict(self), completed_steps=list(self.completed_steps),
                    success=self.success, retryable=False)


def _identity(obj):
    return validate_object_name(getattr(obj, "no", getattr(obj, "name", None)))


def _execute(model, obj, name, action, steps, *, verified, actual):
    """Keep the confirmed prefix. Never replay an interrupted or ambiguous step."""
    done = []
    kind = type(obj).__name__
    if not steps:
        return OperationResult(action, kind, name, "skipped", 0, actual, verified=True)
    invalidate_table_metadata(model)
    if action != "update":
        invalidate_creation_names(model)
    for step, write in steps:
        try:
            raw = write()
            if native_return_code(raw) is None:
                raise COMError("Invalid mutation response", details={"operation": step})
            code = com_ret(raw, context=step)
        except Exception as exc:
            details = getattr(exc, "details", {})
            code = details.get("native_return_code")
            status = "unknown"
            if code and not details.get("write_completed") and not details.get("side_effects_possible"):
                status = "partial" if done else "failed"
            outcome = OperationResult(action, kind, name, status, code or -1, None, tuple(done), step)
            exc.operation_result = outcome
            if hasattr(exc, "details"):
                details.update(operation_result=outcome.to_dict(), retryable=False)
                details.setdefault("completed_steps", list(done))
            raise
        if code:
            return OperationResult(action, kind, name, "partial" if done else "failed", code,
                                   None, tuple(done), step)
        done.append(step)
    return OperationResult(action, kind, name, action + "d", 0, actual, tuple(done), verified=verified)


def _material_steps(model, obj, fields):
    from .structure_core.material import Material, MaterialSymmetryType
    baseline = getattr(obj, "_material_baseline", {})
    if fields is None:
        if baseline:
            fields = [k for k in ("e", "u", "a", "w", "m") if k in baseline and getattr(obj, k) != baseline[k]]
            if not fields:
                current = Material.get_by_name(model, obj.name)
                if any(getattr(current, k) != value for k, value in baseline.items()):
                    raise ValueError("Material changed since it was read; refresh it or specify fields")
                return []
        else:
            fields = [k for k in ("e", "u", "a", "w", "m") if getattr(obj, k) != 0]
    keys = set(fields)
    if not keys or not keys <= {"e", "u", "a", "w", "m"} or {"w", "m"} <= keys:
        raise ValueError("Select e, u, a and at most one of w or m. Explicit fields allow zero values.")
    if not all(valid_numbers(getattr(obj, k)) for k in keys):
        raise ValueError("Material values must be finite")
    if any(getattr(obj, k) < 0 for k in keys & {"w", "m"}):
        raise ValueError("Material densities must be nonnegative")
    current = Material.get_by_name(model, obj.name)
    steps = []
    mechanical = keys & {"e", "u", "a"}
    if mechanical:
        iso = current.symmetry_type == MaterialSymmetryType.ISOTROPIC
        if not iso and (current.symmetry_type != MaterialSymmetryType.UNIAXIAL or "u" in keys):
            raise ValueError("Unsupported mechanical property for this material symmetry")
        e, u, a = (getattr(obj if k in keys else current, k) for k in ("e", "u", "a"))
        if e <= 0 or not -1 < u < .5:
            raise ValueError("Invalid elastic modulus or Poisson ratio")
        if any(getattr(obj, k) != getattr(current, k) for k in mechanical):
            if iso:
                steps.append(("SetMPIsotropic", lambda: obj.set_isotropic(model, e, u, a)))
            else:
                steps.append(("SetMPUniaxial", lambda: obj._set_uniaxial(model, e, a)))
    if "m" in keys and obj.m != current.m:
        steps.append(("SetWeightAndMass", lambda: obj.set_mass(model, obj.m)))
    if "w" in keys and obj.w != current.w:
        steps.append(("SetWeightAndMass", lambda: obj.set_weight(model, obj.w)))
    return steps


def update_result(model, obj, *, fields=None, verify=True):
    from .structure_core import Area, Cable, Frame, Link, Material
    from .frame.property import get_frame_assignment_name, set_frame_section
    from .area.property import get_area_property, set_area_property
    from .cable.property import get_cable_section, set_cable_section
    name = _identity(obj)
    keys = normalize_names(fields) if fields is not None else None
    if isinstance(obj, Material):
        steps = _material_steps(model, obj, keys)
        verify = True  # Material setters always verify before refreshing the object.
    elif isinstance(obj, Link):
        setters = {"property_name": obj.set_property, "fd_property_name": obj.set_property_fd,
                   "local_axis_angle": obj.set_local_axes}
        if keys is None:
            keys = [k for k in setters if getattr(obj, k) not in ("", None, 0.)]
        if not keys or not set(keys) <= setters.keys():
            raise ValueError("Select at least one supported link field")
        for k in keys:
            value = getattr(obj, k)
            if k == "local_axis_angle":
                if not valid_numbers(value):
                    raise ValueError("Invalid axis angle")
            elif k != "fd_property_name" or value is not None:
                validate_object_name(value)
        steps = [(k, lambda k=k: setters[k](model, getattr(obj, k))) for k in keys]
        verify = True
    elif isinstance(obj, (Frame, Area, Cable)):
        if keys not in (None, ["section"]):
            raise ValueError("Only section can be updated on this object")
        section = validate_object_name(obj.section)
        if isinstance(obj, Frame):
            setter, getter = set_frame_section, get_frame_assignment_name
        elif isinstance(obj, Area):
            setter, getter = set_area_property, get_area_property
        else:
            setter, getter = set_cable_section, get_cable_section

        def assign():
            if not verify:
                return setter(model, name, section)
            return execute_verified_write(
                lambda: setter(model, name, section), lambda: getter(model, name),
                operation=setter.__name__, verification_operation=getter.__name__,
                object_type=type(obj).__name__, object_name=name, expected=section)

        steps = [(setter.__name__, assign)]
    else:
        if fields is not None or verify or not hasattr(obj, "_update"):
            raise ObjectError("This type does not support the requested update or verification")
        steps = [("_update", lambda: obj._update(model))]
    result = _execute(model, obj, name, "update", steps, verified=verify, actual=name)
    if result.success and isinstance(obj, (Frame, Area, Cable)):
        obj._forget_loaded("section", "s_auto", "section_type", "section_type_name", "weight", "material")
        if isinstance(obj, Frame):
            obj.weight = None
        if result.verified:
            obj._mark_loaded("section")
    return result


def identity_result(model, obj, action, new_name=None, *, verify=True):
    name = _identity(obj)
    rename = action == "rename"
    if rename:
        new_name = validate_object_name(new_name)
    method = "change_name" if rename else "_delete"
    if not hasattr(obj, method):
        raise ObjectError(f"{type(obj).__name__} does not support {action}")

    def write():
        return obj.change_name(model, new_name) if rename else obj._delete(model)

    steps = [(method, write)]
    if verify:
        if not hasattr(obj, "get_name_list"):
            raise ObjectError("This type cannot verify identity changes")
        before = set(obj.get_name_list(model))
        if name not in before:
            if rename:
                raise ObjectError(f"Missing object {name}")
            steps = []
        elif rename and name == new_name:
            steps = []
        elif rename and new_name in before:
            raise ObjectError(f"Name {new_name} is already in use")
        else:
            expected = (before - {name}) | ({new_name} if rename else set())
            steps = [(method, lambda: execute_verified_write(
                write, lambda: sorted(obj.get_name_list(model)), operation=action,
                verification_operation="get_name_list", object_type=type(obj).__name__,
                object_name=name, expected=sorted(expected)))]
    result = _execute(model, obj, name, action, steps, verified=verify, actual=new_name)
    if result.success and hasattr(type(obj), "_forget_loaded") and not rename:
        obj._forget_loaded(*obj.loaded_fields)
    return result
