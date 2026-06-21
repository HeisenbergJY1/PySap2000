# -*- coding: utf-8 -*-

import json
import re
import tomllib
from pathlib import Path

from PySap2000.geometry.element_geometry import FrameElement3D, Model3D, Point3D
from PySap2000.visualization import Scene3D, available_backends, get_backend
from PySap2000.visualization.scene import SceneArea, SceneFrame, SceneMetadata, SceneNode, SceneRestraint
from PySap2000.visualization.web import WebExporter


def _sample_scene() -> Scene3D:
    return Scene3D(
        metadata=SceneMetadata(model_name="Viewer Sample", units="N-m-C", source="pytest"),
        nodes=(
            SceneNode(name="A", x=0.0, y=0.0, z=0.0),
            SceneNode(name="B", x=4.0, y=0.0, z=0.0),
            SceneNode(name="C", x=4.0, y=3.0, z=0.0),
        ),
        frames=(
            SceneFrame(name="F1", start_node="A", end_node="B", section_name="R1", material="Q235"),
        ),
        areas=(
            SceneArea(name="A1", points=("A", "B", "C"), section_name="Slab"),
        ),
        restraints=(
            SceneRestraint(node="A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True),
        ),
    )


def test_threejs_backend_is_registered():
    assert "threejs" in available_backends()


def test_threejs_backend_exports_stable_scene_json():
    data = get_backend("threejs").export_data(_sample_scene())

    assert data["schema"] == "pysap2000.threejs.scene.v1"
    assert data["version"] == 1
    assert data["metadata"]["modelName"] == "Viewer Sample"
    assert data["counts"] == {"nodes": 3, "frames": 1, "areas": 1, "restraints": 1}
    assert data["bounds"]["min"] == [0.0, 0.0, 0.0]
    assert data["bounds"]["max"] == [4.0, 3.0, 0.0]
    assert data["frames"][0]["vertices"] == [[0.0, 0.0, 0.0], [4.0, 0.0, 0.0]]
    assert data["areas"][0]["vertices"] == [[0.0, 0.0, 0.0], [4.0, 0.0, 0.0], [4.0, 3.0, 0.0]]
    assert data["restraints"][0]["kind"] == "fixed"


def test_threejs_data_exports_client_viewer_contract():
    data = get_backend("threejs").export_data(_sample_scene(), solid=True)

    assert data["mode"] == "solid"
    assert data["viewer"] == {
        "upAxis": "z",
        "geometryStrategy": "profile-extrusion",
        "defaultMode": "solid",
        "layers": {
            "nodes": True,
            "frames": True,
            "areas": True,
            "restraints": True,
        },
        "features": {
            "selection": True,
            "propertiesPanel": True,
            "modeToggle": True,
        },
    }


def test_threejs_backend_writes_static_viewer(tmp_path):
    result = get_backend("threejs").export(_sample_scene(), output_dir=tmp_path)

    assert result.index_path == tmp_path / "index.html"
    assert result.scene_path == tmp_path / "scene.json"
    assert result.assets_dir == tmp_path / "assets"
    assert result.index_path.exists()
    assert result.scene_path.exists()
    assert (result.assets_dir / "viewer.js").exists()
    assert (result.assets_dir / "three.module.min.js").exists()

    index_html = result.index_path.read_text(encoding="utf-8")
    viewer_js = (result.assets_dir / "viewer.js").read_text(encoding="utf-8")
    scene_data = json.loads(result.scene_path.read_text(encoding="utf-8"))
    inline_scene = re.search(
        r'<script id="scene-data" type="application/json">(.*?)</script>',
        index_html,
        flags=re.DOTALL,
    )

    assert "scene.json" in index_html
    assert inline_scene is not None
    assert json.loads(inline_scene.group(1))["schema"] == "pysap2000.threejs.scene.v1"
    assert "https://" not in index_html
    assert "https://" not in viewer_js
    assert "mountPySap2000Viewer" in viewer_js
    assert "window.PySap2000Viewer" in viewer_js
    assert scene_data["schema"] == "pysap2000.threejs.scene.v1"


def test_legacy_web_exporter_uses_threejs_viewer(tmp_path):
    model = Model3D(model_name="Legacy Model", units="N-m-C")
    model.add_element(
        FrameElement3D(
            name="1",
            point_i=Point3D(0.0, 0.0, 0.0),
            point_j=Point3D(2.0, 0.0, 0.0),
            section_name="R1",
            section_type="RECT",
            section_params={"t3": 0.3, "t2": 0.2},
        )
    )

    output_path = tmp_path / "legacy.html"
    returned = WebExporter().export(model, str(output_path))

    assert returned == str(output_path)
    assert output_path.exists()
    assert (tmp_path / "scene.json").exists()
    assert (tmp_path / "assets" / "viewer.js").exists()


def test_legacy_web_helpers_are_importable():
    from PySap2000.visualization.web import MeshGenerator
    from PySap2000.visualization.web.gltf_exporter import GLTFExporter

    assert MeshGenerator.__name__ == "MeshGenerator"
    assert GLTFExporter.__name__ == "GLTFExporter"


def test_threejs_assets_are_declared_for_packaging():
    root = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    packages = pyproject["tool"]["setuptools"]["packages"]
    package_data = pyproject["tool"]["setuptools"]["package-data"]["PySap2000"]
    manifest = (root / "MANIFEST.in").read_text(encoding="utf-8")

    assert "PySap2000.visualization.web.assets" in packages
    assert "visualization/web/assets/*" in package_data
    assert "recursive-include visualization/web/assets *" in manifest
    assert "prune visualization" not in manifest
