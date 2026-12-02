"""Regression coverage for safe Rhino compatibility and truthful display."""

from dataclasses import replace
from types import SimpleNamespace
import importlib

import pytest

from PySap2000.geometry._snapshot import ExtractionIssue, ModelSnapshot
from PySap2000.visualization._snapshot import SnapshotMetadata
from PySap2000.visualization.scene import Scene3D, SceneNode, SceneFrame, SceneArea
from PySap2000.visualization.rhino.scene_geometry import DisplayOptions, prepare_scene
from PySap2000.visualization.rhino.scene_builder import RhinoSceneBuilder


def example():
    return Scene3D(
        nodes=(
            SceneNode("a", 0, 0, 0),
            SceneNode("b", 2, 0, 0),
            SceneNode("c", 0, 1, 0),
        ),
        frames=(
            SceneFrame(
                "f",
                "a",
                "b",
                "R",
                "Rect",
                section_parameters={"width": 0.2, "height": 0.4},
            ),
        ),
        areas=(SceneArea("slab", ("a", "b", "c"), "S"),),
    )


def test_hollow_nonprismatic_section_is_reported_and_not_filled():
    params = {
        "start_section": {
            "type": "Pipe",
            "params": {"outer_diameter": 0.4, "wall_thickness": 0.02},
        },
        "end_section": {
            "type": "Pipe",
            "params": {"outer_diameter": 0.3, "wall_thickness": 0.02},
        },
    }
    frame = replace(
        example().frames[0], section_type="Nonprismatic", section_parameters=params
    )
    prepared = prepare_scene(
        replace(example(), frames=(frame,)), DisplayOptions(solid=True)
    )
    assert not any(item.geometry == "profile" for item in prepared.items)
    assert any("nonprismatic" in issue.reason.lower() for issue in prepared.issues)


def test_failed_cable_property_cannot_produce_an_invented_solid():
    metadata = SnapshotMetadata(
        issues=(ExtractionIssue("section", "C", "native property read failed"),)
    )
    cable = SceneFrame(
        "cable",
        "a",
        "b",
        "C",
        "Circle",
        object_kind="cable",
        section_parameters={"diameter": 0.01},
    )
    prepared = prepare_scene(
        replace(example(), metadata=metadata, frames=(cable,)),
        DisplayOptions(solid=True),
    )
    assert not any(item.geometry == "profile" for item in prepared.items)
    assert any(
        item.geometry == "polyline" and item.identity == ("cable", "cable")
        for item in prepared.items
    )


@pytest.mark.parametrize("area, status", [(0.0, 0), (1.0, 1), (-1.0, 0)])
def test_cable_read_failure_or_zero_area_never_invents_a_diameter(area, status):
    model = SimpleNamespace(
        PropCable=SimpleNamespace(
            GetProp=lambda name: ("Steel", area, 1, 1, "", "", status)
        )
    )
    snapshot = ModelSnapshot(model)
    assert snapshot.cable_section("C")[2] == 0.0
    assert snapshot.issues


def test_area_compatibility_entrypoint_is_importable_without_rhino():
    module = importlib.import_module("PySap2000.visualization.rhino.draw_areas")
    assert callable(module.draw_areas_in_rhino)


def test_compatibility_point_entrypoint_delegates_to_shared_import(monkeypatch):
    from PySap2000.visualization.rhino import draw_points

    captured = {}

    def extract(model, **options):
        captured["extract"] = options
        return example()

    def do_import(scene, **options):
        captured.update(options)
        return {
            "geometry_guids": {"text": ["label"], "point": []},
            "stats": {"total": 3, "success": 3, "failed": 0},
            "issues": (),
            "layers": ["Nodes::Labels"],
        }

    monkeypatch.setattr(draw_points, "extract_scene", extract, raising=False)
    monkeypatch.setattr(draw_points, "import_scene", do_import, raising=False)
    result = draw_points.draw_sap_points_in_rhino(model=object(), layer_root="Nodes")
    assert result["label_ids"] == ["label"]
    assert captured["replace_existing"] is True
    assert captured["options"].kinds == frozenset({"point"})
    assert captured["organize_by_geometry"] is True
    assert captured["options"].labels
    assert not captured["options"].point_geometry


def test_display_styles_and_label_subset_are_explicit():
    options = DisplayOptions(
        labels=True,
        label_identities={("frame", "f")},
        line_width=3,
        point_size=5,
        label_size=14,
        mesh_wires=False,
    )
    prepared = prepare_scene(example(), options)
    assert prepared.options == options
    assert {item.identity for item in prepared.items if item.geometry == "text"} == {
        ("frame", "f")
    }


def test_issues_have_stable_machine_readable_classification():
    frame = replace(example().frames[0], section_type="Unknown")
    prepared = prepare_scene(
        replace(example(), frames=(frame,)), DisplayOptions(solid=True)
    )
    issue = next(i for i in prepared.issues if i.operation == "prepare")
    assert issue.code == "geometry_unavailable"
    assert issue.action == "axis_fallback"
    assert issue.severity == "warning"


def test_partial_update_is_not_reported_as_complete_success():
    class Host:
        layers = ()

        def owned_objects(self, *args):
            return {}

        def begin_edit(self):
            return 1

        def end_edit(self, token):
            pass

        def add(self, item, *args, **kwargs):
            if item.identity == ("frame", "f"):
                raise ValueError("bad geometry")
            return str(item.identity)

        def delete(self, values):
            pass

    result = RhinoSceneBuilder(_host=Host()).build_scene(example())
    assert result["status"] == "partial"
    assert result["partial"] is True
    assert result["stats"]["failed"] > 0


def test_restraint_glyph_has_lock_cap_and_axis_color():
    from PySap2000.visualization.scene import SceneRestraint

    value = replace(example(), restraints=(SceneRestraint("a", ux=True),))
    prepared = prepare_scene(value)
    glyph = next(i for i in prepared.items if i.identity == ("restraint", "a"))
    assert len(glyph.points) >= 4
    assert len({p[1] for p in glyph.points}) > 1
    assert glyph.color == (220, 60, 60)


def test_stale_cleanup_failure_returns_partial_result_instead_of_losing_write_details():
    class Host:
        layers = ()

        def owned_objects(self, *args):
            return {"old": ("source", ("frame", "deleted"), "root")}

        def begin_edit(self):
            return 1

        def end_edit(self, token):
            pass

        def add(self, item, *args, **kwargs):
            return str(item.identity)

        def delete(self, values):
            if values:
                raise ValueError("locked stale object")

    result = RhinoSceneBuilder(_host=Host()).build_scene(example())
    assert result["status"] == "partial"
    assert result["retained_objects"][("frame", "deleted")] == ["old"]
    assert any(i.code == "stale_cleanup_failed" for i in result["issues"])


def test_selective_snapshot_cleans_only_complete_object_categories():
    from test_rhino_scene import FakeHost

    host = FakeHost()
    builder = RhinoSceneBuilder(_host=host)
    original = example()
    first = builder.build_scene(original, create_solid=False)
    subset = replace(
        original,
        metadata=replace(original.metadata, object_kinds={"point"}),
        frames=(),
        areas=(),
        nodes=original.nodes[:1],
    )
    builder.build_scene(subset, create_solid=False)
    assert all(g in host.objects for g in first["objects"][("frame", "f")])
    assert all(g not in host.objects for g in first["objects"][("point", "b")])


def test_bad_cable_property_does_not_degrade_same_named_frame_property():
    model = SimpleNamespace(
        PropCable=SimpleNamespace(GetProp=lambda name: ("Steel", 0.0, 0))
    )
    snapshot = ModelSnapshot(model)
    assert snapshot.cable_section("R")[2] == 0.0
    cable = SceneFrame(
        "cable",
        "a",
        "b",
        "R",
        "Circle",
        object_kind="cable",
        section_parameters={"diameter": 0},
    )
    value = example()
    value = replace(
        value,
        metadata=SnapshotMetadata(issues=tuple(snapshot.issues)),
        frames=value.frames + (cable,),
    )
    prepared = prepare_scene(value, DisplayOptions(solid=True))
    assert any(
        i.identity == ("frame", "f") and i.geometry == "profile" for i in prepared.items
    )
    assert not any(
        i.identity == ("cable", "cable") and i.geometry == "profile"
        for i in prepared.items
    )
