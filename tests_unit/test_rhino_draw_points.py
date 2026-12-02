"""Legacy public point contract; writes are tested against real Rhino separately."""

from PySap2000.visualization.rhino import draw_points
from PySap2000.visualization.rhino.scene_geometry import prepare_scene
from PySap2000.visualization.scene import Scene3D, SceneNode


def install_pipeline(monkeypatch):
    value = Scene3D(
        nodes=(
            SceneNode("10", 10, 1, 0),
            SceneNode("2", 2, 0, 0),
            SceneNode("A1", 1, 2, 3),
        )
    )
    calls = {}

    def extract(model, extract, **options):
        calls["extract"] = options
        return value

    def importer(scene, **options):
        prepared = prepare_scene(scene, options["options"])
        calls["prepared"] = prepared
        by_geometry = {}
        for item in prepared.items:
            by_geometry.setdefault(item.geometry, []).append(item.identity[1])
        return {
            "geometry_guids": by_geometry,
            "layers": ["SAP2000_Nodes::Labels"],
            "stats": {"total": 3, "success": 3, "failed": 0},
            "issues": (),
        }

    monkeypatch.setattr(draw_points, "extract_compat_scene", extract)
    monkeypatch.setattr(draw_points, "import_scene", importer)
    return calls


def test_draw_sap_points_creates_textdots_only_by_default(monkeypatch):
    calls = install_pipeline(monkeypatch)
    result = draw_points.draw_sap_points_in_rhino(model=object())
    assert result["stats"]["total"] == 3
    assert result["stats"]["labels"] == 3
    assert result["stats"]["points"] == 0
    assert result["label_ids"] == ["2", "10", "A1"]
    assert calls["extract"]["unit_scale"] is None
    labels = [i for i in calls["prepared"].items if i.geometry == "text"]
    assert [i.points[0] for i in labels] == [(2, 0, 0), (10, 1, 0), (1, 2, 3)]


def test_draw_sap_points_can_create_visible_points(monkeypatch):
    calls = install_pipeline(monkeypatch)
    result = draw_points.draw_sap_points_in_rhino(
        model=object(), unit_scale=2.0, show_points=True
    )
    assert result["stats"]["labels"] == result["stats"]["points"] == 3
    assert result["point_ids"] == ["2", "10", "A1"]
    assert calls["extract"]["unit_scale"] == 2.0
