from PySap2000.loading import (
    ComboCaseType,
    get_combo_case_items,
    get_combo_case_list,
    set_combo_case_list,
)


class FakeRespCombo:
    def __init__(self, result):
        self.result = result
        self.set_calls = []

    def GetCaseList_1(self, name, number_items, case_types, case_names, mode_numbers):
        return self.result

    def SetCaseList_1(self, name, case_type, case_name, mode_number, scale_factor):
        self.set_calls.append((name, case_type, case_name, mode_number, scale_factor))
        return 0


class FakeModel:
    def __init__(self, result):
        self.RespCombo = FakeRespCombo(result)


def test_get_combo_case_list_reads_scale_factors_from_six_item_return_shape():
    model = FakeModel(
        [
            2,
            (0, 1),
            ("DEAD", "COMB1"),
            (0, 3),
            (1.2, 0.8),
            0,
        ]
    )

    case_types, case_names, factors = get_combo_case_list(model, "ENVELOPE")

    assert case_types == [ComboCaseType.LOAD_CASE, ComboCaseType.LOAD_COMBO]
    assert case_names == ["DEAD", "COMB1"]
    assert factors == [1.2, 0.8]


def test_get_combo_case_items_preserves_mode_numbers():
    model = FakeModel(
        [
            2,
            (0, 1),
            ("DEAD", "MODAL_COMBO"),
            (0, 4),
            (1.0, 0.5),
            0,
        ]
    )

    items = get_combo_case_items(model, "ENVELOPE")

    assert [item.case_type for item in items] == [
        ComboCaseType.LOAD_CASE,
        ComboCaseType.LOAD_COMBO,
    ]
    assert [item.case_name for item in items] == ["DEAD", "MODAL_COMBO"]
    assert [item.mode_number for item in items] == [0, 4]
    assert [item.scale_factor for item in items] == [1.0, 0.5]


def test_get_combo_case_list_supports_legacy_five_item_return_shape():
    model = FakeModel([1, (0,), ("DEAD",), (2.5,), 0])

    case_types, case_names, factors = get_combo_case_list(model, "COMB")
    items = get_combo_case_items(model, "COMB")

    assert case_types == [ComboCaseType.LOAD_CASE]
    assert case_names == ["DEAD"]
    assert factors == [2.5]
    assert items[0].mode_number == 0


def test_set_combo_case_list_keeps_default_mode_number_zero():
    model = FakeModel([0, (), (), (), (), 0])

    ret = set_combo_case_list(model, "COMB", ComboCaseType.LOAD_CASE, "DEAD", 1.4)

    assert ret == 0
    assert model.RespCombo.set_calls == [("COMB", 0, "DEAD", 0, 1.4)]
