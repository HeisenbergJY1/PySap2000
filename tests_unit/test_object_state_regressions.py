"""Writes commit Python state only after success and complete refresh."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from PySap2000 import config
from PySap2000.structure_core import Area, Cable, Link, Material, Point
from PySap2000.structure_core.area import AreaThicknessType, AreaMeshType, AreaOffsetType
from PySap2000.section.cable_section import CableSection
from PySap2000.exceptions import COMError

CASES = [
    (Area(no="A", section="OLD"), "AreaObj", "SetProperty", "set_property", ("NEW",)),
    (Area(no="A"), "AreaObj", "SetThickness", "set_thickness", (AreaThicknessType(0),"",1.,[.2]*4)),
    (Area(no="A"), "AreaObj", "SetLocalAxes", "set_local_axes", (30.,)),
    (Area(no="A"), "AreaObj", "SetLocalAxesAdvanced", "set_local_axes_advanced", (True,)),
    (Area(no="A"), "AreaObj", "SetAutoMesh", "set_auto_mesh", (AreaMeshType(1),)),
    (Area(no="A"), "AreaObj", "SetModifiers", "set_modifiers", ([.8]*10,)),
    (Area(no="A"), "AreaObj", "DeleteModifiers", "delete_modifiers", ()),
    (Area(no="A",mass_per_area=7.), "AreaObj", "SetMass", "set_mass", (2.,)),
    (Area(no="A",mass_per_area=7.), "AreaObj", "DeleteMass", "delete_mass", ()),
    (Area(no="A"), "AreaObj", "SetMaterialOverwrite", "set_material_overwrite", ("MAT",)),
    (Area(no="A"), "AreaObj", "SetMatTemp", "set_mat_temp", (22.,)),
    (Area(no="A"), "AreaObj", "SetOffsets", "set_offsets", (AreaOffsetType(0),"",1.,[.1]*4)),
    (Area(no="A"), "AreaObj", "DeleteSpring", "delete_spring", ()),
    (Area(no="A"), "AreaObj", "SetEdgeConstraint", "set_edge_constraint", (True,)),
    (Area(no="A"), "AreaObj", "SetSelected", "set_selected", (True,)),
    (Area(no="A",guid="OLD"), "AreaObj", "SetGUID", "set_guid", ("",)),
    (Cable(no="C",section="OLD"), "CableObj", "SetProperty", "set_section", ("NEW",)),
    (Cable(no="C",guid="OLD"), "CableObj", "SetGUID", "set_guid", ("",)),
    (Cable(no="C"), "CableObj", "SetCableData", "set_cable_data", (None,4,)),
    (Link(no="L",property_name="OLD"), "LinkObj", "SetProperty", "set_property", ("NEW",)),
    (Link(no="L",guid="OLD"), "LinkObj", "SetGUID", "set_guid", ("",)),
    (Link(no="L"), "LinkObj", "SetLocalAxes", "set_local_axes", (30.,)),
    (Link(no="L"), "LinkObj", "SetPropertyFD", "set_property_fd", ("NEW",)),
    (Material(name="M",w=7.), "PropMaterial", "SetWeightAndMass", "set_weight", (20.,)),
    (Material(name="M",m=7.), "PropMaterial", "SetWeightAndMass", "set_mass", (20.,)),
    (Material(name="M",e=7.), "PropMaterial", "SetMPIsotropic", "set_isotropic", (20.,.25,)),
    (Point(no="P"), "PointObj", "SetSelected", "set_selected", (True,)),
    (Point(no="P",guid="OLD"), "PointObj", "SetGUID", "set_guid", ("",)),
    (CableSection(name="C"), "PropCable", "SetModifiers", "set_modifiers", (2.,3.,4.)),
]


@pytest.mark.parametrize("case", CASES, ids=lambda c:c[0].__class__.__name__+"."+c[3])
@pytest.mark.parametrize("failure", [7, RuntimeError("native failure")])
@pytest.mark.parametrize("strict", [False, True])
def test_failed_write_preserves_all_fields(case,failure,strict,monkeypatch):
    monkeypatch.setattr(config,"strict_mode",strict)
    original,interface,native,method,args=case
    obj=deepcopy(original)
    before=deepcopy(vars(obj))
    api=Mock();model=SimpleNamespace(**{interface:api})
    if isinstance(failure,Exception): getattr(api,native).side_effect=failure
    else: getattr(api,native).return_value=failure
    if strict or isinstance(failure,Exception):
        with pytest.raises((COMError,RuntimeError)): getattr(obj,method)(model,*args)
    else: assert getattr(obj,method)(model,*args)==failure
    assert vars(obj)==before


def test_append_mass_reads_effective_value():
    obj=Area(no="A",mass_per_area=10.)
    api=Mock();api.SetMass.return_value=0;api.GetMass.return_value=(12.,0)
    assert obj.set_mass(SimpleNamespace(AreaObj=api),2.,replace=False)==0
    assert obj.mass_per_area==12.


def test_group_scope_does_not_replace_individual_cached_state():
    from PySap2000.structure_core.area import ItemType
    obj=Area(no="GROUP",section="OLD")
    api=Mock();api.SetProperty.return_value=0
    obj.set_property(SimpleNamespace(AreaObj=api),"REQUESTED",ItemType.GROUP)
    assert obj.section=="OLD"
    api.GetProperty.assert_not_called()


@pytest.mark.parametrize("cls,interface",[(Point,"PointObj"),(Area,"AreaObj"),(Cable,"CableObj"),(Link,"LinkObj")])
def test_generated_guid_readback(cls,interface):
    obj=cls(no="A",guid="OLD")
    api=Mock();api.SetGUID.return_value=0;api.GetGUID.return_value=("GENERATED",0)
    obj.set_guid(SimpleNamespace(**{interface:api}),"")
    assert obj.guid=="GENERATED"


@pytest.mark.parametrize("strict",[False,True])
def test_readback_failure_marks_completed_write_and_preserves_state(strict,monkeypatch):
    monkeypatch.setattr(config,"strict_mode",strict)
    obj=Area(no="A",mass_per_area=10.)
    api=Mock();api.SetMass.return_value=0;api.GetMass.return_value=(0.,8)
    with pytest.raises(COMError) as raised: obj.set_mass(SimpleNamespace(AreaObj=api),2.,False)
    assert obj.mass_per_area==10.
    assert raised.value.details["write_completed"] is True
    assert raised.value.details["completed_steps"]


def test_area_spring_reads_native_split_vector_arrays():
    from PySap2000.structure_core.area import AreaSpringType
    obj=Area(no="A")
    api=Mock()
    api.SetSpring.return_value=([1.,2.,3.],0)
    api.GetSpring.return_value=(1,[1],[100.],[1],[""],[-1],[3],[3],[True],
                                [1.],[2.],[3.],["Global"],[15.],0)
    obj.set_spring(SimpleNamespace(AreaObj=api),AreaSpringType.SIMPLE_SPRING,100.)
    assert obj.springs[0].vector == (1.,2.,3.)
    assert obj.springs[0].angle == 15.


def test_area_group_empty_read_clears_cached_memberships():
    obj=Area(no="A",groups=["OLD"])
    api=Mock();api.GetGroupAssign.return_value=(0,[],0)
    assert obj.get_group_assign(SimpleNamespace(AreaObj=api))==[]
    assert obj.groups==[]


def test_area_modifier_setter_keeps_integer_return_type():
    obj=Area(no="A")
    api=Mock();api.SetModifiers.return_value=([.8]*10,0);api.GetModifiers.return_value=([.8]*10,0)
    result=obj.set_modifiers(SimpleNamespace(AreaObj=api),[.8]*10)
    assert type(result) is int and result==0


def test_thickness_state_keeps_enum_and_list_fields():
    obj=Area(no="A")
    api=Mock();api.SetThickness.return_value=([.2]*4,0)
    api.GetThickness.return_value=(2,"",0.,(.2,)*4,0)
    obj.set_thickness(SimpleNamespace(AreaObj=api),AreaThicknessType.BY_POINT,"",1.,[.2]*4)
    assert isinstance(obj.thickness_type,AreaThicknessType)
    assert isinstance(obj.thickness,list)


def test_link_advanced_axes_refreshes_flags():
    obj=Link(no="L")
    api=Mock();api.SetLocalAxesAdvanced.return_value=([1,2],[],[],[],[],[],0)
    api.GetLocalAxes.return_value=(12.,True,0)
    obj.set_local_axes_advanced(SimpleNamespace(LinkObj=api),True)
    assert obj.advanced_axes is True and obj.local_axis_angle==12.
