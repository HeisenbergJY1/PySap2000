"""Authoritative object reads must fail closed, even in compatibility mode."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PySap2000 import COMError, config
from PySap2000.loading import LoadPattern
from PySap2000.section import AreaSection, CableSection, FrameSection, LinkSection
from PySap2000.structure_core import Area, Cable, Frame, Link, Material, Point


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize(
    "reader,interface",
    [
        (Point, "PointObj"),
        (Frame, "FrameObj"),
        (Cable, "CableObj"),
        (Area, "AreaObj"),
        (Link, "LinkObj"),
        (FrameSection, "PropFrame"),
        (AreaSection, "PropArea"),
        (CableSection, "PropCable"),
        (LinkSection, "PropLink"),
        (Material, "PropMaterial"),
        (LoadPattern, "LoadPatterns"),
    ],
)
def test_name_contract(reader, interface, strict, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", strict)
    get = Mock(return_value=(0, [], 0))
    model = SimpleNamespace(**{interface: SimpleNamespace(GetNameList=get)})
    assert reader.get_name_list(model) == []
    get.return_value = (2, ["B", "A"], 0)
    assert reader.get_name_list(model) == ["B", "A"]
    for raw in [
        (0, [], 7),
        (1, 0),
        (2, ["A"], 0),
        (True, ["A"], 0),
        (1, "A", 0),
        (1, [None], 0),
        (1, [" "], 0),
        (2, ["A", "A"], 0),
        (0, [], 1, 0),
    ]:
        get.return_value = raw
        with pytest.raises(COMError) as error:
            reader.get_name_list(model)
        assert error.value.details["operation"] == interface + ".GetNameList"
        assert error.value.details["return_code"] == raw[-1]
    get.side_effect = RuntimeError("disconnected")
    with pytest.raises(COMError) as error:
        reader.get_name_list(model)
    assert isinstance(error.value.__cause__, RuntimeError)
    assert error.value.details["operation"] == interface + ".GetNameList"


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize(
    "method,raw",
    [
        ("GetTypeOAPI", (8, 3)),
        ("GetTypeOAPI", (True, 0)),
        ("GetRectangle", ("", "M", 0)),
        ("GetRectangle", ("", "M", 0.1, 0.1, 0, "", "", 8)),
        ("GetSectProps", (0.0,) * 11 + (None, 0)),
    ],
)
def test_invalid_section_diagnostics(method, raw, strict, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", strict)
    prop = Mock()
    prop.GetTypeOAPI.return_value = (8, 0)
    prop.GetRectangle.return_value = ("", "M", 0.1, 0.1, 0, "", "", 0)
    getattr(prop, method).return_value = raw
    with pytest.raises(COMError) as error:
        FrameSection.get_by_name(SimpleNamespace(PropFrame=prop), "S", calculate_weight=False)
    details = error.value.details
    assert (details["operation"], details["object"], details["return_code"]) == (
        "PropFrame." + method,
        "S",
        raw[-1],
    )


def test_missing_or_skipped_mass_is_not_reported_as_zero():
    assert Frame(no="F").weight is None
    assert FrameSection(name="S").weight_per_meter is None
    with pytest.raises(COMError):
        FrameSection(name="S")._calculate_weight_per_meter(None)


@pytest.mark.parametrize("values", [(None, "B", 0), ("A", 0), ("A", "B", 9)])
def test_basic_frame_has_required_references(values):
    api = SimpleNamespace(GetPoints=lambda _: values, GetSection=lambda _: ("S", "", 0))
    with pytest.raises(COMError) as error:
        Frame.get_basic(SimpleNamespace(FrameObj=api), "F")
    assert error.value.details["operation"] == "FrameObj.GetPoints"
    assert error.value.details["object"] == "F"


def test_truncated_material_density_cannot_be_accepted_as_zero():
    api = SimpleNamespace(
        GetTypeOAPI=lambda _: (1, 0, 0),
        GetMPIsotropic=lambda _: (200.0, 0.3, 0.0, 90.0, 0),
        GetWeightAndMass=lambda _: (77.0, 0),
    )
    with pytest.raises(COMError) as error:
        Material.get_by_name(SimpleNamespace(PropMaterial=api), "M")
    assert error.value.details["operation"] == "PropMaterial.GetWeightAndMass"


@pytest.mark.parametrize("reader,interface", [(Frame, "FrameObj"), (Point, "PointObj")])
@pytest.mark.parametrize("code", [0, 9])
def test_bulk_table_failure_is_not_empty(reader, interface, code):
    model = SimpleNamespace(**{interface: SimpleNamespace(GetNameList=lambda *a: (1, ["1"], 0))})
    model.DatabaseTables = SimpleNamespace(
        GetAvailableTables=lambda *a: (0, [], [], [], 0),
        GetTableForDisplayArray=lambda *a: (1, ["Bad"], 0, [], code),
    )
    with pytest.raises(COMError) as error:
        reader.get_all(model)
    assert error.value.details["operation"] == "DatabaseTables.GetTableForDisplayArray"
    assert error.value.details["return_code"] == code
    getattr(model, interface).GetNameList = lambda *a: (0, [], 0)
    assert reader.get_all(model) == []
    assert reader.get_all(None, names=[]) == []


def test_missing_coordinate_is_not_the_origin():
    api = SimpleNamespace(GetNameList=lambda *a: (1, ["P"], 0))
    db = SimpleNamespace(
        GetAvailableTables=lambda *a: (0, [], [], [], 0),
        GetTableForDisplayArray=lambda *a: (1, ["Joint", "XorR", "Z"], 1, ["P", "0", "0"], 0),
    )
    with pytest.raises(COMError):
        Point.get_all(SimpleNamespace(PointObj=api, DatabaseTables=db))


@pytest.mark.parametrize("strict", [False, True])
def test_quantity_preserves_table_api_and_native_error(strict, monkeypatch):
    from PySap2000.statistics import SteelUsage

    monkeypatch.setattr(config, "strict_mode", strict)
    db = SimpleNamespace(
        GetAvailableTables=lambda *a: (0, [], [], [], 0),
        GetTableForDisplayArray=lambda *a: ([], 1, [], 0, [], 12),
    )
    model = SimpleNamespace(
        DatabaseTables=db,
        GetPresentUnits=lambda: 6,
        FrameObj=SimpleNamespace(GetNameList=lambda *a: (1, ["F"], 0)),
    )
    with pytest.raises(COMError) as error:
        SteelUsage.calculate(model)
    assert error.value.details["operation"] == "DatabaseTables.GetTableForDisplayArray"
    assert error.value.details["return_code"] == 12
    assert error.value.details["table_key"] == "Connectivity - Frame"


def test_named_assignments_and_catalogs_reject_wrong_counts():
    from PySap2000.database_tables import DatabaseTables
    from PySap2000.named_assigns import NamedFrameModifier

    names = SimpleNamespace(GetNameList=lambda *a: (2, ["M"], 0))
    catalog = Mock()
    catalog.GetAvailableTables.return_value = (1, ["Joint Coordinates"], [], [1], 0)
    catalog.GetAllTables.return_value = (0, [], [], [], 3)
    model = SimpleNamespace(NamedAssign=SimpleNamespace(ModifierFrame=names), DatabaseTables=catalog)
    for reader, operation in [
        (NamedFrameModifier.get_name_list, "NamedAssign.ModifierFrame.GetNameList"),
        (DatabaseTables.get_available_tables, "DatabaseTables.GetAvailableTables"),
        (DatabaseTables.get_all_tables, "DatabaseTables.GetAllTables"),
    ]:
        with pytest.raises(COMError) as error:
            reader(model)
        assert error.value.details["operation"] == operation


@pytest.mark.parametrize(
    "method, expected",
    [("get_coord_spherical", "GetCoordSpherical"), ("get_coord_cylindrical", "GetCoordCylindrical")],
)
def test_failed_coordinate_queries_do_not_replace_values_with_zeros(method, expected):
    p = Point(no="P", r=1.0)
    api = SimpleNamespace(**{expected: lambda *a: (0.0, 0.0, 0.0, 9)})
    with pytest.raises(COMError) as error:
        getattr(p, method)(SimpleNamespace(PointObj=api))
    assert p.r == 1.0 and error.value.details["operation"] == "PointObj." + expected


@pytest.mark.parametrize("strict,required", [(False, True), (True, True), (True, False)])
def test_strict_table_does_not_retry_a_failed_projection_as_success(strict, required, monkeypatch):
    from PySap2000.database_tables import DatabaseTables

    monkeypatch.setattr(config, "strict_mode", strict)
    read = Mock(side_effect=[(1, [], 0, [], 17), (1, ["Joint"], 1, ["P"], 0)])
    db = SimpleNamespace(GetAvailableTables=lambda *a: (0, [], [], [], 0), GetTableForDisplayArray=read)
    with pytest.raises(COMError) as error:
        DatabaseTables.get_table_for_display(
            SimpleNamespace(DatabaseTables=db), "Joint Coordinates", ["Joint"], required=required
        )
    assert error.value.details["native_return_code"] == 17
    read.assert_called_once()


def test_required_frame_releases_validate_values_before_assignment():
    bad = ([False] * 5 + [None], [False] * 6, [0.0] * 6, [0.0] * 6, 0)
    model = SimpleNamespace(FrameObj=SimpleNamespace(GetReleases=lambda *a: bad))
    frame = Frame(no="F")
    with pytest.raises(COMError) as error:
        frame._get_releases(model)
    assert error.value.details["operation"] == "FrameObj.GetReleases"
    assert frame.release_i == (False,) * 6


@pytest.mark.parametrize("density", [-1.0, float("nan"), None])
def test_material_and_mass_reads_reject_the_same_invalid_density(density):
    api = SimpleNamespace(
        GetTypeOAPI=lambda _: (1, 0, 0),
        GetMPIsotropic=lambda _: (200.0, 0.3, 0.0, 90.0, 0),
        GetWeightAndMass=lambda _: (77.0, density, 0),
    )
    with pytest.raises(COMError) as error:
        Material.get_by_name(SimpleNamespace(PropMaterial=api), "M")
    assert error.value.details["operation"] == "PropMaterial.GetWeightAndMass"
