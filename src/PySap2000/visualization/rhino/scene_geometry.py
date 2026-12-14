"""Host-independent geometry and display rules shared by preview and import."""

from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256
import math

from ..scene import Scene3D
from ..shared_geometry import frame_profile_shapes


@dataclass(frozen=True)
class DisplayOptions:
    kinds: frozenset = frozenset({"point", "frame", "cable", "area", "restraint"})
    groups: frozenset = frozenset()
    sections: frozenset = frozenset()
    identities: frozenset = frozenset()
    color_by: str = "type"
    solid: bool = False
    labels: bool = False
    point_geometry: bool = True
    local_axes: bool = False
    symbol_size: float = 0.2  # metres, independent of scene and document units
    num_segments: int = 16
    strict: bool = False
    line_width: int = 2
    point_size: int = 4
    label_size: int = 12
    mesh_wires: bool = True
    label_identities: frozenset = frozenset()

    def __post_init__(self):
        for name in ("kinds", "groups", "sections", "identities", "label_identities"):
            object.__setattr__(self, name, frozenset(getattr(self, name)))
        for name in ("identities", "label_identities"):
            values = getattr(self, name)
            if any(not isinstance(v, tuple) or len(v) != 2 for v in values):
                raise ValueError(name + " must contain (kind, name) tuples")
        for name in ("line_width", "point_size", "label_size"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(name + " must be a positive integer")
        if not self.kinds <= {"point", "frame", "cable", "area", "restraint"}:
            raise ValueError("Unknown display object kind")
        if self.color_by not in {"type", "group", "section"}:
            raise ValueError("color_by must be type, group or section")
        if not math.isfinite(self.symbol_size) or self.symbol_size <= 0:
            raise ValueError("symbol_size must be positive and finite")
        if (
            isinstance(self.num_segments, bool)
            or not isinstance(self.num_segments, int)
            or self.num_segments < 4
        ):
            raise ValueError("num_segments must be an integer >= 4")


@dataclass(frozen=True)
class DisplayIssue:
    identity: tuple
    operation: str
    reason: str
    code: str = "display_error"
    severity: str = "warning"
    action: str = "none"


@dataclass(frozen=True)
class RenderItem:
    identity: tuple
    geometry: str
    points: tuple
    color: tuple
    group: str = ""
    section: str = ""
    component: str = ""
    text: str = ""
    axes: tuple = ()
    outer: tuple = ()
    inner: tuple = ()
    end_profile: tuple = ()
    category: str = ""


@dataclass(frozen=True)
class PreparedScene:
    source_id: str
    length_unit: str
    items: tuple
    issues: tuple
    options: DisplayOptions = DisplayOptions()


def length_unit(scene):
    value = scene.metadata.units
    unit = value.split("-")[-2] if "-" in value else value
    if unit not in {"m", "mm", "cm", "in", "ft"}:
        raise ValueError("Unsupported scene length unit: " + str(value))
    return unit


def _add(a, b, scale=1.0):
    return tuple(x + scale * y for x, y in zip(a, b))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _unit(a):
    length = math.sqrt(_dot(a, a))
    if length < 1e-12:
        raise ValueError("Degenerate direction or zero-length element")
    return tuple(v / length for v in a)


def frame_axes(start, end, angle=0.0):
    """SAP default: local 2 lies in the vertical plane, upwards; vertical members use +X."""
    x = _unit(tuple(b - a for a, b in zip(start, end)))
    up = (0.0, 0.0, 1.0) if abs(x[2]) < 1.0 - 1e-8 else (1.0, 0.0, 0.0)
    y = _unit(_add(up, x, -_dot(up, x)))
    z = _unit(_cross(x, y))
    radians = math.radians(angle)
    rotated_y = _add(tuple(v * math.cos(radians) for v in y), z, math.sin(radians))
    return x, rotated_y, _cross(x, rotated_y)


def _color(kind, group, section, options):
    if options.color_by == "type":
        return {
            "point": (80, 80, 80),
            "frame": (50, 100, 220),
            "cable": (180, 130, 40),
            "area": (110, 170, 225),
            "restraint": (30, 160, 90),
        }[kind]
    return _name_color(group if options.color_by == "group" else section)


def _name_color(name):
    digest = sha256(name.encode("utf-8")).digest()
    return tuple(50 + c % 160 for c in digest[:3])


def _validate_section(section_type, params):
    kind = section_type.upper()
    aliases = {
        "CIRCULAR": "CIRCLE",
        "RECTANGULAR": "RECT",
        "TUBE": "PIPE",
        "RECTANGULAR_TUBE": "BOX",
        "I_SECTION": "I",
        "ISECTION": "I",
        "C": "CHANNEL",
        "T": "TEE",
        "T_SECTION": "TEE",
        "L": "ANGLE",
        "DBLANGLE": "DOUBLE_ANGLE",
        "2L": "DOUBLE_ANGLE",
    }
    kind = aliases.get(kind, kind)
    fields = {
        "CIRCLE": ("diameter|outer_diameter",),
        "RECT": ("width", "height"),
        "I": (
            "height",
            "top_width|width",
            "bottom_width|width",
            "web_thickness",
            "flange_thickness",
        ),
        "PIPE": ("outer_diameter", "wall_thickness"),
        "BOX": ("height", "width", "flange_thickness", "web_thickness"),
        "CHANNEL": ("height", "width", "flange_thickness", "web_thickness"),
        "TEE": ("height", "width", "flange_thickness", "web_thickness"),
        "ANGLE": ("height", "width", "flange_thickness", "web_thickness"),
        "DOUBLE_ANGLE": ("height", "width", "flange_thickness", "web_thickness"),
    }
    if kind == "SD":
        if not params.get("shapes"):
            raise ValueError("Section Designer shapes unavailable")
        for shape in params["shapes"]:
            if len(shape.get("points", ())) < 3:
                raise ValueError("Invalid Section Designer boundary")
        return
    if kind == "NONPRISMATIC":
        for name in ("start_section", "end_section"):
            section = params.get(name, {})
            _validate_section(section.get("type", ""), section.get("params", {}))
        if len(params.get("segments", ())) > 1:
            raise ValueError(
                "Multiple nonprismatic segments require a dedicated geometry representation"
            )
        return
    if kind not in fields:
        raise ValueError("Unsupported section type: " + str(section_type))
    for field in fields[kind]:
        value = next(
            (
                params.get(key)
                for key in field.split("|")
                if params.get(key) is not None
            ),
            None,
        )
        if (
            value is None
            or isinstance(value, bool)
            or not math.isfinite(float(value))
            or float(value) <= 0
        ):
            raise ValueError("Missing or invalid section dimension: " + field)
    if kind == "PIPE" and float(params["wall_thickness"]) * 2 >= float(
        params["outer_diameter"]
    ):
        raise ValueError("Pipe wall thickness must be less than its radius")
    if kind == "BOX" and (
        float(params["web_thickness"]) * 2 >= float(params["width"])
        or float(params["flange_thickness"]) * 2 >= float(params["height"])
    ):
        raise ValueError("Box wall thickness leaves no inner opening")


def prepare_scene(scene, options=None, *, source_id=None, progress=None):
    if not isinstance(scene, Scene3D):
        raise TypeError("Expected Scene3D")
    from PySap2000.utils.progress import progress_reporter
    reporter = progress_reporter(progress)
    options = options or DisplayOptions()
    unit = length_unit(scene)
    to_metres = {"m": 1.0, "mm": 0.001, "cm": 0.01, "in": 0.0254, "ft": 0.3048}[unit]
    size = options.symbol_size / to_metres
    source_id = str(
        source_id or scene.metadata.model_id or "scene:{}".format(id(scene))
    )
    nodes = {n.name: n for n in scene.nodes}
    items = []
    source_issues = getattr(scene.metadata, "issues", ())
    issues = [
        DisplayIssue(
            (i.kind, i.name),
            "extract",
            i.reason,
            "source_read_failed",
            "error",
            "source_incomplete",
        )
        for i in source_issues
    ]
    connected = set()
    extraction_failures = {i.identity for i in issues}
    section_failures = {
        (i.object_kind, i.name) for i in source_issues if i.kind == "section"
    }
    profile_cache = {}

    def wants_label(identity):
        return options.labels and (
            not options.label_identities or identity in options.label_identities
        )

    def accepted(kind, name, groups, section=""):
        return (
            kind in options.kinds
            and (not options.groups or bool(set(groups) & options.groups))
            and (not options.sections or section in options.sections)
            and (not options.identities or (kind, name) in options.identities)
        )

    def append(identity, geometry, points, group="", section="", **kw):
        item = RenderItem(
            identity,
            geometry,
            tuple(points),
            _color(identity[0], group, section, options),
            group,
            section,
            **kw,
        )
        items.append(item)
        return item

    for frame in reporter.items("Preparing member geometry", scene.frames):
        identity = frame.object_identity
        if not accepted(*identity, frame.groups, frame.section_name):
            continue
        start, end = nodes[frame.start_node].xyz, nodes[frame.end_node].xyz
        connected.update((frame.start_node, frame.end_node))
        try:
            axes = frame.local_axes or frame_axes(start, end, frame.local_axis_angle)
            _unit(tuple(b - a for a, b in zip(start, end)))
            if options.solid:
                if (frame.object_kind, frame.section_name) in section_failures or (
                    "",
                    frame.section_name,
                ) in section_failures:
                    raise ValueError(
                        "Section property read failed; solid geometry unavailable"
                    )
                definition = scene.section_for_frame(frame)
                if (
                    not (definition and definition.section_type)
                    and not frame.section_type
                ):
                    raise ValueError("Section geometry unavailable")
                if frame.local_axes is None and identity in extraction_failures:
                    raise ValueError("Frame local coordinate directions unavailable")
                _validate_section(
                    definition.section_type if definition else frame.section_type,
                    definition.parameters if definition else frame.section_parameters,
                )
                unrotated = replace(frame, local_axis_angle=0.0)
                profile_key = (
                    frame.object_kind,
                    frame.section_name,
                    repr(
                        definition.parameters
                        if definition
                        else frame.section_parameters
                    ),
                    frame.section_type,
                )
                if profile_key not in profile_cache:
                    profile_cache[profile_key] = frame_profile_shapes(
                        unrotated, definition, options.num_segments
                    )
                shapes = profile_cache[profile_key]
                for shape in shapes:
                    append(
                        identity,
                        "profile",
                        (start, end),
                        frame.group,
                        frame.section_name,
                        axes=axes,
                        outer=tuple(shape.get("outer", shape.get("start", ()))),
                        inner=tuple(shape.get("inner") or ()),
                        end_profile=tuple(shape.get("end", ())),
                    )
            else:
                append(
                    identity, "polyline", (start, end), frame.group, frame.section_name
                )
            if options.local_axes and identity not in extraction_failures:
                center = tuple((a + b) / 2 for a, b in zip(start, end))
                for i, axis in enumerate(axes):
                    item = append(
                        identity,
                        "polyline",
                        (center, _add(center, axis, size)),
                        frame.group,
                        frame.section_name,
                        component="axis" + str(i + 1),
                    )
                    items[-1] = replace(
                        item, color=((220, 60, 60), (60, 180, 60), (60, 90, 220))[i]
                    )
            if wants_label(identity):
                append(
                    identity,
                    "text",
                    (tuple((a + b) / 2 for a, b in zip(start, end)),),
                    frame.group,
                    frame.section_name,
                    text=frame.name,
                )
        except Exception as exc:
            if options.strict:
                raise
            issues.append(
                DisplayIssue(
                    identity,
                    "prepare",
                    str(exc),
                    "geometry_unavailable",
                    "warning",
                    "axis_fallback",
                )
            )
            append(identity, "polyline", (start, end), frame.group, frame.section_name)

    for area in (reporter.items("Preparing area geometry", scene.areas) if "area" in options.kinds else scene.areas):
        if not accepted("area", area.name, area.groups, area.section_name):
            continue
        connected.update(area.points)
        points = tuple(nodes[name].xyz for name in area.points)
        append(
            ("area", area.name),
            "surface" if options.solid else "polyline",
            points if options.solid else points + (points[0],),
            area.group,
            area.section_name,
        )
        if wants_label(("area", area.name)):
            center = tuple(sum(p[i] for p in points) / len(points) for i in range(3))
            append(
                ("area", area.name),
                "text",
                (center,),
                area.group,
                area.section_name,
                text=area.name,
            )

    visible_nodes = set()
    for node in (reporter.items("Preparing point geometry", scene.nodes) if "point" in options.kinds else scene.nodes):
        if "point" not in options.kinds:
            continue
        direct = accepted("point", node.name, node.groups)
        if not direct and node.name not in connected:
            continue
        visible_nodes.add(node.name)
        if options.point_geometry:
            append(
                ("point", node.name), "point", (node.xyz,), next(iter(node.groups), "")
            )
        if wants_label(("point", node.name)):
            append(("point", node.name), "text", (node.xyz,), text=node.name)

    for restraint in (reporter.items("Preparing restraint geometry", scene.restraints) if "restraint" in options.kinds else scene.restraints):
        if "restraint" not in options.kinds:
            continue
        node = nodes[restraint.node]
        if options.groups or options.sections or options.identities:
            if (
                restraint.node not in connected
                and restraint.node not in visible_nodes
                and not accepted("restraint", restraint.node, node.groups)
            ):
                continue
        if restraint.local_axes is None:
            if options.strict:
                raise ValueError(
                    "Node local coordinate directions unavailable: " + restraint.node
                )
            issues.append(
                DisplayIssue(
                    ("restraint", restraint.node),
                    "prepare",
                    "Node local coordinate directions unavailable",
                    "orientation_unavailable",
                    "warning",
                    "skipped",
                )
            )
            continue
        for index, component in enumerate(("ux", "uy", "uz", "rx", "ry", "rz")):
            if not getattr(restraint, component):
                continue
            axis = restraint.local_axes[index % 3]
            if index < 3:
                endpoint = _add(node.xyz, axis, size)
                cap = restraint.local_axes[(index + 1) % 3]
                points = (
                    node.xyz,
                    endpoint,
                    _add(endpoint, cap, size * 0.2),
                    _add(endpoint, cap, -size * 0.2),
                )
            else:
                u = restraint.local_axes[(index + 1) % 3]
                v = restraint.local_axes[(index + 2) % 3]
                points = tuple(
                    _add(
                        _add(node.xyz, u, size * 0.55 * math.cos(t)),
                        v,
                        size * 0.55 * math.sin(t),
                    )
                    for t in (i * math.pi * 1.7 / 16 for i in range(17))
                )
            item = append(
                ("restraint", restraint.node), "polyline", points, component=component
            )
            items[-1] = replace(
                item, color=((220, 60, 60), (60, 180, 60), (60, 90, 220))[index % 3]
            )
    return PreparedScene(source_id, unit, tuple(items), tuple(issues), options)
