import pytest

from PySap2000.loading import ComboCaseType, ComboType
from PySap2000.results.data_classes import FrameForceResult
from PySap2000.results.frame_results import (
    FrameResults,
    diagnose_frame_envelope,
    get_frame_force_envelope,
    summarize_frame_force_extremes,
)


def _row(p=0.0, v2=0.0, m3=0.0, combo="COMB", sta=0.0):
    return FrameForceResult(
        obj="WGZ-1",
        obj_sta=sta,
        elm="WGZ-1",
        elm_sta=sta,
        load_case=combo,
        p=p,
        v2=v2,
        m3=m3,
    )


def test_summarize_frame_force_extremes_returns_max_min_and_abs_max():
    rows = [
        _row(p=12.0, v2=-3.0, m3=20.0, sta=0.0),
        _row(p=-35.0, v2=9.0, m3=-10.0, sta=1.0),
        _row(p=28.0, v2=-11.0, m3=2.0, sta=2.0),
    ]

    summary = summarize_frame_force_extremes(rows, components=("p", "v2"))

    assert summary["p"]["max"].value == 28.0
    assert summary["p"]["max"].result is rows[2]
    assert summary["p"]["min"].value == -35.0
    assert summary["p"]["min"].result is rows[1]
    assert summary["p"]["abs_max"].value == -35.0
    assert summary["p"]["abs_max"].result is rows[1]
    assert summary["v2"]["abs_max"].value == -11.0
    assert summary["v2"]["abs_max"].result is rows[2]


def test_summarize_frame_force_extremes_handles_empty_rows_and_bad_component():
    assert summarize_frame_force_extremes([], components=("p",)) == {}

    with pytest.raises(ValueError, match="Unsupported frame force component"):
        summarize_frame_force_extremes([_row()], components=("bad",))


def test_diagnose_frame_envelope_reports_clean_coverage(monkeypatch):
    from PySap2000.results import frame_results

    def fake_combo_names(model):
        return ["Baoluo_XZ", "Z_1.3D+1.5L+0.9TS"]

    def fake_combo_type(model, name):
        return ComboType.ENVELOPE if name == "Baoluo_XZ" else ComboType.LINEAR_ADD

    def fake_combo_items(model, name):
        if name == "Baoluo_XZ":
            return [
                frame_results.ComboCaseItem(
                    case_type=ComboCaseType.LOAD_COMBO,
                    case_name="Z_1.3D+1.5L+0.9TS",
                    scale_factor=1.0,
                )
            ]
        return []

    envelope = summarize_frame_force_extremes(
        [_row(p=-100.0, combo="Baoluo_XZ"), _row(p=50.0, combo="Baoluo_XZ")],
        components=("p",),
    )
    member = summarize_frame_force_extremes(
        [_row(p=-95.0, combo="Z_1.3D+1.5L+0.9TS"), _row(p=45.0, combo="Z_1.3D+1.5L+0.9TS")],
        components=("p",),
    )

    def fake_extremes(model, name, load_combos, components, **kwargs):
        return envelope if load_combos == ["Baoluo_XZ"] else member

    monkeypatch.setattr(frame_results, "get_combo_name_list", fake_combo_names)
    monkeypatch.setattr(frame_results, "get_combo_type", fake_combo_type)
    monkeypatch.setattr(frame_results, "get_combo_case_items", fake_combo_items)
    monkeypatch.setattr(frame_results, "get_frame_force_extremes", fake_extremes)

    diagnostic = diagnose_frame_envelope(
        object(),
        "WGZ-1",
        envelope_combo="Baoluo_XZ",
        member_combo="Z_1.3D+1.5L+0.9TS",
    )

    assert diagnostic.issues == []
    assert diagnostic.envelope_extremes is envelope
    assert diagnostic.member_extremes is member


def test_diagnose_frame_envelope_reports_missing_member_and_uncovered_force(monkeypatch):
    from PySap2000.results import frame_results

    monkeypatch.setattr(frame_results, "get_combo_name_list", lambda model: ["Baoluo_XZ", "MEMBER"])
    monkeypatch.setattr(frame_results, "get_combo_type", lambda model, name: ComboType.ENVELOPE)
    monkeypatch.setattr(frame_results, "get_combo_case_items", lambda model, name: [])

    envelope = summarize_frame_force_extremes([_row(p=-90.0, combo="Baoluo_XZ")], components=("p",))
    member = summarize_frame_force_extremes([_row(p=-100.0, combo="MEMBER")], components=("p",))

    def fake_extremes(model, name, load_combos, components, **kwargs):
        return envelope if load_combos == ["Baoluo_XZ"] else member

    monkeypatch.setattr(frame_results, "get_frame_force_extremes", fake_extremes)

    diagnostic = diagnose_frame_envelope(
        object(),
        "WGZ-1",
        envelope_combo="Baoluo_XZ",
        member_combo="MEMBER",
    )

    assert any("does not include member combo" in issue for issue in diagnostic.issues)
    assert any("does not cover MEMBER p min" in issue for issue in diagnostic.issues)


def test_get_frame_force_envelope_queries_named_envelope_combo(monkeypatch):
    from PySap2000.results import frame_results

    expected = {"p": {"max": object(), "min": object(), "abs_max": object()}}
    calls = []

    def fake_extremes(model, name, load_cases=None, load_combos=None, components=(), item_type=None, combo_option=None):
        calls.append((model, name, load_cases, load_combos, tuple(components), item_type, combo_option))
        return expected

    monkeypatch.setattr(frame_results, "get_frame_force_extremes", fake_extremes)

    result = get_frame_force_envelope(
        "model",
        "WGZ-1",
        "Baoluo_XZ",
        components=("p",),
        combo_option=1,
    )

    assert result is expected
    assert calls == [("model", "WGZ-1", None, ["Baoluo_XZ"], ("p",), frame_results.ItemTypeElm.OBJECT_ELM, 1)]


def test_frame_results_methods_delegate_to_function_api(monkeypatch):
    from PySap2000.results import frame_results

    calls = []

    monkeypatch.setattr(
        frame_results,
        "get_frame_force",
        lambda model, name, item_type=frame_results.ItemTypeElm.OBJECT_ELM: calls.append(("forces", model, name, item_type)) or ["force"],
    )
    monkeypatch.setattr(
        frame_results,
        "get_frame_joint_force",
        lambda model, name, item_type=frame_results.ItemTypeElm.OBJECT_ELM: calls.append(("joint_forces", model, name, item_type)) or ["joint"],
    )
    monkeypatch.setattr(
        frame_results,
        "get_frame_force_extremes",
        lambda model, name, **kwargs: calls.append(("extremes", model, name, kwargs)) or {"p": {}},
    )
    monkeypatch.setattr(
        frame_results,
        "get_frame_axial_extremes",
        lambda model, name, **kwargs: calls.append(("axial", model, name, kwargs)) or {"p": {}},
    )
    monkeypatch.setattr(
        frame_results,
        "get_frame_force_envelope",
        lambda model, name, envelope_combo, **kwargs: calls.append(("envelope", model, name, envelope_combo, kwargs)) or {"p": {}},
    )
    monkeypatch.setattr(
        frame_results,
        "diagnose_frame_envelope",
        lambda model, name, envelope_combo, member_combo, **kwargs: calls.append(("diagnose", model, name, envelope_combo, member_combo, kwargs)) or "diagnostic",
    )

    results = FrameResults("model")

    assert results.forces("WGZ-1") == ["force"]
    assert results.joint_forces("WGZ-1") == ["joint"]
    assert results.force_extremes("WGZ-1", load_combos=["COMB"], components=("p",)) == {"p": {}}
    assert results.axial_extremes("WGZ-1", load_combos=["COMB"]) == {"p": {}}
    assert results.force_envelope("WGZ-1", "Baoluo_XZ", components=("p",)) == {"p": {}}
    assert results.diagnose_envelope("WGZ-1", "Baoluo_XZ", "MEMBER") == "diagnostic"

    assert calls[0][0] == "forces"
    assert calls[1][0] == "joint_forces"
    assert calls[2][0] == "extremes"
    assert calls[3][0] == "axial"
    assert calls[4][0] == "envelope"
    assert calls[5][0] == "diagnose"


def test_point_results_reuses_shared_item_type_enum():
    from PySap2000.results.enums import ItemTypeElm as SharedItemTypeElm
    from PySap2000.results.point_results import ItemTypeElm as PointItemTypeElm

    assert PointItemTypeElm is SharedItemTypeElm
