"""Real PyVista mesh equality and per-build work counts (optional dependency)."""
import pytest

pv=pytest.importorskip("pyvista")
np=pytest.importorskip("numpy")
from PySap2000.visualization.backends import pyvista_backend as backend_module
from PySap2000.visualization.backends.pyvista_backend import PyVistaBackend
from PySap2000.visualization.scene import Scene3D, SceneNode, SceneFrame, SceneArea, SectionDefinition


def scene(count=12,width=.1):
    nodes=tuple(SceneNode(f"n{i}",float(i),0.,0.) for i in range(count+1))
    return Scene3D(nodes=nodes,frames=tuple(SceneFrame(f"f{i}",f"n{i}",f"n{i+1}","R") for i in range(count)),section_catalog={"R":SectionDefinition("R","Rect",{"height":.2,"width":width})})


def test_frame_mesh_profiles_built_once_and_meshes_merged_once(monkeypatch):
    backend=PyVistaBackend()
    original_profile=backend_module.frame_profile_shapes
    calls=[]
    def profile(*args,**kwargs):
        calls.append(args)
        return original_profile(*args,**kwargs)
    monkeypatch.setattr(backend_module,"frame_profile_shapes",profile)
    original_merge=pv.PolyData.merge
    merges=[]
    def merge(self,*args,**kwargs):
        merges.append(args)
        return original_merge(self,*args,**kwargs)
    monkeypatch.setattr(pv.PolyData,"merge",merge)
    mesh=backend.build_frame_solid_mesh(scene())
    assert mesh.n_cells>0
    assert len(calls)==1
    assert len(merges)<=1


def test_mesh_matches_previous_merge_and_cache_does_not_survive_build():
    backend=PyVistaBackend()
    data=scene(6)
    node_map=backend_module.scene_node_map(data)
    parts=[]
    for frame in data.frames:
        for shape in backend_module.frame_profile_shapes(frame,data.section_catalog[frame.section_name]):
            parts.append(backend._extrude_profile(shape["outer"],node_map[frame.start_node],node_map[frame.end_node]))
    expected=parts[0]
    for part in parts[1:]: expected=expected.merge(part)
    actual=backend.build_frame_solid_mesh(data)
    assert actual.n_points==expected.n_points and actual.n_cells==expected.n_cells
    assert actual.bounds==pytest.approx(expected.bounds)
    assert actual.volume==pytest.approx(expected.volume)
    changed=backend.build_frame_solid_mesh(scene(6,width=.4))
    assert changed.volume>actual.volume


def test_area_mesh_matches_previous_merge(monkeypatch):
    backend=PyVistaBackend()
    data=Scene3D(nodes=tuple(SceneNode(str(i),float(i%3),float(i//3),0) for i in range(6)),areas=(SceneArea("a",("0","1","4","3")),SceneArea("b",("1","2","5","4"))))
    original=pv.PolyData.merge
    calls=[]
    def merge(self,*args,**kwargs):
        calls.append(1)
        return original(self,*args,**kwargs)
    monkeypatch.setattr(pv.PolyData,"merge",merge)
    result=backend.build_area_mesh(data)
    assert result.area==pytest.approx(2.) and result.n_cells==4
    assert len(calls)<=1



def test_equal_inline_definitions_share_one_profile_per_build(monkeypatch):
    data = scene()
    inline = Scene3D(nodes=data.nodes, frames=tuple(
        SceneFrame(f.name, f.start_node, f.end_node, section_type="Rect",
                   section_parameters={"width": .1, "height": .2}) for f in data.frames))
    original = backend_module.frame_profile_shapes
    calls = []
    def profile(*args):
        calls.append(args)
        return original(*args)
    monkeypatch.setattr(backend_module, "frame_profile_shapes", profile)
    mesh = PyVistaBackend().build_frame_solid_mesh(inline)
    assert mesh.n_cells > 0
    assert len(calls) == 1


def test_frame_and_cable_with_same_section_name_use_typed_catalog_entries(monkeypatch):
    data = Scene3D(
        nodes=(SceneNode("a", 0, 0, 0), SceneNode("b", 1, 0, 0), SceneNode("c", 2, 0, 0)),
        frames=(
            SceneFrame("same", "a", "b", "R", "Rect", object_kind="frame"),
            SceneFrame("same", "b", "c", "R", "Circle", object_kind="cable"),
        ),
        section_catalog={
            ("frame", "R"): SectionDefinition("R", "Rect", {"width": .2, "height": .3}),
            ("cable", "R"): SectionDefinition("R", "Circle", {"diameter": .1}),
        },
    )
    original = backend_module.frame_profile_shapes
    types = []
    def profile(frame, section=None):
        types.append(section.section_type)
        return original(frame, section)
    monkeypatch.setattr(backend_module, "frame_profile_shapes", profile)
    mesh = PyVistaBackend().build_frame_solid_mesh(data)
    assert mesh.n_cells > 0
    assert types == ["Rect", "Circle"]
