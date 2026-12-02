"""Real RhinoCommon geometry in owned headless documents, never the user's document."""

from dataclasses import replace
import os
import pytest

from PySap2000.visualization.scene import (
    Scene3D,
    SceneMetadata,
    SceneNode,
    SceneFrame,
    SceneArea,
    SceneRestraint,
)
from PySap2000.visualization.rhino.scene_geometry import DisplayOptions
from PySap2000.visualization.rhino.scene_builder import RhinoSceneBuilder
from PySap2000.visualization.rhino.display import preview_scene, clear_preview


@pytest.fixture(scope="module")
def rhino():
    inside = pytest.importorskip("rhinoinside")
    path = os.environ.get("RHINO_SYSTEM_DIR", 8)
    inside.load(path)
    import Rhino

    print("Rhino runtime:", Rhino.RhinoApp.Version)
    return Rhino


@pytest.fixture
def document(rhino):
    doc = rhino.RhinoDoc.CreateHeadless(None)
    doc.ModelUnitSystem = rhino.UnitSystem.Millimeters
    doc.ModelAbsoluteTolerance = 0.001
    yield doc
    doc.Dispose()


def model(section_type="Rect", parameters=None):
    return Scene3D(
        metadata=SceneMetadata(model_id="runtime-model"),
        nodes=(
            SceneNode("1", 0, 0, 0),
            SceneNode("2", 2, 0, 0),
            SceneNode("3", 2, 1, 0),
        ),
        frames=(
            SceneFrame(
                "f",
                "1",
                "2",
                "R",
                section_type,
                section_parameters=parameters or {"width": 0.2, "height": 0.4},
            ),
        ),
        areas=(SceneArea("a", ("1", "2", "3")),),
        restraints=(SceneRestraint("1", ux=True, ry=True),),
    )


def test_document_import_has_valid_solids_units_and_persistent_identity(
    document, rhino
):
    builder = RhinoSceneBuilder(document)
    result = builder.build_scene(model())
    assert result["stats"]["failed"] == 0, result["issues"]
    frame = document.Objects.FindId(result["objects"][("frame", "f")][0])
    assert frame.Geometry.IsSolid and frame.Geometry.IsValid
    box = frame.Geometry.GetBoundingBox(True)
    assert box.Max.X - box.Min.X == pytest.approx(2000)
    assert box.Max.Z - box.Min.Z == pytest.approx(400)
    assert box.Max.Y - box.Min.Y == pytest.approx(200)
    assert frame.Attributes.GetUserString("PySap2000.Source") == "runtime-model"
    assert frame.Attributes.GetUserString("PySap2000.Kind") == "frame"
    assert document.Views.RedrawEnabled
    count = len(list(document.Objects))
    second = builder.build_scene(model())
    assert second["stats"]["failed"] == 0
    assert len(list(document.Objects)) == count


def test_hollow_section_has_actual_hole(document, rhino):
    scene = model("Pipe", {"outer_diameter": 0.4, "wall_thickness": 0.025})
    result = RhinoSceneBuilder(document).build_scene(scene, num_segments=32)
    assert not result["issues"], result["issues"]
    solid = document.Objects.FindId(result["objects"][("frame", "f")][0]).Geometry
    assert solid.IsSolid
    volume = rhino.Geometry.VolumeMassProperties.Compute(solid).Volume
    import math

    expected = math.pi * ((0.4 / 2) ** 2 - (0.4 / 2 - 0.025) ** 2) * 2 * 1e9
    assert volume == pytest.approx(expected, rel=0.02)


def test_preview_creates_no_document_objects_and_reuses_slot(document):
    before = document.Objects.Count
    preview = preview_scene(
        model(), document=document, options=DisplayOptions(solid=True)
    )
    assert document.Objects.Count == before
    assert preview_scene(model(), document=document) is preview
    preview.highlight([("frame", "f")]).hide().show()
    assert document.Objects.Count == before
    clear_preview(document=document)
    assert preview.closed


def test_preview_isolated_between_documents_and_closes_with_document(document, rhino):
    other = rhino.RhinoDoc.CreateHeadless(None)
    other.ModelUnitSystem = rhino.UnitSystem.Meters
    a = preview_scene(model(), document=document)
    b = preview_scene(model(), document=other)
    assert a is not b
    other.Dispose()
    assert b.closed
    assert not a.closed
    a.close()


def test_concave_area_is_imported_without_fan_triangulation(document):
    nodes = tuple(
        SceneNode(str(i), x, y, 0)
        for i, (x, y) in enumerate(((0, 0), (2, 0), (2, 2), (1, 1), (0, 2)))
    )
    scene = Scene3D(
        metadata=SceneMetadata(model_id="concave"),
        nodes=nodes,
        areas=(SceneArea("a", tuple(n.name for n in nodes)),),
    )
    result = RhinoSceneBuilder(document).build_scene(scene)
    assert result["stats"]["failed"] == 0, result["issues"]
    assert document.Objects.FindId(result["objects"][("area", "a")][0]).Geometry.IsValid


def test_unknown_document_units_fail_without_creating_objects(document, rhino):
    document.ModelUnitSystem = getattr(rhino.UnitSystem, "None")
    result = RhinoSceneBuilder(document).build_scene(model(), create_solid=False)
    assert not result["guids"]
    assert result["stats"]["failed"] > 0
    assert document.Views.RedrawEnabled


def test_rotated_frame_section_follows_actual_local_directions(document):
    axes = ((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0))
    scene = model()
    scene = replace(scene, frames=(replace(scene.frames[0], local_axes=axes),))
    result = RhinoSceneBuilder(document).build_scene(scene)
    assert result["stats"]["failed"] == 0, result["issues"]
    box = document.Objects.FindId(
        result["objects"][("frame", "f")][0]
    ).Geometry.GetBoundingBox(True)
    assert box.Max.Z - box.Min.Z == pytest.approx(200)
    assert box.Max.Y - box.Min.Y == pytest.approx(400)


def test_all_section_designer_parts_are_tracked_and_updated(document):
    square = [[-0.3, -0.1], [-0.1, -0.1], [-0.1, 0.1], [-0.3, 0.1]]
    other = [[0.1, -0.1], [0.3, -0.1], [0.3, 0.1], [0.1, 0.1]]
    scene = model("SD", {"shapes": [{"points": square}, {"points": other}]})
    builder = RhinoSceneBuilder(document)
    first = builder.build_scene(scene)
    assert not first["issues"], first["issues"]
    assert len(first["objects"][("frame", "f")]) == 2
    before = len(list(document.Objects))
    second = builder.build_scene(scene)
    assert len(second["objects"][("frame", "f")]) == 2
    assert len(list(document.Objects)) == before


def test_clear_imported_preserves_user_geometry_and_other_models(document, rhino):
    from PySap2000.visualization.rhino import clear_imported

    user = document.Objects.AddPoint(rhino.Geometry.Point3d(99, 99, 99))
    a = RhinoSceneBuilder(document).build_scene(model(), create_solid=False)
    other = replace(model(), metadata=SceneMetadata(model_id="other-model"))
    b = RhinoSceneBuilder(document).build_scene(other, create_solid=False)
    assert clear_imported(document=document, source_id="runtime-model") == len(
        a["guids"]
    )
    assert document.Objects.FindId(user) is not None
    assert all(document.Objects.FindId(g) is not None for g in b["guids"])


def test_legacy_builder_and_category_helpers_use_real_document_adapter(document):
    from PySap2000.geometry import Model3D, FrameElement3D, Point3D
    from PySap2000.visualization.rhino import RhinoBuilder
    from PySap2000.visualization.rhino.import_helpers import build_elements_by_category

    element = FrameElement3D(
        "legacy",
        Point3D(0, 0, 0),
        Point3D(1, 0, 0),
        "R",
        section_type="Rect",
        section_params={"width": 0.2, "height": 0.4},
    )
    result = RhinoBuilder(document).build_model(Model3D(elements=[element]))
    assert result["stats"]["failed"] == 0, result["issues"]
    guids, stats = build_elements_by_category(
        {"Steel": [element]},
        {"Steel": (200, 50, 50)},
        "Categories",
        True,
        document=document,
    )
    assert stats["failed"] == 0
    assert guids


def test_preview_compiles_labels_and_axes_and_releases_resources(document):
    preview = preview_scene(
        model(),
        document=document,
        options=DisplayOptions(solid=True, labels=True, local_axes=True),
    )
    assert any(item.geometry == "text" for item in preview.prepared.items)
    preview.highlight([("frame", "f")])
    preview.close()
    assert preview._host._compiled == []


def test_real_conduit_callbacks_use_cached_geometry_and_filter_documents(
    document, rhino
):
    from types import SimpleNamespace

    preview = preview_scene(
        model(), document=document, options=DisplayOptions(solid=True, labels=True)
    )
    host = preview._host
    calls = []

    class Pipeline:
        def DrawPoint(self, *args):
            calls.append("point")

        def DrawDot(self, *args):
            calls.append("text")

        def DrawMeshShaded(self, *args):
            calls.append("mesh")

        def DrawMeshWires(self, *args):
            calls.append("wire")

        def DrawCurve(self, *args):
            calls.append("curve")

    event = SimpleNamespace(RhinoDoc=document, Display=Pipeline())
    host._conduit.PostDrawObjects(event)
    assert {"point", "text", "mesh", "curve"} <= set(calls)
    preview.highlight([("frame", "f")])
    host._conduit.PostDrawObjects(event)
    event.RhinoDoc = None
    before = len(calls)
    host._conduit.PostDrawObjects(event)
    assert len(calls) == before
    boxes = []
    event.RhinoDoc = document
    event.IncludeBoundingBox = boxes.append
    host._conduit.CalculateBoundingBox(event)
    assert len(boxes) == 1 and boxes[0].IsValid
    preview.close()


def test_preview_geometry_failure_falls_back_per_object(document, monkeypatch):
    from PySap2000.visualization.rhino import host as host_module

    native = host_module._geometry

    def create(item, *args):
        if item.identity == ("frame", "f") and item.geometry == "profile":
            raise ValueError("forced profile failure")
        return native(item, *args)

    monkeypatch.setattr(host_module, "_geometry", create)
    preview = preview_scene(
        model(), document=document, options=DisplayOptions(solid=True)
    )
    try:
        assert any(
            i.identity == ("frame", "f") and i.action == "axis_fallback"
            for i in preview.issues
        )
        assert preview.objects[("frame", "f")][0].geometry == "polyline"
        assert any(
            item.identity == ("area", "a") for item, _, _ in preview._host._compiled
        )
        assert (
            next(
                item
                for item, _, _ in preview._host._compiled
                if item.identity == ("frame", "f")
            ).geometry
            == "polyline"
        )
    finally:
        preview.close()


def test_strict_preview_failure_preserves_previous_scene_and_geometry(
    document, monkeypatch
):
    from PySap2000.visualization.rhino import host as host_module

    preview = preview_scene(
        model(), document=document, options=DisplayOptions(solid=True)
    )
    old_scene = preview.scene
    old_compiled = preview._host._compiled
    native = host_module._geometry

    def create(item, *args):
        if item.geometry == "profile":
            raise ValueError("forced profile failure")
        return native(item, *args)

    monkeypatch.setattr(host_module, "_geometry", create)
    updated = replace(
        model(),
        nodes=(
            SceneNode("1", 0, 0, 0),
            SceneNode("2", 3, 0, 0),
            SceneNode("3", 2, 1, 0),
        ),
    )
    try:
        with pytest.raises(ValueError, match="forced profile failure"):
            preview.update(updated, replace(preview.options, strict=True))
        assert preview.scene is old_scene
        assert preview._host._compiled is old_compiled
        assert all(geometry.IsValid for _, geometry, _ in old_compiled)
    finally:
        preview.close()


def test_style_and_filter_changes_reuse_native_preview_geometry(document, monkeypatch):
    from PySap2000.visualization.rhino import host as host_module

    preview = preview_scene(
        model(), document=document, options=DisplayOptions(solid=True)
    )
    calls = []
    native = host_module._geometry

    def create(item, *args):
        calls.append(item.identity)
        return native(item, *args)

    monkeypatch.setattr(host_module, "_geometry", create)
    try:
        preview.set_options(color_by="section", line_width=3, mesh_wires=False)
        assert calls == []
        preview.set_options(kinds={"frame"})
        assert calls == []
        assert preview.stats["reused_count"] > 0
        assert preview.stats["built_count"] == 0
    finally:
        preview.close()


def test_legacy_point_and_area_imports_preserve_user_geometry_and_document_state(
    document, rhino, monkeypatch
):
    from PySap2000.visualization.rhino import draw_points, draw_areas

    monkeypatch.setattr(draw_points, "extract_scene", lambda *a, **kw: model())
    monkeypatch.setattr(draw_areas, "extract_scene", lambda *a, **kw: model())
    point_result = draw_points.draw_sap_points_in_rhino(
        model=object(), document=document, show_points=True
    )
    layer = document.Layers.FindByFullPath("SAP2000_Nodes::Labels", -1)
    attributes = rhino.DocObjects.ObjectAttributes()
    attributes.LayerIndex = layer
    user = document.Objects.AddPoint(rhino.Geometry.Point3d(99, 99, 99), attributes)
    original_layer = document.Layers.CurrentLayerIndex
    document.Views.RedrawEnabled = False
    try:
        again = draw_points.draw_sap_points_in_rhino(model=object(), document=document)
        assert document.Objects.FindId(user) is not None
        assert again["stats"]["labels"] == 3
        assert document.Layers.CurrentLayerIndex == original_layer
        assert not document.Views.RedrawEnabled
        area_ids = draw_areas.draw_areas_in_rhino(model=object(), document=document)
        assert len(area_ids) == 1
        assert document.Objects.FindId(area_ids[0]).Geometry.IsValid
        assert not document.Views.RedrawEnabled
    finally:
        document.Views.RedrawEnabled = True
    assert len(point_result["point_ids"]) == 3


def test_explicit_legacy_scale_is_not_applied_twice(document, rhino, monkeypatch):
    from types import SimpleNamespace
    from PySap2000.visualization.rhino import draw_points
    from PySap2000.global_parameters.units import UnitSystem

    monkeypatch.setattr(draw_points, "extract_scene", lambda *a, **kw: model())
    # Original SAP coordinates are mm; the normalized scene has metre coordinates.
    fake = SimpleNamespace(GetPresentUnits=lambda: UnitSystem.KN_MM_C)
    document.ModelUnitSystem = rhino.UnitSystem.Meters
    result = draw_points.draw_sap_points_in_rhino(
        model=fake, unit_scale=0.001, show_points=True, document=document
    )
    points = [
        document.Objects.FindId(g).Geometry.Location.X for g in result["point_ids"]
    ]
    assert max(points) == pytest.approx(2.0)


def test_preview_delta_update_rebuilds_only_changed_geometry(document):
    preview = preview_scene(
        model(), document=document, options=DisplayOptions(solid=True)
    )
    old = next(g for i, g, _ in preview._host._compiled if i.identity == ("point", "1"))
    try:
        updated = replace(
            model(),
            nodes=(
                SceneNode("1", 0, 0, 0),
                SceneNode("2", 3, 0, 0),
                SceneNode("3", 2, 1, 0),
            ),
        )
        preview.update(updated)
        current = next(
            g for i, g, _ in preview._host._compiled if i.identity == ("point", "1")
        )
        assert current is old
        assert preview.stats["built_count"] == 3
        assert preview.stats["reused_count"] == 4
    finally:
        preview.close()


def test_entirely_failed_preview_reports_failure_not_success(document, monkeypatch):
    from PySap2000.visualization.rhino import host as host_module

    def fail(*args):
        raise ValueError("forced total failure")

    monkeypatch.setattr(host_module, "_geometry", fail)
    preview = preview_scene(model(), document=document)
    try:
        assert preview.status == "failed"
        assert not preview.objects
        assert preview.issues
    finally:
        preview.close()


def test_new_source_never_retains_failed_geometry_from_previous_source(
    document, monkeypatch
):
    from PySap2000.visualization.rhino import host as host_module

    preview = preview_scene(model(), document=document)
    native = host_module._geometry

    def create(item, *args):
        if item.identity == ("frame", "f"):
            raise ValueError("forced frame compilation failure")
        return native(item, *args)

    monkeypatch.setattr(host_module, "_geometry", create)
    try:
        replacement = replace(model(), metadata=SceneMetadata(model_id="another-model"))
        preview.highlight([("frame", "f")])
        preview.update(replacement)
        assert ("frame", "f") not in preview.objects
        assert not preview.highlighted
    finally:
        preview.close()
