from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from PySap2000 import Application
from PySap2000.exceptions import COMError, ResultError
from PySap2000.global_parameters import UnitSystem
from PySap2000.results import get_base_react, get_frame_force
from PySap2000.results.point_results import PointResults
import PySap2000.results.point_results as point_module


def test_error_code_equal_to_row_count_is_not_success():
    result = [1, ["DEAD"], [""], [0], [1], [2], [3], [4], [5], [6], 0, 0, 0, 1]
    model = SimpleNamespace(Results=SimpleNamespace(BaseReact=lambda *args: result))
    with pytest.raises(COMError) as error:
        get_base_react(model)
    assert error.value.details["native_return_code"] == 1


def test_truncated_success_response_raises_clear_result_error():
    model = SimpleNamespace(Results=SimpleNamespace(FrameForce=lambda *args: [2, ["a"], 0]))
    with pytest.raises(ResultError):
        get_frame_force(model, "a")


def test_query_captures_unit_metadata_once():
    rows = [1, ["F1"], [0.5], ["E1"], [0.5], ["DEAD"], [""], [0], [10], [2], [3], [4], [5], [6], 0]
    model = SimpleNamespace(Results=SimpleNamespace(FrameForce=lambda *args: rows), GetPresentUnits=Mock(return_value=6))
    result = get_frame_force(model, "F1")[0]
    assert result.metadata.unit_system == UnitSystem.KN_M_C
    assert result.metadata.moment_unit == "kN*m"
    model.GetPresentUnits.assert_called_once()


def test_single_point_query_does_not_invent_zero_results(monkeypatch):
    monkeypatch.setattr(point_module, "get_joint_displ", lambda *args: [], raising=False)
    with pytest.raises(ResultError):
        PointResults(object()).get_displacement("missing")


def test_invalid_direction_fails_before_query():
    with pytest.raises(ValueError):
        PointResults(object()).get_max_displacement(direction="typo")


def test_close_does_not_erase_model_if_save_fails():
    app = object.__new__(Application)
    app._model = SimpleNamespace(File=SimpleNamespace(Save=lambda: 7), InitializeNewModel=Mock())
    assert app.close_model(save_changes=True) == 7
    app._model.InitializeNewModel.assert_not_called()
