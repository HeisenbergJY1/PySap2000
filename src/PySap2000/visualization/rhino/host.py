"""RhinoCommon adapter; this module imports the Rhino runtime only on use."""

from collections import defaultdict
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from time import perf_counter

from PySap2000.logger import get_logger
from .scene_geometry import DisplayIssue

_log = get_logger("visualization.rhino")

_OWNER = "PySap2000.Scene/1"


def active_document(document=None):
    try:
        import Rhino
    except ImportError as exc:
        raise RuntimeError("Run Rhino visualization inside Rhino Python 3.9") from exc
    document = document if document is not None else Rhino.RhinoDoc.ActiveDoc
    if document is None or not document.IsAvailable:
        raise RuntimeError("No Rhino document is available")
    if Rhino.RhinoApp.InvokeRequired:
        raise RuntimeError(
            "Rhino display and document operations must run on the Rhino UI thread"
        )
    return document


def _scale(prepared, document):
    import Rhino

    source = {
        "m": Rhino.UnitSystem.Meters,
        "mm": Rhino.UnitSystem.Millimeters,
        "cm": Rhino.UnitSystem.Centimeters,
        "in": Rhino.UnitSystem.Inches,
        "ft": Rhino.UnitSystem.Feet,
    }[prepared.length_unit]
    target = document.ModelUnitSystem
    # Rhino's embedded CPython renames the enum member whose name is a keyword.
    if target.ToString() in {"None", "Unset"}:
        raise ValueError(
            "Set the Rhino document length units before displaying a scene"
        )
    return Rhino.RhinoMath.UnitScale(source, target)


def _point(values, scale):
    from Rhino.Geometry import Point3d

    return Point3d(*(v * scale for v in values))


def _polyline(points, scale):
    from Rhino.Geometry import Polyline

    polyline = Polyline(len(points))
    for point in points:
        polyline.Add(_point(point, scale))
    return polyline


def _curve(points, scale):
    return _polyline(points, scale).ToPolylineCurve()


def _geometry(item, scale, tolerance):
    import Rhino.Geometry as G

    if item.geometry == "point":
        return G.Point(_point(item.points[0], scale))
    if item.geometry == "text":
        dot = G.TextDot(item.text, _point(item.points[0], scale))
        return dot
    if item.geometry == "polyline":
        return _curve(item.points, scale)
    if item.geometry == "surface":
        curve = _curve(item.points + (item.points[0],), scale)
        try:
            surfaces = G.Brep.CreatePlanarBreps(curve, tolerance)
            if surfaces and len(surfaces) == 1:
                return surfaces[0]
            for surface in surfaces or ():
                surface.Dispose()
            mesh = G.Mesh.CreateFromClosedPolyline(
                _polyline(item.points + (item.points[0],), scale)
            )
            if mesh is None or not mesh.IsValid:
                if mesh is not None:
                    mesh.Dispose()
                raise ValueError("Cannot create area from boundary")
            return mesh
        finally:
            curve.Dispose()
    if item.geometry != "profile":
        raise ValueError("Unknown geometry: " + item.geometry)
    start, end = item.points
    length = sum((b - a) ** 2 for a, b in zip(start, end)) ** 0.5 * scale
    if not item.outer:
        raise ValueError("Section profile is empty")
    profile = _curve(
        tuple((y, z, 0.0) for y, z in item.outer + (item.outer[0],)), scale
    )
    try:
        if item.end_profile:
            if item.inner:
                raise ValueError("Hollow nonprismatic sections are not supported")
            curves = []
            for origin, points in ((start, item.outer), (end, item.end_profile)):
                yaxis = tuple(-v for v in item.axes[2])
                zaxis = item.axes[1]
                world = [
                    tuple(
                        origin[i] + p[0] * yaxis[i] + p[1] * zaxis[i] for i in range(3)
                    )
                    for p in points
                ]
                curves.append(_curve(tuple(world) + (world[0],), scale))
            try:
                from System import Array

                breps = G.Brep.CreateFromLoft(
                    Array[G.Curve](curves),
                    G.Point3d.Unset,
                    G.Point3d.Unset,
                    G.LoftType.Straight,
                    False,
                )
                if not breps or len(breps) != 1:
                    raise ValueError("Nonprismatic loft failed")
                solid = breps[0].CapPlanarHoles(tolerance)
                breps[0].Dispose()
                if solid is None or not solid.IsSolid:
                    raise ValueError("Nonprismatic loft could not be capped")
                return solid
            finally:
                for curve in curves:
                    curve.Dispose()
        from Rhino.Collections import CurveList

        curves = CurveList()
        curves.Add(profile)
        inner = None
        faces = []
        path = None
        try:
            if item.inner:
                inner = _curve(
                    tuple((y, z, 0.0) for y, z in item.inner + (item.inner[0],)),
                    scale,
                )
                curves.Add(inner)
            faces = G.Brep.CreatePlanarBreps(curves, tolerance) or []
            if len(faces) != 1:
                raise ValueError("Section boundary did not produce one planar region")
            path = G.LineCurve(G.Point3d.Origin, G.Point3d(0, 0, length))
            solid = faces[0].Faces[0].CreateExtrusion(path, True)
            if solid is None or not solid.IsValid or not solid.IsSolid:
                if solid is not None:
                    solid.Dispose()
                raise ValueError(
                    "Section extrusion did not produce a valid closed solid"
                )
            plane = G.Plane(
                _point(start, scale),
                G.Vector3d(*(-v for v in item.axes[2])),
                G.Vector3d(*item.axes[1]),
            )
            if not solid.Transform(G.Transform.PlaneToPlane(G.Plane.WorldXY, plane)):
                solid.Dispose()
                raise ValueError("Section orientation failed")
            return solid
        finally:
            for face in faces:
                face.Dispose()
            if inner is not None:
                inner.Dispose()
            if path is not None:
                path.Dispose()
    finally:
        profile.Dispose()


def _object_name(item, organize_by_geometry):
    if organize_by_geometry and item.identity[0] == "point":
        prefix = "SAP_NODE_" if item.geometry == "text" else "SAP_NODE_POINT_"
        return prefix + item.identity[1]
    return item.identity[1]


def _placement_parts(item, layer_name, *, organize_by_group=True, organize_by_type=True,
                     organize_by_geometry=False, organize_by_section=False):
    if not layer_name or any(not part for part in layer_name.split("::")):
        raise ValueError("A valid root layer name is required")
    parts = [layer_name]
    if item.category:
        parts.append(item.category.replace("%", "%25").replace("::", "%3A%3A"))
    if organize_by_group and item.group:
        parts.append(item.group.replace("::", "_"))
    if organize_by_type:
        parts.append(item.identity[0].title())
    if organize_by_geometry:
        names = {"text": "Labels", "point": "Points"}
        parts.append(names.get(item.geometry, item.geometry.title()))
    if organize_by_section and item.section:
        parts.append(item.section.replace("::", "_"))
    return tuple(parts)


def placement_signature(item, scale, tolerance, layer_name, **routing):
    geometry = (1, item.geometry, item.points, item.axes, item.outer,
                item.inner, item.end_profile, item.text, scale, tolerance)
    attributes = (_placement_parts(item, layer_name, **routing), item.color,
                  item.group, item.section, _object_name(item, routing.get("organize_by_geometry", False)))
    return (item.component, item.category, item.geometry,
            sha256(repr(geometry).encode("utf8")).hexdigest(),
            sha256(repr(attributes).encode("utf8")).hexdigest())


class RhinoDocumentHost:
    def __init__(self, document=None):
        self.document = active_document(document)
        self.document_id = int(self.document.RuntimeSerialNumber)
        self.layers = set()
        self.geometry_builds = 0
        self._geometry_batch = None
        self._redraw_state = None

    def begin_edit(self):
        self._redraw_state = self.document.Views.RedrawEnabled
        token = self.document.BeginUndoRecord("Import SAP2000 scene")
        self.document.Views.RedrawEnabled = False
        return token

    def end_edit(self, token):
        try:
            if token:
                self.document.EndUndoRecord(token)
        finally:
            self.document.Views.RedrawEnabled = self._redraw_state
            self.document.Views.Redraw()

    def _layer(self, path, color):
        import Rhino
        import System.Drawing as Drawing
        import System

        parent = System.Guid.Empty
        current = []
        for part in path.split("::"):
            current.append(part)
            full = "::".join(current)
            index = self.document.Layers.FindByFullPath(full, -1)
            if index < 0:
                layer = Rhino.DocObjects.Layer()
                layer.Name = part
                layer.ParentLayerId = parent
                layer.Color = Drawing.Color.FromArgb(*color)
                index = self.document.Layers.Add(layer)
                if index < 0:
                    raise RuntimeError("Cannot create Rhino layer: " + full)
            parent = self.document.Layers[index].Id
            self.layers.add(full)
        return index

    def owned_objects(self, source_id, layer_name, *, include_children=False, signatures=False):
        import Rhino

        query = Rhino.DocObjects.ObjectEnumeratorSettings()
        query.HiddenObjects = True
        query.LockedObjects = True
        query.ReferenceObjects = False
        result = {}
        for obj in self.document.Objects.GetObjectList(query):
            a = obj.Attributes
            root = a.GetUserString("PySap2000.Root") or ""
            if (
                a.GetUserString("PySap2000.Owner") == _OWNER
                and (
                    source_id is None
                    or a.GetUserString("PySap2000.Source") == source_id
                )
                and (
                    root == layer_name
                    or (include_children and root.startswith(layer_name + "::"))
                )
            ):
                result[obj.Id] = (
                    source_id,
                    (
                        a.GetUserString("PySap2000.Kind"),
                        a.GetUserString("PySap2000.Name"),
                    ),
                    layer_name,
                )
                if signatures:
                    result[obj.Id] += (tuple(a.GetUserString("PySap2000." + key) or "" for key in (
                        "Component", "Category", "GeometryKind", "GeometrySignature", "AttributeSignature",
                    )),)
        return result

    @contextmanager
    def geometry_batch(self):
        """Reuse geometry for one member across its placements."""
        self._geometry_batch = {}
        try:
            yield
        finally:
            for geometry in self._geometry_batch.values():
                geometry.Dispose()
            self._geometry_batch = None

    def _dimensions(self, prepared):
        return _scale(prepared, self.document), self.document.ModelAbsoluteTolerance

    def signature(self, item, prepared, layer_name, **routing):
        return placement_signature(item, *self._dimensions(prepared), layer_name, **routing)

    def _attributes(self, attributes, item, prepared, layer_name, signature, routing):
        import Rhino
        import System.Drawing as Drawing

        attributes.Name = _object_name(item, routing.get("organize_by_geometry", False))
        attributes.LayerIndex = self._layer("::".join(_placement_parts(item, layer_name, **routing)), item.color)
        attributes.ObjectColor = Drawing.Color.FromArgb(*item.color)
        attributes.ColorSource = Rhino.DocObjects.ObjectColorSource.ColorFromObject
        for key, value in {
            "Owner": _OWNER,
            "Source": prepared.source_id,
            "Root": layer_name,
            "Kind": item.identity[0],
            "Name": item.identity[1],
            "Component": signature[0],
            "Category": signature[1],
            "GeometryKind": signature[2],
            "GeometrySignature": signature[3],
            "AttributeSignature": signature[4],
            "Section": item.section,
            "Group": item.group,
        }.items():
            attributes.SetUserString("PySap2000." + key, str(value))

    def add(self, item, prepared, layer_name, **routing):
        import Rhino
        import System

        scale, tolerance = self._dimensions(prepared)
        signature = placement_signature(item, scale, tolerance, layer_name, **routing)
        attributes = Rhino.DocObjects.ObjectAttributes()
        geometry = None
        try:
            self._attributes(attributes, item, prepared, layer_name, signature, routing)
            batch = self._geometry_batch
            key = signature[3]
            geometry = batch.get(key) if batch is not None else None
            if geometry is None:
                self.geometry_builds += 1
                geometry = _geometry(item, scale, tolerance)
                if batch is not None:
                    batch[key] = geometry
            guid = self.document.Objects.Add(geometry, attributes)
            if guid == System.Guid.Empty:
                raise RuntimeError("Rhino document rejected geometry")
            return guid
        finally:
            if geometry is not None and self._geometry_batch is None:
                geometry.Dispose()
            attributes.Dispose()

    def update_attributes(self, guid, item, prepared, layer_name, **routing):
        obj = self.document.Objects.FindId(guid)
        if obj is None:
            raise RuntimeError("Cannot find imported Rhino object: " + str(guid))
        attributes = obj.Attributes.Duplicate()
        try:
            signature = self.signature(item, prepared, layer_name, **routing)
            self._attributes(attributes, item, prepared, layer_name, signature, routing)
            if not self.document.Objects.ModifyAttributes(guid, attributes, True):
                raise RuntimeError("Rhino rejected updated attributes: " + str(guid))
        finally:
            attributes.Dispose()

    def delete(self, guids):
        for guid in guids:
            if not self.document.Objects.Delete(guid, True):
                raise RuntimeError(
                    "Could not delete imported Rhino object: " + str(guid)
                )

    def zoom_extents(self):
        for view in self.document.Views:
            view.ActiveViewport.ZoomExtents()
        self.document.Views.Redraw()


_conduit_type = None


def _get_conduit_type():
    global _conduit_type
    if _conduit_type is not None:
        return _conduit_type
    import Rhino

    class Conduit(Rhino.Display.DisplayConduit):
        __namespace__ = "PySap2000.RhinoDisplay"

        def __init__(self, owner):
            super().__init__()
            self._owner = owner

        def _matches(self, e):
            return (
                e.RhinoDoc is not None
                and int(e.RhinoDoc.RuntimeSerialNumber) == self._owner.document_id
            )

        def CalculateBoundingBox(self, e):
            if self._matches(e):
                e.IncludeBoundingBox(self._owner._bounding_box)

        def CalculateBoundingBoxZoomExtents(self, e):
            self.CalculateBoundingBox(e)

        def PostDrawObjects(self, e):
            if not self._matches(e):
                return
            import System.Drawing as Drawing

            options = self._owner._prepared.options
            for item, geometry, mesh in self._owner._compiled:
                color = (
                    Drawing.Color.Gold
                    if item.identity in self._owner._highlighted
                    else Drawing.Color.FromArgb(*item.color)
                )
                if item.geometry == "point":
                    e.Display.DrawPoint(
                        geometry.Location,
                        Rhino.Display.PointStyle.RoundSimple,
                        options.point_size,
                        color,
                    )
                elif item.geometry == "text":
                    e.Display.DrawDot(geometry, color, Drawing.Color.White, color)
                elif mesh is not None:
                    material = self._owner._materials[(color.R, color.G, color.B)]
                    e.Display.DrawMeshShaded(mesh, material)
                    if options.mesh_wires:
                        e.Display.DrawMeshWires(mesh, color)
                else:
                    e.Display.DrawCurve(geometry, color, options.line_width)

    _conduit_type = Conduit
    return Conduit


class RhinoDisplayHost:
    def __init__(self, document=None):
        self.document = active_document(document)
        import Rhino

        self.document_id = int(self.document.RuntimeSerialNumber)
        self._prepared = None
        self._compiled = []
        self._cache = {}
        self.issues = ()
        self.stats = {}
        self._tolerance = None
        self._scale = None
        self._materials = {}
        self._bounding_box = Rhino.Geometry.BoundingBox.Empty
        self._close_callback = None
        self._closed = False
        self._conduit = _get_conduit_type()(self)
        Rhino.RhinoDoc.CloseDocument += self._document_closed
        Rhino.RhinoApp.Idle += self._idle

    @property
    def rendered_items(self):
        return tuple(item for item, _, _ in self._compiled)

    def _idle(self, sender, e):
        if not self.document.IsAvailable:
            if self._close_callback:
                self._close_callback()
            else:
                self.close()

    def _document_closed(self, sender, e):
        if int(e.Document.RuntimeSerialNumber) == self.document_id:
            if self._close_callback:
                self._close_callback()
            else:
                self.close()

    def on_close(self, callback):
        self._close_callback = callback

    @staticmethod
    def _key(item, source_id, scale, tolerance, label_size):
        return (
            source_id,
            item.identity,
            item.component,
            item.geometry,
            item.points,
            item.axes,
            item.outer,
            item.inner,
            item.end_profile,
            item.text,
            scale,
            tolerance,
            label_size if item.geometry == "text" else None,
        )

    @staticmethod
    def _build(item, scale, tolerance, label_size):
        import Rhino

        geometry = _geometry(item, scale, tolerance)
        mesh = None
        try:
            if item.geometry == "text":
                geometry.FontHeight = label_size
            if isinstance(geometry, Rhino.Geometry.Brep):
                mesh = Rhino.Geometry.Mesh()
                for part in (
                    Rhino.Geometry.Mesh.CreateFromBrep(
                        geometry, Rhino.Geometry.MeshingParameters.FastRenderMesh
                    )
                    or ()
                ):
                    try:
                        mesh.Append(part)
                    finally:
                        part.Dispose()
                if mesh.Vertices.Count == 0:
                    raise ValueError("Rhino could not mesh the solid for preview")
            elif isinstance(geometry, Rhino.Geometry.Mesh):
                mesh = geometry
            return item, geometry, mesh
        except Exception:
            RhinoDisplayHost._dispose([(item, geometry, mesh)])
            raise

    def present(self, prepared, highlighted, visible):
        import Rhino
        import System.Drawing as Drawing

        active_document(self.document)
        started = perf_counter()
        scale = _scale(prepared, self.document)
        tolerance = self.document.ModelAbsoluteTolerance
        if (
            prepared is not self._prepared
            or scale != self._scale
            or tolerance != self._tolerance
        ):
            compiled, issues = [], []
            created, cache, materials, new_materials = {}, {}, {}, {}
            options = prepared.options
            groups = defaultdict(list)
            for item in prepared.items:
                groups[item.identity].append(item)
            previous = defaultdict(list)
            if (
                self._prepared is not None
                and self._prepared.source_id == prepared.source_id
            ):
                for item, geometry, mesh in self._compiled:
                    previous[item.identity].append((item, geometry, mesh))

            def obtain(item):
                key = self._key(
                    item, prepared.source_id, scale, tolerance, options.label_size
                )
                entry = self._cache.get(key) or created.get(key)
                if entry is None:
                    entry = self._build(item, scale, tolerance, options.label_size)
                    created[key] = entry
                return key, (item, entry[1], entry[2])

            def accept(entries):
                for key, entry in entries:
                    compiled.append(entry)
                    cache[key] = entry

            try:
                for identity, items in groups.items():
                    try:
                        entries = [obtain(item) for item in items]
                    except Exception as exc:
                        if options.strict:
                            raise
                        body = next(
                            (i for i in items if i.geometry in {"profile", "surface"}),
                            None,
                        )
                        entries = []
                        action = "skipped"
                        if body is not None:
                            points = (
                                body.points + (body.points[0],)
                                if body.geometry == "surface"
                                else body.points
                            )
                            fallback = replace(
                                body,
                                geometry="polyline",
                                points=points,
                                outer=(),
                                inner=(),
                                end_profile=(),
                                axes=(),
                            )
                            try:
                                entries = [obtain(fallback)]
                                action = (
                                    "boundary_fallback"
                                    if body.geometry == "surface"
                                    else "axis_fallback"
                                )
                            except Exception as fallback_error:
                                exc = RuntimeError(
                                    str(exc)
                                    + "; fallback failed: "
                                    + str(fallback_error)
                                )
                        if (
                            not entries
                            and scale == self._scale
                            and previous.get(identity)
                        ):
                            entries = [
                                (
                                    self._key(
                                        old[0],
                                        prepared.source_id,
                                        scale,
                                        self._tolerance,
                                        self._prepared.options.label_size,
                                    ),
                                    old,
                                )
                                for old in previous[identity]
                            ]
                            action = "retained_previous"
                        issues.append(
                            DisplayIssue(
                                identity,
                                "compile",
                                str(exc),
                                "geometry_compile_failed",
                                "warning",
                                action,
                            )
                        )
                    accept(entries)
                bounding_box = Rhino.Geometry.BoundingBox.Empty
                for _, geometry, _ in compiled:
                    bounding_box.Union(geometry.GetBoundingBox(True))
                colors = {item.color for item, _, _ in compiled} | {(255, 215, 0)}
                for color in colors:
                    if color in self._materials:
                        materials[color] = self._materials[color]
                    else:
                        material = Rhino.Display.DisplayMaterial(
                            Drawing.Color.FromArgb(*color)
                        )
                        materials[color] = new_materials[color] = material
            except Exception:
                self._dispose(created.values())
                for material in new_materials.values():
                    material.Dispose()
                raise
            discarded = [
                entry for key, entry in self._cache.items() if key not in cache
            ]
            discarded.extend(
                entry for key, entry in created.items() if key not in cache
            )
            self._dispose(discarded)
            for color, material in self._materials.items():
                if color not in materials:
                    material.Dispose()
            self.stats = dict(
                compiled_count=len(compiled),
                built_count=len(created),
                reused_count=sum(key in self._cache for key in cache),
                degraded_count=len(issues) + len(prepared.issues),
                compile_seconds=perf_counter() - started,
            )
            self._compiled, self._cache, self._materials = compiled, cache, materials
            self._bounding_box = bounding_box
            self._prepared, self._scale, self._tolerance = prepared, scale, tolerance
            self.issues = tuple(issues)
            _log.info(
                "Rhino preview compiled",
                extra=dict(
                    event="rhino_preview_compiled",
                    source_id=prepared.source_id,
                    **self.stats,
                ),
            )
            for issue in issues:
                _log.warning(
                    "Rhino preview fallback: %s",
                    issue.reason,
                    extra=dict(
                        event="rhino_preview_issue",
                        source_id=prepared.source_id,
                        object_kind=issue.identity[0],
                        object_name=issue.identity[1],
                        issue_code=issue.code,
                        action=issue.action,
                    ),
                )
        self._highlighted = highlighted
        self._conduit.Enabled = bool(visible and self._compiled)
        self.redraw()

    @staticmethod
    def _dispose(compiled):
        disposed = set()
        for _, geometry, mesh in compiled:
            for resource in (mesh, geometry):
                if resource is not None and id(resource) not in disposed:
                    disposed.add(id(resource))
                    resource.Dispose()

    def redraw(self):
        if self.document.IsAvailable:
            self.document.Views.Redraw()

    def close(self):
        if self._closed:
            return
        self._closed = True
        import Rhino

        self._conduit.Enabled = False
        Rhino.RhinoDoc.CloseDocument -= self._document_closed
        Rhino.RhinoApp.Idle -= self._idle
        self._dispose(self._compiled)
        self._compiled = []
        self._cache = {}
        for material in self._materials.values():
            material.Dispose()
        self._materials = {}
        self._close_callback = None
        self.redraw()
