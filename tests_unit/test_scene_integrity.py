from types import SimpleNamespace
import pytest
from PySap2000.visualization.scene import Scene3D, SceneNode, SceneFrame, SceneArea, SectionDefinition
from PySap2000.geometry.model_extractor import ModelExtractor


def test_scene_copies_and_freezes_nested_profile_data():
    original = {"parts": [{"points": [[1, 2], [3, 4]]}]}
    section = SectionDefinition("A", "Custom", original)
    original["parts"][0]["points"][0][0] = 999
    assert section.parameters["parts"][0]["points"][0][0] == 1
    with pytest.raises(TypeError):
        section.parameters["parts"][0]["new"] = 1


def test_scene_rejects_duplicate_names_and_dangling_references():
    with pytest.raises(ValueError):
        Scene3D(nodes=(SceneNode("a", 0, 0, 0), SceneNode("a", 1, 0, 0)))
    with pytest.raises(ValueError):
        Scene3D(frames=(SceneFrame("f", "missing1", "missing2"),))


def test_area_and_node_groups_are_copied_to_tuples():
    points, groups = ["a", "b", "c"], ["G"]
    area = SceneArea("A", points)
    node = SceneNode("a", 0, 0, 0, groups)
    points.append("d")
    groups.append("other")
    assert area.points == ("a", "b", "c") and node.groups == ("G",)


@pytest.mark.parametrize("unit, scale", [(6, 1.0), (9, .001), (13, .01), (1, .0254), (2, .3048)])
def test_default_extractor_scale_comes_from_model_units(unit, scale):
    model = SimpleNamespace(GetPresentUnits=lambda: unit)
    assert ModelExtractor(model).unit_scale == scale


def test_explicit_extractor_scale_is_preserved():
    assert ModelExtractor(object(), unit_scale=2).unit_scale == 2


def test_scene_frame_positional_fields_and_unqualified_catalog_stay_compatible():
    frame = SceneFrame("native", "a", "b", "R", "Rect", "Steel", "G", 12.5, {"width": .2})
    section = SectionDefinition("R", "Rect", {"width": .3, "height": .6})
    scene = Scene3D(
        nodes=(SceneNode("a", 0, 0, 0), SceneNode("b", 1, 0, 0)),
        frames=(frame,), section_catalog={"R": section},
    )

    assert (frame.name, frame.section_name, frame.material, frame.group, frame.local_axis_angle) == ("native", "R", "Steel", "G", 12.5)
    assert frame.object_kind == "frame" and frame.object_identity == ("frame", "native")
    assert scene.section_catalog["R"] is scene.section_for_frame(frame) is section
    assert Scene3D().section_for_frame(SceneFrame("f", "a", "b")) is None


@pytest.mark.parametrize("kind", ["frame", "cable"])
def test_scene_rejects_duplicate_names_within_each_object_kind(kind):
    frame = SceneFrame("native", "a", "b", object_kind=kind)
    with pytest.raises(ValueError, match="Duplicate.*frame"):
        Scene3D(nodes=(SceneNode("a", 0, 0, 0), SceneNode("b", 1, 0, 0)), frames=(frame, frame))


def test_scene_validates_object_kind():
    with pytest.raises(ValueError, match="object_kind"):
        SceneFrame("f", "a", "b", object_kind="area")
