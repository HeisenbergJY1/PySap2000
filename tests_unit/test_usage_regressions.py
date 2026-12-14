"""Material quantity calculations under native table return variants."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from PySap2000.statistics import SteelUsage, CableUsage
from PySap2000.global_parameters.units import UnitSystem
from PySap2000.exceptions import COMError


def usage_model(kind="Frame", shape=6, density=7850.):
    model = SimpleNamespace()
    model.GetPresentUnits = Mock(return_value=int(UnitSystem.KN_M_C))
    model.SetPresentUnits = Mock(return_value=0)
    obj = Mock()
    obj.GetNameList.return_value = (1, ["OBJ"], 0)
    setattr(model, kind+"Obj", obj)
    assignment = "Frame Section Assignments" if kind == "Frame" else "Cable Section Assignments"
    connectivity = "Connectivity - " + kind
    sect_field = "AnalSect" if kind == "Frame" else "CableSect"
    tables = {connectivity: ([kind,"Length"],["OBJ","10"]),
              assignment: ([kind,sect_field,"MatProp"],["OBJ","SEC","Default"])}
    db = Mock()
    db.GetAvailableTables.return_value = (2,list(tables),list(tables),[1,1],0)
    def read(key,*args):
        fields,values=tables[key]
        payload=(1, fields,1,values,0)
        return ([],)+payload if shape==6 else payload
    db.GetTableForDisplayArray.side_effect=read
    model.DatabaseTables=db
    model.PropFrame=Mock()
    model.PropFrame.GetSectProps.return_value=(.01,)+ (0.,)*11+(0,)
    model.PropFrame.GetTypeOAPI.return_value=(8,0)
    model.PropFrame.GetRectangle.return_value=("", "MAT",.1,.1,0,"","",0)
    model.PropCable=Mock()
    model.PropCable.GetProp.return_value=("MAT",.01,0,"","",0)
    model.PropMaterial=Mock()
    model.PropMaterial.GetTypeOAPI.return_value=(1,0,0)
    model.PropMaterial.GetWeightAndMass.return_value=(density*.00980665,density/1000,0)
    model.tables=tables
    return model


@pytest.mark.parametrize("cls,kind",[(SteelUsage,"Frame"),(CableUsage,"Cable")])
@pytest.mark.parametrize("shape",[5,6])
@pytest.mark.parametrize("density",[7850.,50.,0.])
def test_usage_native_shapes_units_and_density(cls,kind,shape,density):
    model=usage_model(kind,shape,density)
    result=cls.calculate(model,group_by="material")
    assert result.total == pytest.approx(.01*10*density)
    assert result.by_material == {"MAT":pytest.approx(.01*10*density)}
    model.SetPresentUnits.assert_not_called()


@pytest.mark.parametrize("cls,kind",[(SteelUsage,"Frame"),(CableUsage,"Cable")])
def test_unit_read_failure_aborts_before_table_read(cls,kind):
    model=usage_model(kind)
    model.GetPresentUnits.side_effect=RuntimeError("unit read failed")
    with pytest.raises(COMError): cls.calculate(model)
    model.DatabaseTables.GetTableForDisplayArray.assert_not_called()


@pytest.mark.parametrize("cls,kind",[(SteelUsage,"Frame"),(CableUsage,"Cable")])
@pytest.mark.parametrize("failure",["table","section","material","field","row"])
def test_required_data_failure_is_visible_without_unit_changes(cls,kind,failure):
    model=usage_model(kind)
    if failure=="table": model.DatabaseTables.GetTableForDisplayArray.side_effect=RuntimeError("missing")
    if failure=="section":
        model.PropFrame.GetSectProps.return_value=(0.,3)
        model.PropCable.GetProp.return_value=("MAT",.01,0,"","",3)
    if failure=="material": model.PropMaterial.GetWeightAndMass.return_value=(0.,0.,6)
    if failure=="field": model.tables["Connectivity - "+kind]=([kind,"Bad"],["OBJ","10"])
    if failure=="row": model.tables["Connectivity - "+kind]=([kind,"Length"],[])
    with pytest.raises(COMError) as raised: cls.calculate(model)
    assert "operation" in raised.value.details
    assert "object" in raised.value.details
    model.SetPresentUnits.assert_not_called()


@pytest.mark.parametrize("cls,kind,argument",[(SteelUsage,"Frame","frame_names"),(CableUsage,"Cable","cable_names")])
def test_empty_selection_and_empty_model_are_zero(cls,kind,argument):
    model=usage_model(kind)
    assert cls.calculate(model, **{argument:[]}).total==0
    model.DatabaseTables.GetTableForDisplayArray.assert_not_called()
    getattr(model,kind+"Obj").GetNameList.return_value=(0,[],0)
    assert cls.calculate(model).total==0


def test_frame_material_override_precedes_section_material():
    model=usage_model()
    model.tables["Frame Section Assignments"][1][-1]="OVERRIDE"
    result=SteelUsage.calculate(model,group_by="material")
    assert result.by_material == {"OVERRIDE":pytest.approx(785.)}
    model.PropMaterial.GetTypeOAPI.assert_called_once_with("OVERRIDE")
    model.PropMaterial.GetWeightAndMass.assert_called_once_with("OVERRIDE")


@pytest.mark.parametrize("cls,kind,arg", [(SteelUsage, "Frame", "frame_names"), (CableUsage, "Cable", "cable_names")])
def test_usage_selection_is_by_distinct_names(cls, kind, arg):
    model = usage_model(kind)
    for selection in ("OBJ", iter(["OBJ", "OBJ"])):
        assert cls.calculate(model, **{arg: selection}).total == pytest.approx(785.)
    assert cls.calculate(None, **{arg: iter(())}).total == 0
    for invalid in (" ", [None], [False]):
        with pytest.raises((ValueError, TypeError)):
            cls.calculate(None, **{arg: invalid})
    with pytest.raises(COMError) as error:
        cls.calculate(model, **{arg: "MISSING"})
    assert error.value.details["object"] == ["MISSING"]
    model.SetPresentUnits.assert_not_called()
    if kind == "Cable":
        model.PropMaterial.GetTypeOAPI.assert_not_called()


@pytest.mark.parametrize("cls,kind",[(SteelUsage,"Frame"),(CableUsage,"Cable")])
def test_real_table_samples_replay_offline(cls,kind):
    import json
    from pathlib import Path
    sample=json.loads((Path(__file__).parent/"fixtures/sap2000_26_p0_responses.json").read_text())
    model=usage_model(kind)
    model.GetPresentUnits.return_value=int(UnitSystem.N_M_C)  # recorded native payload
    prefix="frame" if kind=="Frame" else "cable"
    raw_connectivity=sample["usage_"+prefix+"_connectivity"]
    raw_assignments=sample["usage_"+prefix+"_assignments"]
    object_name=raw_connectivity[4][raw_connectivity[2].index(kind)]
    getattr(model,kind+"Obj").GetNameList.return_value=(1,[object_name],0)
    def read(key,*args):
        return raw_connectivity if key.startswith("Connectivity") else raw_assignments
    model.DatabaseTables.GetTableForDisplayArray.side_effect=read
    model.PropMaterial.GetWeightAndMass.return_value=sample["usage_density_50.0"]
    assert cls.calculate(model).total==pytest.approx(5.)
