from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PySap2000.exceptions import COMError
from PySap2000.global_parameters.units import UnitSystem
from PySap2000.structure_core import Frame


def basic_model():
    return SimpleNamespace(FrameObj=SimpleNamespace(
        GetPoints=Mock(return_value=("A", "B", 0)),
        GetSection=Mock(return_value=("S", "", 0)),
    ))


def test_basic_frame_read_only_fetches_connectivity_and_section():
    model = basic_model()
    frame = Frame.get_basic(model, "F")
    assert (frame.no, frame.start_point, frame.end_point, frame.section) == ("F", "A", "B", "S")
    assert frame.length is None
    model.FrameObj.GetPoints.assert_called_once_with("F")
    model.FrameObj.GetSection.assert_called_once_with("F")


def test_basic_read_failure_does_not_partially_mutate_object():
    model = basic_model()
    model.FrameObj.GetSection.return_value = ("", "", 7)
    frame = Frame(no="F", start_point="old", section="old")
    with pytest.raises(COMError):
        frame._get(model, include_details=False, calculate_weight=False)
    assert (frame.start_point, frame.section) == ("old", "old")


def test_length_only_reads_coordinates_and_retains_precision():
    model = SimpleNamespace(PointObj=SimpleNamespace(GetCoordCartesian=Mock(side_effect=[(0.,0.,0.,0),(1.,1.,0.,0)])))
    frame = Frame(no="F", start_point="A", end_point="B")
    frame._calculate_length(model)
    assert frame.length == pytest.approx(2**0.5, abs=1e-14)
    assert model.PointObj.GetCoordCartesian.call_count == 2


def weight_model():
    tables = {
        "Connectivity - Frame": (["Frame", "Length"], ["F1", "10", "F2", "20"]),
        "Frame Section Assignments": (["Frame", "AnalSect", "MatProp"], ["F1", "S", "Default", "F2", "S", "Other"]),
    }
    def table(key, *args):
        fields, values = tables[key]
        return 1, fields, len(values)//len(fields), values, 0
    model = SimpleNamespace(
        GetPresentUnits=Mock(return_value=int(UnitSystem.KN_M_C)), SetPresentUnits=Mock(return_value=0),
        FrameObj=SimpleNamespace(GetNameList=Mock(return_value=(2,["F1","F2"],0))),
        DatabaseTables=SimpleNamespace(GetAvailableTables=Mock(return_value=(2,list(tables),list(tables),[1,1],0)),GetTableForDisplayArray=Mock(side_effect=table)),
        PropFrame=SimpleNamespace(GetSectProps=Mock(return_value=(.01,)+(0.,)*11+(0,)),GetTypeOAPI=Mock(return_value=(8,0)),GetRectangle=Mock(return_value=("","Mat",.1,.1,0,"","",0))),
        PropMaterial=SimpleNamespace(GetWeightAndMass=Mock(side_effect=lambda name:(0.,50. if name=="Mat" else 100.,0))),
    )
    return model


def test_weight_batch_shares_section_material_reads_and_restores_units():
    model=weight_model()
    frames=[Frame(no="F1"),Frame(no="F2")]
    assert Frame.calculate_weights_batch(model,frames)=={"F1":5.,"F2":20.}
    assert [f.weight for f in frames]==[5.,20.]
    model.PropFrame.GetSectProps.assert_called_once()
    assert model.PropMaterial.GetWeightAndMass.call_count==2
    assert model.SetPresentUnits.call_args_list[-1].args==(int(UnitSystem.KN_M_C),)


def test_failed_weight_batch_keeps_previous_values():
    model=weight_model()
    model.PropMaterial.GetWeightAndMass.side_effect=[(0.,50.,0),(0.,0.,5)]
    frames=[Frame(no="F1",weight=12.),Frame(no="F2",weight=13.)]
    with pytest.raises(COMError): Frame.calculate_weights_batch(model,frames)
    assert [f.weight for f in frames]==[12.,13.]
    assert model.SetPresentUnits.call_args_list[-1].args==(int(UnitSystem.KN_M_C),)


def test_failed_unit_switch_does_not_calculate_weight():
    model=weight_model()
    model.SetPresentUnits.return_value=7
    with pytest.raises(COMError): Frame.calculate_weights_batch(model,[Frame(no="F1")])
    model.DatabaseTables.GetTableForDisplayArray.assert_not_called()



def test_section_weight_reads_only_mass_density_in_scoped_units():
    from PySap2000.section.frame_section import FrameSection
    model=weight_model()
    section=FrameSection(name="S",material="Mat")
    assert section._calculate_weight_per_meter(model)==pytest.approx(.5)
    model.PropFrame.GetSectProps.assert_called_once_with("S")
    model.PropMaterial.GetWeightAndMass.assert_called_once_with("Mat")
    assert model.SetPresentUnits.call_args_list[-1].args==(int(UnitSystem.KN_M_C),)


def test_light_section_read_skips_weight_computation():
    from PySap2000.section.frame_section import FrameSection
    model=weight_model()
    section=FrameSection.get_by_name(model,"S",calculate_weight=False)
    assert section.material=="Mat"
    model.GetPresentUnits.assert_not_called()
    model.PropMaterial.GetWeightAndMass.assert_not_called()


@pytest.mark.parametrize("kind,method,raw", [
    (10, "GetGeneral", ("", "Mat") + (0.,) * 15 + ("", "", 0)),
    (13, "GetSDSection", ("Mat", 0, [], [], 0, 0, "", "", 0)),
])
def test_default_full_frame_reads_preserve_general_and_sd_mass(kind, method, raw):
    model = weight_model()
    model.FrameObj.GetPoints = Mock(return_value=("A", "B", 0))
    model.FrameObj.GetSection = Mock(return_value=("S", "", 0))
    model.FrameObj.GetLocalAxes = Mock(return_value=(0., False, 0))
    model.FrameObj.GetReleases = Mock(return_value=([False] * 6, [False] * 6, 0))
    model.FrameObj.GetGUID = Mock(return_value=("GUID", 0))
    model.PointObj = SimpleNamespace(GetCoordCartesian=Mock(side_effect=[(0.,0.,0.,0),(10.,0.,0.,0)]))
    model.PropFrame.GetTypeOAPI.return_value = (kind, 0)
    setattr(model.PropFrame, method, Mock(return_value=raw))
    result = Frame.get_by_name(model, "F1")
    assert result.weight == pytest.approx(5.)
    assert result.length == 10.
    getattr(model.PropFrame, method).assert_called_once()
