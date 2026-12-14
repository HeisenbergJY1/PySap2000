import json
from unittest.mock import Mock

import pytest

from PySap2000 import comparison as cp, COMError
from PySap2000.global_parameters import UnitSystem


def model():
    api = Mock()
    api.GetPresentUnits.return_value = UnitSystem.N_M_C
    api.GetModelFilename.return_value = "C:/a/main.sdb"
    api.FrameObj.GetNameList.return_value = (1, ["12"], 0)
    api.PointObj.GetNameList.return_value = (2, ["A","B"], 0)
    api.AreaObj.GetNameList.return_value = (0, [], 0)
    api.FrameObj.GetPoints.return_value = ("A", "B", 0)
    api.FrameObj.GetGUID.return_value = ("frame-guid", 0)
    api.PointObj.GetGUID.side_effect = lambda n, *_: (n, 0)
    api.FrameObj.GetSection.return_value = ("RECT", "", 0)
    api.FrameObj.GetMaterialOverwrite.return_value = ("", 0)
    api.PointObj.GetCoordCartesian.side_effect = lambda n, *_: (1. if n == "B" else 0., 0., 0., 0)
    api.PointObj.GetRestraint.return_value = ([True]*6, 0)
    api.FrameObj.GetModifiers.return_value = ([1.]*8, 0)
    api.FrameObj.GetReleases.return_value = ([False]*6, [False]*6, [0.]*6, [0.]*6, 0)
    api.FrameObj.GetLocalAxes.return_value = (0.,False,0)
    api.PropFrame.GetTypeOAPI.return_value = (8, 0)
    api.PropFrame.GetRectangle.return_value = ("", "M", .3, .2, 0, "", "rect", 0)
    api.PropFrame.GetSectProps.return_value = (.06,) + (0.,)*11 + (0,)
    api.PropMaterial.GetTypeOAPI.return_value = (1,0,0)
    api.PropMaterial.GetMPIsotropic.return_value = (2e11,.3,1.2e-5,8e10,0)
    api.PropMaterial.GetWeightAndMass.return_value = (77000.,7850.,0)
    api.Analyze.GetRunCaseFlag.return_value = (1, ["DEAD"], [True], 0)
    api.Analyze.SetRunCaseFlag.return_value = api.Analyze.RunAnalysis.return_value = 0
    api.Analyze.GetCaseStatus.return_value = (1, ["DEAD"], [4], 0)
    return api


def test_same_name_section_and_material_changes_detected():
    m = model()
    first = cp.capture_fingerprint(m, frames="12")
    assert first["coverage"] == "complete" and first["frames"] == ["12"]
    m.PropFrame.GetRectangle.return_value = ("", "M", .4, .2, 0, "", "rect", 0)
    second = cp.capture_fingerprint(m, frames=["12"])
    assert first["digest"] != second["digest"]
    m.PropMaterial.GetWeightAndMass.return_value = (77600.,7900.,0)
    assert second["digest"] != cp.capture_fingerprint(m, frames=["12"])["digest"]
    m.Analyze.RunAnalysis.assert_not_called()
    m.SetPresentUnits.assert_not_called()


def test_fingerprint_si_and_order_stability():
    m = model()
    initial = cp.capture_fingerprint(m)
    m.GetPresentUnits.return_value = UnitSystem.N_MM_C
    m.PointObj.GetNameList.return_value = (2, ["B", "A"], 0)
    m.PointObj.GetCoordCartesian.side_effect = lambda n, *_: (1000. if n == "B" else 0., 0., 0., 0)
    m.PropFrame.GetRectangle.return_value = ("", "M", 300., 200., 0, "", "rect", 0)
    m.PropFrame.GetSectProps.return_value = (60000.,) + (0.,)*11 + (0,)
    m.PropMaterial.GetMPIsotropic.return_value = (2e5,.3,1.2e-5,8e4,0)
    m.PropMaterial.GetWeightAndMass.return_value = (7.7e-5,7.85e-9,0)
    assert cp.capture_fingerprint(m) == initial


def test_incomplete_reads_cannot_produce_evidence():
    m = model()
    m.FrameObj.GetSection.return_value = ("RECT", "", 6)
    with pytest.raises(COMError):
        cp.capture_fingerprint(m)
    with pytest.raises(ValueError):
        cp.capture_fingerprint(m, domains=["typo"])
    with pytest.raises(ValueError):
        cp.capture_fingerprint(m, frames=[])


def test_detached_analysis_evidence_is_scoped():
    m = model()
    report = cp.run_analysis_with_evidence(m, "DEAD", domains=["geometry"], frames="12")
    saved = json.loads(json.dumps(report))
    check = cp.check_result_evidence(m, saved)
    assert check["status"] == "unchanged_in_scope"
    assert check["result_freshness"] == "unknown_external_changes"
    m.PointObj.GetCoordCartesian.side_effect = lambda n, *_: (3.,0.,0.,0)
    assert cp.check_result_evidence(m, saved)["status"] == "changed"
    m.GetModelFilename.return_value = "C:/other/main.sdb"
    assert cp.check_result_evidence(m, saved)["status"] == "different_model"
    m.Analyze.RunAnalysis.assert_called_once()


def test_unfinished_results_and_modified_receipts():
    m = model()
    report = cp.run_analysis_with_evidence(m, "DEAD", domains=["geometry"])
    m.Analyze.GetCaseStatus.return_value = (1, ["DEAD"], [3], 0)
    assert cp.check_result_evidence(m, report)["status"] == "unfinished"
    report["cases"] = []
    with pytest.raises(ValueError):
        cp.check_result_evidence(m, report)


def test_content_drift_while_analyzing_rejects_evidence():
    m = model()

    def analyze():
        m.FrameObj.GetGUID.return_value = ("different", 0)
        return 0

    m.Analyze.RunAnalysis.side_effect = analyze
    with pytest.raises(Exception, match="changed"):
        cp.run_analysis_with_evidence(m, "DEAD", domains="geometry")


def test_analysis_receipt_requires_full_model_identity():
    m = model()
    m.GetModelFilename.return_value = "main.sdb"
    with pytest.raises(COMError, match="GetModelFilename"):
        cp.run_analysis_with_evidence(m, "DEAD", domains="geometry")
    m.Analyze.RunAnalysis.assert_not_called()


def test_scoped_receipt_fails_closed_on_unreadable_status_or_units_drift():
    m = model()
    receipt = cp.run_analysis_with_evidence(m, "DEAD", frames="12", domains="geometry")
    m.Analyze.GetCaseStatus.return_value = (0, [], [], 18)
    with pytest.raises(COMError) as error:
        cp.check_result_evidence(m, receipt)
    assert error.value.details["native_return_code"] == 18
    m.GetPresentUnits.side_effect = [UnitSystem.N_M_C, UnitSystem.KN_M_C]
    with pytest.raises(ValueError, match="Units changed"):
        cp.check_result_evidence(m, receipt)
    m.Analyze.RunAnalysis.assert_called_once()


@pytest.mark.parametrize("unit,force,length,thermal", [
    (UnitSystem.LB_IN_F, 4.448222, .0254, 0.5555555820465088),
    (UnitSystem.KGF_M_C, 9.80665019960652, 1., 1.),
    (UnitSystem.TON_MM_C, 9806.65019960652, .001, 1.),
])
def test_native_display_factors_do_not_mask_small_density_change(unit, force, length, thermal):
    m = model()
    first = cp.capture_fingerprint(m, domains="materials")
    m.GetPresentUnits.return_value = unit
    m.PropMaterial.GetMPIsotropic.return_value = (
        2e11 * length**2 / force, .3, 1.2e-5 * thermal, 8e10 * length**2 / force, 0,
    )
    weight = 77000. * length**3 / force
    m.PropMaterial.GetWeightAndMass.return_value = (weight, 7850. * length**4 / force, 0)
    assert cp.capture_fingerprint(m, domains="materials") == first
    m.PropMaterial.GetWeightAndMass.return_value = (weight, 7850.0001 * length**4 / force, 0)
    assert cp.capture_fingerprint(m, domains="materials") != first
    m.SetPresentUnits.assert_not_called()
