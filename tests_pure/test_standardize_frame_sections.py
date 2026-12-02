# -*- coding: utf-8 -*-
"""Pure tests for the frame-section standardization example script."""

from __future__ import annotations

import pytest as _pytest
_pytest.importorskip('examples.standardize_frame_sections', reason="Optional workstation example is not included in this checkout")


from types import SimpleNamespace


class FakePropFrame:
    def __init__(self, names):
        self.names = list(names)
        self.rename_calls = []
        self.deleted = []
        self.nonprismatic_updates = []

    def GetNameList(self, number_names=0, names=None):
        return len(self.names), list(self.names), 0

    def ChangeName(self, old_name, new_name):
        self.rename_calls.append((old_name, new_name))
        if old_name not in self.names:
            return 8
        if new_name in self.names:
            return 9

        index = self.names.index(old_name)
        self.names[index] = new_name
        return 0

    def Delete(self, name):
        self.deleted.append(name)
        if name in self.names:
            self.names.remove(name)
            return 0
        return 8

    def SetNonPrismatic(
        self,
        name,
        number_items,
        start_secs,
        end_secs,
        lengths,
        length_types,
        ei33,
        ei22,
    ):
        self.nonprismatic_updates.append(
            (
                name,
                number_items,
                list(start_secs),
                list(end_secs),
                list(lengths),
                list(length_types),
                list(ei33),
                list(ei22),
            )
        )
        return 0


class FakeFrameObj:
    def __init__(self, assignments):
        self.assignments = dict(assignments)
        self.set_section_calls = []

    def GetNameList(self, number_names=0, names=None):
        frame_names = list(self.assignments)
        return len(frame_names), frame_names, 0

    def GetSection(self, frame_name, *args):
        return self.assignments[str(frame_name)], "", 0

    def SetSection(self, frame_name, section_name, item_type):
        self.set_section_calls.append((frame_name, section_name, item_type))
        self.assignments[str(frame_name)] = section_name
        return 0


class FakeModel:
    def __init__(self, sections, assignments=None, locked=False):
        self.sections = dict(sections)
        self.PropFrame = FakePropFrame(list(sections))
        self.FrameObj = FakeFrameObj(assignments or {})
        self.locked = locked
        self.lock_changes = []
        self.unit_changes = []
        self.current_units = 6

    def GetPresentUnits(self):
        return self.current_units

    def SetPresentUnits(self, units):
        self.unit_changes.append(units)
        self.current_units = int(units)
        return 0

    def GetModelIsLocked(self):
        return self.locked

    def SetModelIsLocked(self, locked):
        self.lock_changes.append(locked)
        self.locked = locked
        return 0


def _pipe(module, name, diameter=219.1, thickness=8.4, material="Q355B"):
    return SimpleNamespace(
        name=name,
        property_type=module.FrameSectionType.PIPE,
        material=material,
        outer_diameter=diameter,
        wall_thickness=thickness,
    )


def _i_section(
    module,
    name,
    height,
    width,
    web_thickness,
    flange_thickness,
    material="Q355B",
):
    return SimpleNamespace(
        name=name,
        property_type=module.FrameSectionType.I_SECTION,
        material=material,
        height=height,
        width=width,
        web_thickness=web_thickness,
        flange_thickness=flange_thickness,
        bottom_flange_width=width,
        bottom_flange_thickness=flange_thickness,
        fillet_radius=0.0,
    )


def _box(
    module,
    name,
    bottom_flange_thickness,
    material="Q355B",
):
    return SimpleNamespace(
        name=name,
        property_type=module.FrameSectionType.BOX,
        material=material,
        height=500.0,
        width=300.0,
        web_thickness=10.0,
        flange_thickness=12.0,
        bottom_flange_thickness=bottom_flange_thickness,
    )


def _patch_frame_section_lookup(monkeypatch, module):
    monkeypatch.setattr(
        module.FrameSection,
        "get_by_name",
        staticmethod(lambda model, name: model.sections[name]),
    )


def test_pipe_standard_name_uses_type_dimensions_and_material():
    from examples import standardize_frame_sections as module

    section = _pipe(module, "messy")

    assert module.build_standard_section_name(section) == "P219x8-Q355B"
    assert (
        module.build_standard_section_name(section, precision=1)
        == "P219.1x8.4-Q355B"
    )
    assert (
        module.build_standard_section_name(section, include_material=False)
        == "P219x8"
    )


def test_variable_section_name_starts_with_var_and_uses_child_shapes():
    from examples import standardize_frame_sections as module

    sections = {
        "Var1": SimpleNamespace(
            name="Var1",
            property_type=module.FrameSectionType.VARIABLE,
            material="Q355B",
            np_start_secs=["Start"],
            np_end_secs=["End"],
            np_lengths=[1.0],
            np_length_types=[1],
            np_ei33=[1],
            np_ei22=[1],
        ),
        "Start": _i_section(module, "Start", 700, 300, 12, 18),
        "End": _i_section(module, "End", 500, 250, 10, 16),
    }

    name = module.build_standard_section_name(
        sections["Var1"],
        section_resolver=lambda section_name: sections[section_name],
    )

    assert name == "Var-H700x300x12x18-TO-H500x250x10x16-Q355B"


def test_sd_section_name_starts_with_sd_and_uses_stable_feature_code():
    from examples import standardize_frame_sections as module

    section_a = SimpleNamespace(
        name="CustomA",
        property_type=module.FrameSectionType.SD,
        material="Q355B",
        area=1234.0,
        as2=1200.0,
        as3=1100.0,
        torsion=99.0,
        i22=4567.0,
        i33=7654.0,
    )
    section_b = SimpleNamespace(**{**section_a.__dict__, "name": "CustomB"})

    name_a = module.build_standard_section_name(section_a)
    name_b = module.build_standard_section_name(section_b)

    assert name_a.startswith("SD-Q355B-A")
    assert name_a == name_b


def test_duplicate_sections_get_numbered_names_without_merging(monkeypatch):
    from examples import standardize_frame_sections as module

    _patch_frame_section_lookup(monkeypatch, module)
    model = FakeModel(
        {
            "messy-a": _pipe(module, "messy-a"),
            "messy-b": _pipe(module, "messy-b"),
        },
        assignments={"F1": "messy-a", "F2": "messy-b"},
    )

    summary = module.standardize_frame_sections(model)

    assert summary["conflicts"] == []
    assert summary["renamed_sections"] == [
        ("messy-a", "P219x8-Q355B-1"),
        ("messy-b", "P219x8-Q355B-2"),
    ]
    assert summary["merged_sections"] == []
    assert model.FrameObj.assignments["F2"] == "messy-b"
    assert model.PropFrame.deleted == []
    assert model.PropFrame.names == ["P219x8-Q355B-1", "P219x8-Q355B-2"]


def test_merge_updates_variable_section_child_references(monkeypatch):
    from examples import standardize_frame_sections as module

    _patch_frame_section_lookup(monkeypatch, module)
    model = FakeModel(
        {
            "Var1": SimpleNamespace(
                name="Var1",
                property_type=module.FrameSectionType.VARIABLE,
                material="Q355B",
                np_start_secs=["left"],
                np_end_secs=["right"],
                np_lengths=[1.0],
                np_length_types=[1],
                np_ei33=[1],
                np_ei22=[1],
            ),
            "left": _i_section(module, "left", 1200, 450, 10, 22),
            "right": _i_section(module, "right", 1200, 450, 10, 22),
        },
        assignments={"F1": "Var1"},
    )

    summary = module.standardize_frame_sections(model)

    assert summary["conflicts"] == []
    assert ("right", "H1200x450x10x22-Q355B-2") in summary["renamed_sections"]
    assert summary["merged_sections"] == []
    assert model.PropFrame.nonprismatic_updates == [
        (
            "Var-H1200x450x10x22-TO-H1200x450x10x22-Q355B",
            1,
            ["H1200x450x10x22-Q355B-1"],
            ["H1200x450x10x22-Q355B-2"],
            [1.0],
            [1],
            [1],
            [1],
        )
    ]
    assert "H1200x450x10x22-Q355B-2" in model.PropFrame.names


def test_different_sections_with_same_standard_name_get_numbered_suffixes(monkeypatch):
    from examples import standardize_frame_sections as module

    _patch_frame_section_lookup(monkeypatch, module)
    model = FakeModel(
        {
            "box-a": _box(module, "box-a", bottom_flange_thickness=12.0),
            "box-b": _box(module, "box-b", bottom_flange_thickness=14.0),
        },
        assignments={"F1": "box-a", "F2": "box-b"},
    )

    summary = module.standardize_frame_sections(model)

    assert summary["conflicts"] == []
    assert summary["renamed_sections"] == [
        ("box-a", "B500x300x10x12-Q355B-1"),
        ("box-b", "B500x300x10x12-Q355B-2"),
    ]
    assert model.PropFrame.deleted == []
    assert model.FrameObj.set_section_calls == []
    assert model.PropFrame.names == [
        "B500x300x10x12-Q355B-1",
        "B500x300x10x12-Q355B-2",
    ]
