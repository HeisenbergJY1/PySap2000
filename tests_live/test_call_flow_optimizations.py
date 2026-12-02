"""Call/data-flow changes exercised against an owned SAP2000 model."""
import pytest

from PySap2000.global_parameters.units import Units, UnitSystem
from PySap2000.section.frame_section import FrameSection, FrameSectionType
from PySap2000.structure_core import Frame, Material, Point


def test_mixed_creation_light_reads_and_weight_batch(live_app, live_model, record_native):
    model=live_model
    record_native("call_flow_version",model.GetVersion())
    assert Units.set_present_units(model,UnitSystem.N_M_C)==0
    assert live_app.create_object(Material(name="FLOWMAT",e=2e11,u=.3,a=1e-5,m=50.))==0
    assert model.PropMaterial.SetWeightAndMass("FLOWMAT",2,50.)==0
    assert live_app.create_object(FrameSection(name="FLOWS",material="FLOWMAT",property_type=FrameSectionType.RECTANGULAR,height=.1,width=.1))==0
    objects=[]
    for i in range(41):
        objects.append(Point(no=f"P{i}",x=float(i),y=float(i%2)))
        if i:
            objects.append(Frame(no=f"F{i}",start_point=f"P{i-1}",end_point=f"P{i}",section="FLOWS"))
    result=live_app.create_objects(objects)
    assert result.created==81 and result.failed==0
    assert live_app.create_objects([Frame(no="F1",start_point="P0",end_point="P1",section="FLOWS")]).skipped==1
    basic=Frame.get_basic(model,"F1")
    assert (basic.start_point,basic.end_point,basic.section)==("P0","P1","FLOWS")
    assert basic.length is None
    full=Frame.get_by_name(model,"F1",calculate_weight=False)
    assert full.length==pytest.approx(2**.5,abs=1e-12)
    assert Units.set_present_units(model,UnitSystem.KN_MM_C)==0
    frames=[Frame(no=f"F{i}") for i in range(1,41)]
    weights=Frame.calculate_weights_batch(model,frames)
    record_native("call_flow_weights", weights)
    record_native("call_flow_connectivity", model.DatabaseTables.GetTableForDisplayArray("Connectivity - Frame",[],"",0,[],0,[]))
    assert all(value==pytest.approx(.5*2**.5, rel=1e-5) for value in weights.values())
    assert all(frame.weight==weights[str(frame.no)] for frame in frames)
    assert Units.get_present_units(model)==UnitSystem.KN_MM_C
    record_native("call_flow_basic",{"start":basic.start_point,"end":basic.end_point,"section":basic.section,"length":full.length,"mass_kg":weights["F1"]})


def test_scene_snapshot_and_result_read_scope(live_app,live_model,tmp_path,record_native):
    from PySap2000.visualization import extract_scene
    from PySap2000.results import result_read_scope, PointResults, FrameResults
    from PySap2000.results.setup import get_output_selection_state
    from PySap2000.loads import set_point_load_force
    from PySap2000.file import save
    m=live_model
    assert Units.set_present_units(m,UnitSystem.KN_M_C)==0
    assert live_app.create_object(Material(name="MAT",e=2e8,u=.3,a=1e-5,w=76.98))==0
    assert live_app.create_object(FrameSection(name="RECT",material="MAT",property_type=FrameSectionType.RECTANGULAR,height=.3,width=.2))==0
    assert live_app.create_objects([Point(no="A"),Point(no="B",x=3),Frame(no="F",start_point="A",end_point="B",section="RECT")]).created==3
    assert m.PointObj.SetRestraint("A",[True]*6)[-1]==0
    assert m.LoadPatterns.SetSelfWTMultiplier("DEAD",0.)==0
    assert set_point_load_force(m,"B","DEAD",[0,0,-10,0,0,0])==0
    scene=extract_scene(m)
    record_native("snapshot_issues",[{"kind":i.kind,"name":i.name,"reason":i.reason} for i in scene.metadata.issues])
    assert len(scene.frames)==1 and len(scene.nodes)==2
    assert scene.frames[0].section_name=="RECT" and scene.frames[0].material=="MAT"
    assert scene.node_map["B"]==pytest.approx((3,0,0))
    assert len(scene.restraints)==1 and scene.restraints[0].node=="A"
    assert scene.metadata.complete
    assert Units.get_present_units(m)==UnitSystem.KN_M_C
    assert save(m,str(tmp_path/"flow-cantilever.sdb"))==0
    assert live_app.calculate(case_names=["DEAD"])==0
    before=get_output_selection_state(m)
    with result_read_scope(m,load_cases=["DEAD"]):
        displacements=PointResults(m).get_displacement("B",load_case="DEAD")
        forces=FrameResults(m).forces("F")
        assert displacements and displacements.u3<0
        assert forces and max(abs(row.v2) for row in forces)==pytest.approx(10.)
        assert displacements.metadata.unit_system==UnitSystem.KN_M_C
    assert get_output_selection_state(m)==before
    record_native("result_scope",{"displacement":displacements.u3,"forces":len(forces),"selection_restored":True})
