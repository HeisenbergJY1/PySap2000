"""Rhino scene preparation and lifecycle, without Rhino or COM."""

from dataclasses import replace
import math
import pytest

from PySap2000.visualization.scene import (
    Scene3D,
    SceneNode,
    SceneFrame,
    SceneArea,
    SceneRestraint,
    SceneMetadata,
)
from PySap2000.visualization.rhino.scene_geometry import DisplayOptions, prepare_scene
from PySap2000.visualization.rhino.display import RhinoPreview, preview_scene
from PySap2000.visualization.rhino.scene_builder import RhinoSceneBuilder


def scene(**changes):
    value = Scene3D(
        metadata=SceneMetadata(model_name="example", model_id="model-A"),
        nodes=(SceneNode("a", 0, 0, 0, ("G",)), SceneNode("b", 2, 0, 0), SceneNode("c", 2, 1, 0)),
        frames=(
            SceneFrame(
                "1",
                "a",
                "b",
                "R",
                "Rect",
                "Steel",
                "G",
                section_parameters={"width": 0.2, "height": 0.4},
            ),
            SceneFrame("1", "b", "c", object_kind="cable"),
        ),
        areas=(SceneArea("1", ("a", "b", "c")),),
        restraints=(SceneRestraint("a", ux=True, rz=True),),
    )
    return replace(value, **changes)


def test_scene_preparation_works_without_rhino_and_keeps_typed_identity():
    prepared = prepare_scene(scene())
    identities = {item.identity for item in prepared.items}
    assert {
        ("frame", "1"),
        ("cable", "1"),
        ("area", "1"),
        ("point", "a"),
        ("restraint", "a"),
    } <= identities
    assert prepared.source_id == "model-A"
    assert prepared.length_unit == "m"


def test_options_filter_group_and_keep_connected_nodes():
    prepared = prepare_scene(scene(), DisplayOptions(groups=frozenset({"G"})))
    assert {i.identity for i in prepared.items} == {
        ("frame", "1"),
        ("point", "a"),
        ("point", "b"),
        ("restraint", "a"),
    }


def test_rotated_restraint_uses_local_basis_and_distinguishes_rotation():
    basis = ((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    prepared = prepare_scene(
        scene(restraints=(SceneRestraint("a", ux=True, rz=True, local_axes=basis),))
    )
    symbols = [i for i in prepared.items if i.identity == ("restraint", "a")]
    assert {i.component for i in symbols} == {"ux", "rz"}
    assert symbols[0].points[-1][1] > 0
    assert symbols[1].geometry == "polyline" and len(symbols[1].points) > 4


def test_unavailable_restraint_direction_is_reported_not_drawn_as_global():
    prepared = prepare_scene(scene(restraints=(SceneRestraint("a", ux=True, local_axes=None),)))
    assert not any(i.identity[0] == "restraint" for i in prepared.items)
    assert any(i.identity == ("restraint", "a") for i in prepared.issues)


def test_frame_section_uses_sap_vertical_local_axes_and_angle():
    prepared = prepare_scene(scene(), DisplayOptions(solid=True))
    item = next(i for i in prepared.items if i.identity == ("frame", "1"))
    assert item.geometry == "profile"
    assert item.axes[0] == (1.0, 0.0, 0.0)
    assert item.axes[1] == (0.0, 0.0, 1.0)
    assert item.axes[2] == (0.0, -1.0, 0.0)
    assert any(i.identity == ("cable", "1") for i in prepared.issues)  # no cable section supplied


def test_options_and_scene_axes_reject_invalid_inputs():
    with pytest.raises(ValueError):
        DisplayOptions(symbol_size=0)
    with pytest.raises(ValueError):
        DisplayOptions(color_by="unknown")
    with pytest.raises(ValueError):
        SceneRestraint("a", local_axes=((1, 0, 0),) * 3)
    with pytest.raises(ValueError):
        prepare_scene(scene(metadata=SceneMetadata(units="unknown")))


class FakeHost:
    def __init__(self):
        self.document_id = 10
        self.frames = []
        self.closed = 0
        self.redraws = 0
        self.objects = {}
        self.serial = 0
        self.fail = set()
        self.edits = 0

    def present(self, prepared, highlighted, visible):
        self.frames.append((prepared, highlighted, visible))

    def redraw(self):
        self.redraws += 1

    def close(self):
        self.closed += 1

    def begin_edit(self):
        self.edits += 1
        return 1

    def end_edit(self, token):
        self.edits -= 1

    def owned_objects(self, source_id, layer_name):
        return {k: v for k, v in self.objects.items() if v[0] == source_id and v[2] == layer_name}

    def add(self, item, prepared, layer_name, **kwargs):
        if item.identity in self.fail:
            raise RuntimeError("test geometry failure")
        self.serial += 1
        guid = str(self.serial)
        self.objects[guid] = (prepared.source_id, item.identity, layer_name)
        return guid

    def delete(self, guids):
        for guid in guids:
            self.objects.pop(guid, None)


def test_preview_refresh_hide_highlight_and_close_use_cached_data():
    host = FakeHost()
    preview = RhinoPreview(scene(), _host=host)
    preview.highlight([("frame", "1")])
    preview.hide()
    assert host.frames[-1][2] is False
    preview.show()
    preview.set_options(groups=frozenset({"G"}))
    assert host.frames[-1][1] == frozenset({("frame", "1")})
    preview.update(scene(frames=()))
    assert ("frame", "1") not in {i.identity for i in host.frames[-1][0].items}
    preview.close()
    preview.close()
    assert host.closed == 1
    with pytest.raises(RuntimeError):
        preview.show()


def test_preview_invalid_update_preserves_last_valid_scene():
    host = FakeHost()
    preview = RhinoPreview(scene(), _host=host)
    previous = preview.scene
    with pytest.raises(ValueError):
        preview.set_options(symbol_size=-1)
    assert preview.scene is previous
    preview.close()


def test_import_replaces_only_owned_objects_and_preserves_other_models():
    host = FakeHost()
    builder = RhinoSceneBuilder(_host=host)
    first = builder.build_scene(scene(), create_solid=False)
    old = set(first["guids"])
    host.objects["user"] = ("unmanaged", ("frame", "1"), "SAP2000_Model")
    second = builder.build_scene(scene(), create_solid=False)
    assert second["stats"]["failed"] == 0
    assert old.isdisjoint(host.objects)
    assert "user" in host.objects
    assert host.edits == 0
    assert second["objects"][("frame", "1")]


def test_import_failure_keeps_previous_object_and_reports_details():
    host = FakeHost()
    builder = RhinoSceneBuilder(_host=host)
    first = builder.build_scene(scene(), create_solid=False)
    old = first["objects"][("frame", "1")]
    host.fail.add(("frame", "1"))
    result = builder.build_scene(scene(), create_solid=False)
    assert all(guid in host.objects for guid in old)
    assert result["stats"]["failed"] == 1
    assert any(issue.identity == ("frame", "1") for issue in result["issues"])
    assert host.edits == 0


def test_import_passes_all_parts_through_identity_mapping():
    result = RhinoSceneBuilder(_host=FakeHost()).build_scene(scene(), create_solid=False)
    assert len(result["objects"][("restraint", "a")]) == 2


def test_legacy_builder_uses_scene_builder(monkeypatch):
    from PySap2000.geometry.element_geometry import Model3D
    from PySap2000.visualization.rhino.rhino_builder import RhinoBuilder

    calls = []
    monkeypatch.setattr(
        RhinoSceneBuilder,
        "build_scene",
        lambda self, value, **kw: calls.append(value) or {"guids": [], "stats": {}},
    )
    RhinoBuilder(_host=FakeHost()).build_model(Model3D())
    assert isinstance(calls[0], Scene3D)


def test_sources_with_same_display_name_are_not_treated_as_same_model():
    first = scene(metadata=SceneMetadata(model_name="same"))
    second = scene(metadata=SceneMetadata(model_name="same"))
    assert prepare_scene(first).source_id != prepare_scene(second).source_id


def test_highlight_and_visibility_do_not_rebuild_geometry():
    host = FakeHost()
    preview = RhinoPreview(scene(), _host=host)
    prepared = preview.prepared
    preview.highlight([("frame", "1")]).hide().show()
    assert preview.prepared is prepared
    preview.close()


def test_partial_selection_does_not_remove_other_imported_objects():
    host = FakeHost()
    builder = RhinoSceneBuilder(_host=host)
    first = builder.build_scene(scene(), create_solid=False)
    old = first["objects"][("cable", "1")]
    builder.build_scene(scene(), create_solid=False, options=DisplayOptions(groups={"G"}))
    assert all(g in host.objects for g in old)


def test_display_imports_do_not_initialize_com():
    import subprocess, sys

    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "from PySap2000.visualization.rhino import DisplayOptions, RhinoPreview, RhinoBuilder, import_scene; import sys; assert 'comtypes' not in sys.modules",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_incomplete_scene_does_not_remove_previously_imported_objects():
    from PySap2000.geometry._snapshot import ExtractionIssue
    from PySap2000.visualization._snapshot import SnapshotMetadata

    host = FakeHost()
    builder = RhinoSceneBuilder(_host=host)
    first = builder.build_scene(scene(), create_solid=False)
    old = first["objects"][("cable", "1")]
    partial = scene(
        frames=scene().frames[:1],
        metadata=SnapshotMetadata(
            model_id="model-A", issues=(ExtractionIssue("cable", "1", "read failed"),)
        ),
    )
    builder.build_scene(partial, create_solid=False)
    assert all(g in host.objects for g in old)


@pytest.mark.parametrize(
    "kind, params",
    [
        ("Unknown", {}),
        ("Rect", {"height": 0.4}),
        ("Pipe", {"outer_diameter": 0.4, "wall_thickness": 0.3}),
    ],
)
def test_unknown_or_incomplete_sections_are_reported_instead_of_invented(kind, params):
    frame = replace(scene().frames[0], section_type=kind, section_parameters=params)
    prepared = prepare_scene(scene(frames=(frame,)), DisplayOptions(solid=True))
    assert any(i.identity == ("frame", "1") for i in prepared.issues)
    assert not any(i.geometry == "profile" for i in prepared.items)


def test_multi_group_membership_is_preserved_for_filtering():
    frame = replace(scene().frames[0], groups=("G", "SECOND"))
    prepared = prepare_scene(scene(frames=(frame,)), DisplayOptions(groups={"SECOND"}))
    assert any(i.identity == ("frame", "1") for i in prepared.items)


def test_extraction_scope_is_not_treated_as_full_model():
    host = FakeHost()
    builder = RhinoSceneBuilder(_host=host)
    first = builder.build_scene(scene(), create_solid=False)
    old = first["objects"][("cable", "1")]
    partial = scene(frames=scene().frames[:1], metadata=replace(scene().metadata, scope="group:G"))
    builder.build_scene(partial, create_solid=False)
    assert all(g in host.objects for g in old)


def test_explicit_preview_source_id_survives_updates():
    host = FakeHost()
    preview = RhinoPreview(scene(), source_id="persistent", _host=host)
    preview.update(scene(metadata=SceneMetadata(model_id="different")))
    assert preview.prepared.source_id == "persistent"
    preview.close()


def test_replacement_cleanup_failure_is_marked_partial_and_keeps_identity_mapping():
    class FailingDelete(FakeHost):
        fail_delete = False

        def delete(self, guids):
            if self.fail_delete and guids:
                raise RuntimeError("object is locked")
            return super().delete(guids)

    host = FailingDelete()
    builder = RhinoSceneBuilder(_host=host)
    builder.build_scene(scene(), create_solid=False)
    host.fail_delete = True
    result = builder.build_scene(scene(), create_solid=False)
    assert result["partial"]
    assert result["stats"]["partial"] > 0
    assert result["retained_objects"][("frame", "1")]


def test_categorized_refresh_replaces_occurrences_within_the_owned_root():
    class CategoryHost(FakeHost):
        def add(self, item, prepared, layer_name, **options):
            guid = super().add(item, prepared, layer_name, **options)
            self.items[guid] = item
            return guid

    host = CategoryHost()
    host.items = {}
    builder = RhinoSceneBuilder(_host=host)
    options = DisplayOptions(kinds={"frame", "cable"})
    frame, cable = ("frame", "1"), ("cable", "1")
    first = builder.build_scene(scene(), options=options, categories={
        frame: ("Roof", "West", "West"), cable: ("West",),
    })
    assert [host.items[g].category for g in first["objects"][frame]] == ["Roof", "West"]
    assert [host.items[g].category for g in first["objects"][cable]] == ["West"]
    assert host.items[first["objects"][frame][1]].color == host.items[first["objects"][cable][0]].color
    host.objects["manual"] = ("unmanaged", frame, "SAP2000_Model")
    host.objects["other-model"] = ("model-B", frame, "SAP2000_Model")
    second = builder.build_scene(scene(), options=options, categories={frame: ("East",)})
    assert len(second["guids"]) == 1
    assert set(host.objects) == {"manual", "other-model", *second["guids"]}
    assert host.items[second["guids"][0]].category == "East"


def test_failed_category_occurrence_retains_all_previous_copies():
    class CategoryHost(FakeHost):
        def add(self, item, prepared, layer_name, **options):
            if item.category == "broken":
                raise RuntimeError("invalid layer")
            return super().add(item, prepared, layer_name, **options)

    host = CategoryHost()
    builder = RhinoSceneBuilder(_host=host)
    identity = ("frame", "1")
    options = DisplayOptions(kinds={"frame"})
    first = builder.build_scene(scene(), options=options, categories={identity: ("Roof", "West")})
    result = builder.build_scene(scene(), options=options, categories={identity: ("East", "broken")})
    assert result["status"] == "failed"
    assert set(host.objects) == set(first["guids"])
    assert result["retained_objects"][identity] == first["guids"]


def test_incremental_import_changes_only_affected_placements():
    from contextlib import contextmanager
    from PySap2000.visualization.rhino.host import placement_signature
    from PySap2000.visualization._snapshot import SnapshotMetadata, ExtractionIssue

    class SyncHost(FakeHost):
        geometry_builds = 0

        @contextmanager
        def geometry_batch(self):
            self.built = set()
            yield

        def owned_objects(self, source_id, layer_name, **options):
            return super().owned_objects(source_id, layer_name)

        def signature(self, item, prepared, layer_name, **routing):
            return placement_signature(item, 1, .001, layer_name, **routing)

        def add(self, item, prepared, layer_name, **routing):
            signature = self.signature(item, prepared, layer_name, **routing)
            if signature[3] not in self.built:
                self.geometry_builds += 1
                self.built.add(signature[3])
            guid = super().add(item, prepared, layer_name, **routing)
            self.objects[guid] += (signature,)
            return guid

        def update_attributes(self, guid, item, prepared, layer_name, **routing):
            self.objects[guid] = self.objects[guid][:3] + (self.signature(item, prepared, layer_name, **routing),)

    host = SyncHost()
    builder = RhinoSceneBuilder(_host=host)
    model = scene()
    options = DisplayOptions(kinds={'frame', 'cable'}, solid=False)
    placements = {('frame', '1'): ('A', 'B'), ('cable', '1'): ('C',)}
    first = builder.build_scene(model, options=options, categories=placements, incremental=True)
    second = builder.build_scene(model, options=options, categories=placements, incremental=True)
    assert first['guids'] == second['guids']
    assert first['stats']['geometry_builds'] == 2
    assert second['stats']['geometry_builds'] == 0 and second['stats']['reused'] == 3
    colored = builder.build_scene(model, options=options, categories=placements, incremental=True, color_override=(3, 6, 9))
    assert colored['guids'] == first['guids']
    assert colored['stats']['attributes_updated'] == 3 and colored['stats']['geometry_builds'] == 0
    model = replace(model, nodes=(replace(model.nodes[0], x=-1), *model.nodes[1:]))
    changed = builder.build_scene(model, options=options, categories=placements, incremental=True, color_override=(3, 6, 9))
    assert changed['stats']['geometry_builds'] == 1
    assert changed['stats']['updated'] == 2 and changed['stats']['reused'] == 1
    assert changed['stats']['deleted'] == 0
    assert changed['objects']['cable', '1'] == first['objects']['cable', '1']
    before = dict(host.objects)
    incomplete = replace(model, metadata=SnapshotMetadata(model_id='model-A', issues=(ExtractionIssue('frame', '1', 'read failed'),)))
    stopped = builder.build_scene(incomplete, options=options, categories={}, incremental=True)
    assert stopped['status'] == 'failed' and stopped['issues'][0].code == 'incomplete_snapshot'
    assert before == host.objects
    reduced = builder.build_scene(model, options=options, categories={('frame', '1'): ('A',)}, incremental=True, color_override=(3, 6, 9))
    assert reduced['stats']['deleted'] == 2 and reduced['guids'] == changed['objects']['frame', '1'][:1]
