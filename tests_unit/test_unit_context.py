from types import SimpleNamespace
import pytest
from PySap2000.global_parameters import Units, UnitSystem
from PySap2000.exceptions import PySap2000Error


class UnitModel:
    def __init__(self):
        self.units = UnitSystem.N_MM_C
        self.calls = []
        self.fail_code = 0
    def GetPresentUnits(self):
        return int(self.units)
    def SetPresentUnits(self, value):
        self.calls.append(value)
        if not self.fail_code:
            self.units = UnitSystem(value)
        return self.fail_code


def test_temporary_units_nest_and_restore_on_error():
    model = UnitModel()
    with Units.temporary(model, UnitSystem.KN_M_C):
        assert model.units == UnitSystem.KN_M_C
        with pytest.raises(ValueError, match="calculation"):
            with Units.temporary(model, UnitSystem.N_M_C):
                raise ValueError("calculation")
        assert model.units == UnitSystem.KN_M_C
    assert model.units == UnitSystem.N_MM_C


def test_failed_unit_switch_does_not_execute_scope_body():
    model = UnitModel()
    model.fail_code = 9
    with pytest.raises(PySap2000Error):
        with Units.temporary(model, UnitSystem.KN_M_C):
            pytest.fail("Body must not run in the wrong units")


def test_invalid_unit_code_never_reaches_com():
    model = UnitModel()
    with pytest.raises(ValueError):
        Units.set_present_units(model, 999)
    assert model.calls == []


def test_setting_same_units_has_no_side_effect():
    model = UnitModel()
    with Units.temporary(model, UnitSystem.N_MM_C):
        pass
    assert model.calls == []
