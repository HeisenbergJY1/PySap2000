"""Regressions for readers verified against SAP2000 26 native signatures."""
from types import SimpleNamespace

import pytest

from PySap2000 import config
from PySap2000.exceptions import COMError, ResultError
from PySap2000.loads.area_load import (
    AreaLoadItemType, get_area_load_wind_pressure,
)
from PySap2000.results import ItemTypeElm, get_assembled_joint_mass
from PySap2000.structure_core import Area, Cable


@pytest.fixture(autouse=True)
def strict_mode(monkeypatch):
    monkeypatch.setattr(config, "strict_mode", True)


class WindAPI:
    """Explicit native parameters prevent an ItemType from filling an array slot."""

    def __init__(self, response):
        self.response = response
        self.request = None

    def GetLoadWindPressure_1(
        self, Name, NumberItems, AreaName, LoadPat, MyType, Cp,
        DistributionType, ItemType=0,
    ):
        assert NumberItems == 0
        assert all(isinstance(x, list) for x in (
            AreaName, LoadPat, MyType, Cp, DistributionType,
        ))
        self.request = (Name, ItemType)
        return self.response


@pytest.mark.parametrize("as_object", [False, True], ids=["function", "area_method"])
@pytest.mark.parametrize("item_type", list(AreaLoadItemType))
def test_wind_pressure_reads_distribution_and_scope(as_object, item_type):
    api = WindAPI([2, ["A1", "A2"], ["WX", "WY"], [1, 2], [.8, -.6], [1, 3], 0])
    model = SimpleNamespace(AreaObj=api)
    rows = (Area(no="GROUP").get_load_wind_pressure(model, item_type)
            if as_object else get_area_load_wind_pressure(model, "GROUP", item_type))
    assert api.request == ("GROUP", int(item_type))
    actual = [
        (r["area_name"], r["load_pattern"], int(r["wind_pressure_type"]), r["cp"], r["distribution_type"])
        if as_object else
        (r.area_name, r.load_pattern, int(r.wind_pressure_type), r.cp, r.distribution_type)
        for r in rows
    ]
    assert actual == [("A1", "WX", 1, .8, 1), ("A2", "WY", 2, -.6, 3)]


@pytest.mark.parametrize("as_object", [False, True])
@pytest.mark.parametrize("code", [0, 7])
def test_wind_pressure_empty_and_native_failure(as_object, code):
    model = SimpleNamespace(AreaObj=WindAPI([0, [], [], [], [], [], code]))
    def read():
        return (Area(no="A1").get_load_wind_pressure(model)
                if as_object else get_area_load_wind_pressure(model, "A1"))
    if code:
        with pytest.raises(COMError):
            read()
    else:
        assert read() == []


class CableAPI:
    def __init__(self, code=0):
        self.code = code
        self.request = None

    def GetCableGeometry(self, Name, NumberPoints, X, Y, Z, Sag, Dist, RD, CSys="Global"):
        assert NumberPoints == 0
        assert all(isinstance(x, list) for x in (X, Y, Z, Sag, Dist, RD))
        self.request = (Name, CSys)
        return [2, [1., 2.], [3., 4.], [5., 6.], [.1, .2], [0., 10.], [0., 1.], self.code]


@pytest.mark.parametrize("csys", ["Global", "SHIFT"])
def test_cable_geometry_reads_all_columns_in_requested_csys(csys):
    api = CableAPI()
    geometry = Cable(no=12).get_cable_geometry(SimpleNamespace(CableObj=api), csys=csys)
    assert api.request == ("12", csys)
    assert geometry.number_points == 2
    assert (geometry.x, geometry.y, geometry.z) == ((1., 2.), (3., 4.), (5., 6.))
    assert (geometry.sag, geometry.distance, geometry.relative_distance) == ((.1, .2), (0., 10.), (0., 1.))


@pytest.mark.parametrize("strict", [False, True])
def test_cable_geometry_failure_is_strict_independent_of_global_mode(monkeypatch, strict):
    monkeypatch.setattr(config, "strict_mode", strict)
    model = SimpleNamespace(CableObj=CableAPI(code=7))
    with pytest.raises(COMError) as error:
        Cable(no="C1").get_cable_geometry(model)
    assert error.value.details["operation"] == "CableObj.GetCableGeometry"
    assert error.value.details["native_return_code"] == 7


def test_cable_geometry_zero_and_populated_arrays_are_atomic():
    model = SimpleNamespace(CableObj=SimpleNamespace(
        GetCableGeometry=lambda *args: [0, None, None, None, None, None, None, 0]))
    assert Cable(no="C1").get_cable_geometry(model).number_points == 0
    model.CableObj.GetCableGeometry = lambda *args: [2, [1., 2.], [3., 4.], [5., 6.],
        [.1, .2], [0., 10.], [0., 1.], 0]
    geometry = Cable(no="C1").get_cable_geometry(model)
    assert geometry.number_points == 2 and geometry.x == (1., 2.) and geometry.relative_distance == (0., 1.)
    model.CableObj.GetCableGeometry = lambda *args: [2, [1.], [3., 4.], [5., 6.],
        [.1, .2], [0., 10.], [0., 1.], 0]
    with pytest.raises(COMError):
        Cable(no="C1").get_cable_geometry(model)


class MassAPI:
    def __init__(self, response):
        self.response = response
        self.request = None

    def AssembledJointMass_1(
        self, MassSourceName, Name, ItemTypeElm, NumberResults,
        PointElm, MassSource, U1, U2, U3, R1, R2, R3,
    ):
        assert isinstance(Name, str)
        assert type(ItemTypeElm) is int
        assert NumberResults == 0
        assert all(isinstance(x, list) for x in (PointElm, MassSource, U1, U2, U3, R1, R2, R3))
        self.request = (MassSourceName, Name, ItemTypeElm)
        return self.response


def mass_response(padded=False):
    columns = [["P1", "P2"], ["M1", "M2"]] + [[float(i), float(i+10)] for i in range(1, 7)]
    if padded:
        # SAP2000 26.3 returns extra capacity (None/zero) after NumberResults.
        columns = [c + [None if i < 2 else 0.] for i, c in enumerate(columns)]
    return [2, *columns, 0]


@pytest.mark.parametrize("mass_source", ["", "M1"])
@pytest.mark.parametrize("item_type", [ItemTypeElm.OBJECT_ELM, ItemTypeElm.GROUP_ELM])
@pytest.mark.parametrize("padded", [False, True])
def test_assembled_mass_forwards_filter_and_reads_only_valid_rows(mass_source, item_type, padded):
    api = MassAPI(mass_response(padded))
    rows = get_assembled_joint_mass(SimpleNamespace(Results=api), "TARGET", item_type, mass_source=mass_source)
    assert api.request == (mass_source, "TARGET", int(item_type))
    assert [(r.elm, r.mass_source) for r in rows] == [("P1", "M1"), ("P2", "M2")]
    assert [(r.u1, r.u2, r.u3, r.r1, r.r2, r.r3) for r in rows] == [
        (1., 2., 3., 4., 5., 6.), (11., 12., 13., 14., 15., 16.),
    ]


def test_assembled_mass_keeps_existing_positional_call():
    api = MassAPI(mass_response())
    assert len(get_assembled_joint_mass(SimpleNamespace(Results=api), "P1", ItemTypeElm.ELEMENT)) == 2
    assert api.request == ("", "P1", int(ItemTypeElm.ELEMENT))


@pytest.mark.parametrize("bad", ["short", "nonfinite", "nonnumeric", "bad_count"])
def test_assembled_mass_rejects_invalid_active_data(bad):
    response = mass_response(padded=True)
    if bad == "short":
        response[3] = [1.]
    elif bad == "nonfinite":
        response[3][0] = float("nan")
    elif bad == "nonnumeric":
        response[3][0] = None
    else:
        response[0] = True
    with pytest.raises(ResultError):
        get_assembled_joint_mass(SimpleNamespace(Results=MassAPI(response)), "P1")


@pytest.mark.parametrize("code", [0, 7])
def test_assembled_mass_empty_and_native_failure(code):
    api = MassAPI([0, *([[]] * 8), code])
    if code:
        with pytest.raises(COMError):
            get_assembled_joint_mass(SimpleNamespace(Results=api), "P1")
    else:
        assert get_assembled_joint_mass(SimpleNamespace(Results=api), "P1") == []


def test_assembled_mass_ignores_unused_capacity_when_count_is_zero():
    api = MassAPI([0, *([[None]] * 8), 0])
    assert get_assembled_joint_mass(SimpleNamespace(Results=api), "P1") == []


def test_other_result_readers_still_require_exact_array_lengths():
    from PySap2000.results._validation import result_count

    with pytest.raises(ResultError):
        result_count([1, [10., 0.], 0], context="other_reader", array_indices=(1,))
