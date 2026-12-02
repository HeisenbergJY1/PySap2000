"""Configurable wave dimensions shared by both corrugated-web commands."""

import argparse
from dataclasses import asdict
import pytest

pytest.importorskip("PySap2000.examples.Project.apply_corrugated_web_modifiers", reason="Optional project example is not included in the core library")
pytest.importorskip("PySap2000.examples.Project.check_corrugated_web_beam", reason="Optional project example is not included in the core library")


from PySap2000.examples import corrugated_web_common as common
from PySap2000.examples.Project import apply_corrugated_web_modifiers as modifiers
from PySap2000.examples.Project import check_corrugated_web_beam as checker


def parse_geometry(argv):
    parser = argparse.ArgumentParser()
    common.add_corrugation_arguments(parser)
    return common.corrugation_from_arguments(parser, parser.parse_args(argv))


def test_default_geometry_keeps_existing_project_measurements():
    assert parse_geometry([]) == common.Corrugation()


def test_three_dimensions_derive_wave_height_and_largest_panel():
    geometry = parse_geometry(["--aw", "450", "--bw", "300", "--cw", "500"])
    assert asdict(geometry) == {
        "flat": 450, "slope_projection": 300, "slope_length": 500,
        "wave_height": 400, "flat_limit": 500}
    assert geometry.eta == pytest.approx(750 / 950)


def test_single_parameter_override_inherits_other_dimensions():
    geometry = parse_geometry(["--aw", "700"])
    assert geometry.flat == 700
    assert geometry.slope_projection == 309
    assert geometry.slope_length == 508
    assert geometry.wave_height == pytest.approx((508**2 - 309**2)**0.5)
    assert geometry.flat_limit == 700


def test_measured_local_panel_limit_can_be_overridden():
    geometry = parse_geometry(["--aw", "450", "--bw", "300", "--cw", "500",
                               "--flat-limit", "520"])
    assert geometry.flat_limit == 520
    assert parse_geometry(["--flat-limit", "650"]).wave_height == 402


@pytest.mark.parametrize("argv", [
    ["--aw", "0"], ["--aw", "-1"], ["--aw", "nan"], ["--bw", "inf"],
    ["--cw", "nan"], ["--cw", "0"], ["--bw", "-600"], ["--cw", "-1"],
    ["--bw", "500", "--cw", "500"],
    ["--bw", "600", "--cw", "500"], ["--flat-limit", "nan"],
    ["--flat-limit", "-1"], ["--aw", "450", "--cw", "500", "--flat-limit", "400"],
])
def test_invalid_geometry_is_rejected(argv):
    with pytest.raises(SystemExit) as error:
        parse_geometry(argv)
    assert error.value.code == 2


@pytest.mark.parametrize("field,value", [
    ("flat", float("nan")), ("slope_projection", float("inf")),
    ("slope_length", 309), ("wave_height", float("inf")), ("flat_limit", 0),
])
def test_invalid_direct_geometry_stops_calculation(field, value):
    dimensions = asdict(common.Corrugation())
    dimensions[field] = value
    with pytest.raises(ValueError):
        common.effective_section(common.ISection(1600, 400, 20, 10),
                                 common.Corrugation(**dimensions))


@pytest.mark.parametrize("module,required", [(modifiers, []), (checker, ["--combos", "ULS"])])
def test_both_commands_reject_invalid_dimensions_before_connecting(monkeypatch, module, required):
    import PySap2000

    def unexpected_connection():
        pytest.fail("Invalid wave dimensions must not connect to SAP2000")

    monkeypatch.setattr(PySap2000, "Application", unexpected_connection)
    with pytest.raises(SystemExit) as error:
        module.main(required + ["--aw", "nan"])
    assert error.value.code == 2


@pytest.mark.parametrize("module", [modifiers, checker])
def test_both_commands_expose_wave_dimensions_in_help(module, capsys):
    with pytest.raises(SystemExit) as error:
        module.main(["--help"])
    assert error.value.code == 0
    help_text = capsys.readouterr().out
    assert all(option in help_text for option in ("--aw", "--bw", "--cw", "--flat-limit"))


def test_modified_wave_changes_shear_area_and_weight_without_changing_flange_properties():
    basic = common.ISection(1600, 400, 20, 10)
    geometry = parse_geometry(["--aw", "450", "--bw", "300", "--cw", "500"])
    default = common.effective_section(basic, common.Corrugation())
    changed = common.effective_section(basic, geometry)
    assert changed.as2 == pytest.approx(basic.web_height * basic.web_thickness * 750 / 950)
    assert changed.as2 != pytest.approx(default.as2)
    assert changed.area == default.area
    assert (changed.i22, changed.i33) == (default.i22, default.i33)
    assert common.extra_web_weight_kn_m(basic, geometry) == pytest.approx(
        78.5e-6 * basic.web_height * basic.web_thickness * (950 / 750 - 1))


def test_custom_wave_changes_local_and_global_shear_buckling():
    geometry = parse_geometry(["--aw", "800", "--bw", "250", "--cw", "650"])
    thick = common.ISection(2000, 450, 22, 10)
    thin = common.ISection(8040, 400, 20, 2)
    for calculation, basic in ((common.local_buckling, thick), (common.global_buckling, thin)):
        default = calculation(common.effective_section(basic, common.Corrugation()),
                              e=206000, nu=0.3, fvd=160)
        changed = calculation(common.effective_section(basic, geometry),
                              e=206000, nu=0.3, fvd=160)
        assert changed != pytest.approx(default)
