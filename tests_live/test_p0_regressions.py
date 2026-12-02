"""P0 verification in an owned SAP2000 instance only."""
import pytest
from PySap2000.structure_core import Area, Material, Point
from PySap2000.section.area_section import AreaSection
from PySap2000.area.property import get_area_property_type
from PySap2000.point.local_axes import (get_point_local_axes_advanced,
                                       set_point_local_axes_advanced)


def test_area_type_and_advanced_axes(live_app, live_model, record_native):
    m = live_model
    record_native("version", m.GetVersion())
    assert live_app.create_object(Material(name="P0MAT", e=2e8, u=.3, a=1.2e-5, w=76.98)) == 0
    assert live_app.create_object(AreaSection(name="P0SHELL", material="P0MAT",
        membrane_thickness=.2, bending_thickness=.2)) == 0
    for name, x, y in [("A",0,0),("B",2,0),("C",2,2),("D",0,2)]:
        assert live_app.create_object(Point(no=name,x=x,y=y)) == 0
    assert live_app.create_object(Area(no="SLAB",points=["A","B","C","D"],section="P0SHELL")) == 0
    record_native("area_assignment", m.AreaObj.GetProperty("SLAB"))
    record_native("area_property_type", m.PropArea.GetTypeOAPI("P0SHELL"))
    assert get_area_property_type(m,"SLAB") == 1
    assert set_point_local_axes_advanced(m,"A",True,3,"Global",(1,2),("A","B"),
        (1.,0.,0.),12,3,"Global",(2,3),("A","C"),(0.,1.,0.))[-1] == 0
    raw = m.PointObj.GetLocalAxesAdvanced("A")
    record_native("point_advanced_axes", raw)
    record_native("point_advanced_axes_types", [type(v).__name__ for v in raw])
    value = get_point_local_axes_advanced(m,"A")
    assert value["active"] is True
    assert value["axvec"] == pytest.approx((1.,0.,0.))
    assert value["plvec"] == pytest.approx((0.,1.,0.))
    assert value["axdir"] == tuple(raw[3])
    assert value["axpt"] == tuple(raw[4])
    assert value["pldir"] == tuple(raw[9])


def test_strict_write_failure_on_owned_model(live_model, monkeypatch):
    from PySap2000 import config
    from PySap2000.area.mass import set_area_mass
    from PySap2000.exceptions import COMError
    monkeypatch.setattr(config, "strict_mode", False)
    assert set_area_mass(live_model, "MISSING_AREA", 1.) != 0
    monkeypatch.setattr(config, "strict_mode", True)
    with pytest.raises(COMError): set_area_mass(live_model, "MISSING_AREA", 1.)


@pytest.mark.parametrize("density", [7850., 50., 0.])
def test_material_usage_in_native_units(live_app, live_model, record_native, density):
    from PySap2000.structure_core import Frame, Cable
    from PySap2000.section.frame_section import FrameSection, FrameSectionType
    from PySap2000.section.cable_section import CableSection
    from PySap2000.statistics import SteelUsage, CableUsage
    from PySap2000.global_parameters.units import Units, UnitSystem
    m = live_model
    assert Units.set_present_units(m, UnitSystem.N_M_C) == 0
    assert live_app.create_object(Material(name="MASSMAT", e=2e11, u=.3, a=1e-5, m=density)) == 0
    assert m.PropMaterial.SetWeightAndMass("MASSMAT", 2, density) == 0
    assert live_app.create_object(FrameSection(name="RECT",material="MASSMAT",
        property_type=FrameSectionType.RECTANGULAR,height=.1,width=.1)) == 0
    assert live_app.create_object(CableSection(name="CAB",material="MASSMAT",area=.01)) == 0
    for name,x in [("A",0),("B",10)]:
        assert live_app.create_object(Point(no=name,x=x)) == 0
    assert live_app.create_object(Frame(no="F",start_point="A",end_point="B",section="RECT")) == 0
    assert live_app.create_object(Cable(no="C",start_point="A",end_point="B",section="CAB")) == 0
    record_native("usage_density_"+str(density),m.PropMaterial.GetWeightAndMass("MASSMAT"))
    record_native("usage_frame_connectivity", m.DatabaseTables.GetTableForDisplayArray("Connectivity - Frame",[],"",0,[],0,[]))
    record_native("usage_cable_connectivity", m.DatabaseTables.GetTableForDisplayArray("Connectivity - Cable",[],"",0,[],0,[]))
    record_native("usage_frame_assignments", m.DatabaseTables.GetTableForDisplayArray("Frame Section Assignments",[],"",0,[],0,[]))
    record_native("usage_cable_assignments", m.DatabaseTables.GetTableForDisplayArray("Cable Section Assignments",[],"",0,[],0,[]))
    assert Units.set_present_units(m, UnitSystem.KN_M_C) == 0
    assert SteelUsage.calculate(m).total == pytest.approx(.1*density)
    assert CableUsage.calculate(m).total == pytest.approx(.1*density)
    assert Units.get_present_units(m) == UnitSystem.KN_M_C


def test_state_write_readbacks(live_app, live_model, record_native):
    from PySap2000.structure_core.area import (AreaMeshType, AreaThicknessType,
        AreaOffsetType, AreaSpringType, AreaSpringLocalOneType, PlaneRefVectorOption)
    from PySap2000.section.cable_section import CableSection
    from PySap2000.section.link_section import LinkSection, LinkSectionType
    from PySap2000.structure_core import Cable, Link
    from PySap2000.com_helper import com_ret
    from PySap2000.global_parameters.units import Units, UnitSystem
    m=live_model
    assert Units.set_present_units(m,UnitSystem.N_M_C)==0
    mat=Material(name="MAT",e=2e11,u=.3,a=1e-5,m=7850.)
    assert live_app.create_object(mat)==0
    assert live_app.create_object(AreaSection(name="SHELL",material="MAT",membrane_thickness=.2,bending_thickness=.2))==0
    for name,x,y in [("A",0,0),("B",2,0),("C",2,2),("D",0,2)]:
        assert live_app.create_object(Point(no=name,x=x,y=y))==0
    area=Area(no="SLAB",points=["A","B","C","D"],section="SHELL")
    assert live_app.create_object(area)==0
    assert area.set_property(m,"SHELL")==0
    assert area.section==m.AreaObj.GetProperty("SLAB")[0]
    assert com_ret(area.set_thickness(m,AreaThicknessType.BY_POINT,"",1.,[.25]*4))==0
    assert list(area.thickness)==pytest.approx(m.AreaObj.GetThickness("SLAB")[3])
    assert area.set_local_axes(m,390.)==0
    assert area.local_axis_angle==m.AreaObj.GetLocalAxes("SLAB")[0]
    assert com_ret(area.set_local_axes_advanced(m,True,31,PlaneRefVectorOption.USER_VECTOR,
        pl_vect=(1.,0.,0.)))==0
    assert area.local_axes_advanced.pl_vect==tuple(m.AreaObj.GetLocalAxesAdvanced("SLAB")[6])
    assert area.set_auto_mesh(m,AreaMeshType.MESH_BY_NUMBER,n1=3,n2=4)==0
    assert area.auto_mesh.n1==m.AreaObj.GetAutoMesh("SLAB")[1]
    assert com_ret(area.set_modifiers(m,[.8]*10))==0
    assert area.modifiers==list(m.AreaObj.GetModifiers("SLAB")[0])
    assert area.delete_modifiers(m)==0
    assert area.modifiers==[1.]*10
    assert area.set_mass(m,10.)==0
    assert area.set_mass(m,2.,replace=False)==0
    assert area.mass_per_area==pytest.approx(12.)
    assert area.delete_mass(m)==0 and area.mass_per_area==0.
    assert area.set_material_overwrite(m,"MAT")==0
    assert area.set_mat_temp(m,25.)==0
    assert com_ret(area.set_offsets(m,AreaOffsetType.BY_POINT,"",1.,[.02]*4))==0
    assert com_ret(area.set_spring(m,AreaSpringType.SIMPLE_SPRING,100.,
        local_one_type=AreaSpringLocalOneType.NORMAL_TO_FACE))==0
    record_native("area_springs",m.AreaObj.GetSpring("SLAB"))
    assert len(area.springs)==1
    from PySap2000.area.spring import get_area_spring
    assert get_area_spring(m,"SLAB")[0].stiffness==pytest.approx(100.)
    assert area.delete_spring(m)==0 and area.springs==[]
    assert area.set_edge_constraint(m,True)==0 and area.edge_constraint is True
    assert m.GroupDef.SetGroup("P0_GROUP")==0
    assert area.set_group_assign(m,"P0_GROUP")==0 and "P0_GROUP" in area.groups
    from PySap2000.structure_core.area import ItemType
    group_target=Area(no="P0_GROUP",section="CACHED")
    assert group_target.set_property(m,"SHELL",ItemType.GROUP)==0
    assert group_target.section=="CACHED"
    assert m.AreaObj.GetProperty("SLAB")[0]=="SHELL"
    assert area.set_group_assign(m,"P0_GROUP",remove=True)==0 and "P0_GROUP" not in area.groups
    assert area.set_selected(m,True)==0 and area.selected is True
    assert area.set_guid(m,"")==0 and area.guid
    assert area.change_name(m,"SLAB_RENAMED")==0 and area.no=="SLAB_RENAMED"
    point=Point(no="A")
    assert point.set_selected(m,True)==0 and point.selected is True
    assert point.set_guid(m,"")==0 and point.guid
    assert mat.set_mass(m,50.)==0 and mat.m==pytest.approx(50.)
    assert mat.set_weight(m,9806.65)==0
    assert (mat.w,mat.m)==pytest.approx(m.PropMaterial.GetWeightAndMass("MAT")[:2])
    assert mat.set_isotropic(m,1e11,.25,1e-5)==0
    assert mat.g==pytest.approx(m.PropMaterial.GetMPIsotropic("MAT")[3])
    cable_section=CableSection(name="CAB",material="MAT",area=.01)
    assert live_app.create_object(cable_section)==0
    assert com_ret(cable_section.set_modifiers(m,2.,3.,4.))==0
    assert cable_section.mass_modifier==3.
    cable=Cable(no="CB",start_point="A",end_point="B",section="CAB")
    assert live_app.create_object(cable)==0
    assert cable.set_section(m,"CAB")==0
    assert cable.set_guid(m,"")==0 and cable.guid
    assert cable.set_cable_data(m,cable_type=5,num_segs=4,value=1000.)==0
    record_native("cable_state",m.CableObj.GetCableData("CB"))
    assert cable.cable_value==pytest.approx(m.CableObj.GetCableData("CB")[6][2])
    link_section=LinkSection(name="LIN",section_type=LinkSectionType.LINEAR,
        dof=[True]*6, fixed=[False]*6, stiffness=[1000.]*6, damping=[0.]*6)
    assert live_app.create_object(link_section)==0
    link=Link(no="LK",start_point="A",end_point="B",property_name="LIN")
    assert live_app.create_object(link)==0
    assert link.set_property(m,"LIN")==0
    assert link.set_local_axes(m,30.)==0
    assert link.set_guid(m,"")==0 and link.guid
    assert link.set_property_fd(m,None)==0
    assert link.fd_property_name is None


def test_empty_usage_is_zero(live_model, record_native):
    from PySap2000.statistics import SteelUsage, CableUsage
    record_native("empty_frame_names",live_model.FrameObj.GetNameList(0,[]))
    record_native("empty_cable_names",live_model.CableObj.GetNameList(0,[]))
    assert SteelUsage.calculate(live_model).total==0.
    assert CableUsage.calculate(live_model).total==0.
    assert SteelUsage.calculate(live_model,frame_names=[]).total==0.
    assert CableUsage.calculate(live_model,cable_names=[]).total==0.
