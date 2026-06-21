# -*- coding: utf-8 -*-

from PySap2000.analyze.analyze import restore_undeformed_geometry


class FakeAnalyze:
    def __init__(self):
        self.calls = []

    def ModifyUnDeformedGeometry(self, case_name, scale_factor, stage, original):
        self.calls.append((case_name, scale_factor, stage, original))
        return 0


class FakeModel:
    def __init__(self):
        self.Analyze = FakeAnalyze()


def test_restore_undeformed_geometry_uses_original_geometry_switch():
    model = FakeModel()

    assert restore_undeformed_geometry(model) == 0
    assert model.Analyze.calls == [("", 1.0, 0, True)]
