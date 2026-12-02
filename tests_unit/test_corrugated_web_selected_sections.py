"""Selected-frame isolation tests for corrugated-web property writes."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

pytest.importorskip("PySap2000.examples.Project.apply_corrugated_web_modifiers", reason="Optional project example is not included in the core library")
pytest.importorskip("PySap2000.examples.Project.check_corrugated_web_beam", reason="Optional project example is not included in the core library")


from PySap2000.examples.Project.apply_corrugated_web_modifiers import apply, prepare
from PySap2000.examples.corrugated_web_common import Corrugation
from PySap2000.section import FrameSection, FrameSectionType


def i_section(name, height, width=400, tf=20, tw=10):
    return FrameSection(name=name, property_type=FrameSectionType.I_SECTION,
                        material="Q355B", height=height, width=width,
                        flange_thickness=tf, web_thickness=tw,
                        bottom_flange_width=width, bottom_flange_thickness=tf,
                        color=123, notes="original section")


class SectionModel:
    def __init__(self, sections, assignments):
        self.sections = {section.name: deepcopy(section) for section in sections}
        self.assignments = dict(assignments)
        self.modifiers = {section.name: [1.0] * 8 for section in sections}
        self.frame_modifiers = {frame: [1.0] * 8 for frame in assignments}
        self.np_offsets = {frame: (0.0, 0.0) for frame in assignments}
        self.writes = []
        self.fail_assignment = None
        self.fail_modifiers = None
        self.current_units = 5
        self.FrameObj = SimpleNamespace(
            GetNameList=lambda *_: (len(self.assignments), list(self.assignments), 0),
            GetSection=lambda frame: (self.assignments[frame], "", 0),
            SetSection=self.set_section,
            GetSectionNonPrismatic=lambda frame, *_:
                (self.assignments[frame], *self.np_offsets[frame], 0),
            GetPoints=lambda frame, *_: ("P1", "P2", 0),
            GetModifiers=lambda frame, *_: (self.frame_modifiers[frame], 0))
        self.PointObj = SimpleNamespace(
            GetCoordCartesian=lambda name: (0.0 if name == "P1" else 12000.0, 0, 0, 0))
        self.PropFrame = SimpleNamespace(
            GetModifiers=lambda name, *_: (self.modifiers[name], 0),
            SetModifiers=self.set_modifiers,
            GetNameList=lambda *_: (len(self.sections), list(self.sections), 0),
            GetSectProps=self.section_properties,
            SetISection_1=self.create_i_section,
            SetNonPrismatic=self.create_nonprismatic,
            Delete=self.delete)

    def GetPresentUnits(self):
        return self.current_units

    def GetModelIsLocked(self):
        return False

    def set_section(self, frame, name, item_type=0, rel_start=0.0, total_length=0.0):
        self.writes.append(("assign", frame, name, item_type, rel_start, total_length))
        if self.fail_assignment == frame:
            self.fail_assignment = None
            return 1
        self.assignments[frame] = name
        self.np_offsets[frame] = (total_length, rel_start)
        return 0

    def set_modifiers(self, name, values):
        self.writes.append(("modifiers", name, list(values)))
        if self.fail_modifiers == name:
            self.fail_modifiers = None
            return 1
        self.modifiers[name] = list(values)
        return 0

    def create_i_section(self, name, material, height, width, tf, tw, bw, btf,
                         fillet, color=-1, notes="", guid=""):
        self.writes.append(("create", name))
        self.sections[name] = FrameSection(
            name=name, property_type=FrameSectionType.I_SECTION, material=material,
            height=height, width=width, flange_thickness=tf, web_thickness=tw,
            bottom_flange_width=bw, bottom_flange_thickness=btf,
            fillet_radius=fillet, color=color, notes=notes, guid=guid)
        self.modifiers[name] = [1.0] * 8
        return 0

    def create_nonprismatic(self, name, count, starts, ends, lengths, types, ei33, ei22,
                            color=-1, notes="", guid=""):
        self.writes.append(("create_np", name))
        self.sections[name] = FrameSection(
            name=name, property_type=FrameSectionType.VARIABLE,
            material=self.sections[starts[0]].material,
            np_num_segments=count, np_start_secs=list(starts), np_end_secs=list(ends),
            np_lengths=list(lengths), np_length_types=list(types),
            np_ei33=list(ei33), np_ei22=list(ei22), color=color, notes=notes, guid=guid)
        self.modifiers[name] = [1.0] * 8
        return 0

    def section_properties(self, name, *_):
        sec = self.sections[name]
        hw = sec.height - 2 * sec.flange_thickness
        af = sec.width * sec.flange_thickness
        area = 2 * af + hw * sec.web_thickness
        i33 = sec.width * sec.height**3 / 12 - (sec.width - sec.web_thickness) * hw**3 / 12
        i22 = 2 * sec.flange_thickness * sec.width**3 / 12 + hw * sec.web_thickness**3 / 12
        return (area, sec.height * sec.web_thickness, af, 1.0, i22, i33, *([0.0] * 6), 0)

    def delete(self, name):
        self.writes.append(("delete", name))
        del self.sections[name]
        del self.modifiers[name]
        return 0


@pytest.fixture(autouse=True)
def section_reads(monkeypatch):
    monkeypatch.setattr(FrameSection, "get_by_name", staticmethod(
        lambda model, name: deepcopy(model.sections[name])))


def test_each_selected_section_gets_its_own_calculated_modifiers():
    model = SectionModel([i_section("S1600", 1600), i_section("S2000", 2000, 450, 22)],
                         {"223": "S1600", "224": "S2000", "OTHER": "S1600"})
    audit = prepare(model, ["223", "224"], Corrugation())
    original = deepcopy(model.sections)
    assert model.writes == []
    apply(model, audit)
    assert model.assignments["OTHER"] == "S1600"
    assert model.sections["S1600"] == original["S1600"]
    assert model.modifiers["S1600"] == model.modifiers["S2000"] == [1.0] * 8
    row_by_section = {row["section"]: row for row in audit["sections"]}
    for plan in audit["section_copies"]:
        frame = plan["frame"]
        new_section = model.assignments[frame]
        expected = row_by_section[plan["source_assignment"]]["target_modifiers"]
        assert new_section != plan["source_assignment"]
        assert model.modifiers[new_section] == pytest.approx(expected)
    assert model.modifiers[model.assignments["223"]] != model.modifiers[model.assignments["224"]]
    names = set(model.sections)
    repeated = prepare(model, ["223", "224"], Corrugation())
    apply(model, repeated)
    assert set(model.sections) == names
    assert repeated["created_sections"] == []


def nonprismatic_model():
    np = FrameSection(name="TAPER", property_type=FrameSectionType.VARIABLE,
                      material="Q355B", np_num_segments=2,
                      np_start_secs=["LOW", "MID"], np_end_secs=["MID", "HIGH"],
                      np_lengths=[2000, 1], np_length_types=[2, 1],
                      np_ei33=[3, 2], np_ei22=[1, 3], color=456, notes="tapered source")
    return SectionModel([i_section("LOW", 910, 430), i_section("MID", 2140, 510, 24, 11),
                         i_section("HIGH", 2670, 470, 22), np],
                        {"NP1": "TAPER", "NP_OTHER": "TAPER", "I_OTHER": "MID"})


def test_nonprismatic_copy_preserves_segments_variation_and_frame_offsets():
    model = nonprismatic_model()
    model.np_offsets["NP1"] = (12000, 0.0)
    audit = prepare(model, ["NP1"], Corrugation())
    original = deepcopy(model.sections["TAPER"])
    apply(model, audit)
    assert model.assignments["NP_OTHER"] == "TAPER"
    assert model.assignments["I_OTHER"] == "MID"
    copy = model.sections[model.assignments["NP1"]]
    assert copy.np_num_segments == 2
    assert copy.np_lengths == original.np_lengths
    assert copy.np_length_types == original.np_length_types
    assert copy.np_ei33 == original.np_ei33
    assert copy.np_ei22 == original.np_ei22
    assert copy.color == original.color
    assert copy.notes == original.notes
    assert copy.np_start_secs[1] == copy.np_end_secs[0]
    assert all(name not in ("LOW", "MID", "HIGH")
               for name in copy.np_start_secs + copy.np_end_secs)
    assert model.np_offsets["NP1"] == (12000, 0.0)
    assert model.sections["TAPER"] == original
    for source in ("LOW", "MID", "HIGH"):
        assert model.modifiers[source] == [1.0] * 8
    names = set(model.sections)
    apply(model, prepare(model, ["NP1"], Corrugation()))
    assert set(model.sections) == names


def test_name_collision_is_rejected_before_any_writes():
    model = SectionModel([i_section("S", 1600)], {"223": "S", "OTHER": "S"})
    audit = prepare(model, ["223"], Corrugation())
    target = audit["section_copies"][0]["target_assignment"]
    model.sections[target] = i_section(target, 2000)
    model.modifiers[target] = [1.0] * 8
    with pytest.raises(ValueError, match="different properties"):
        apply(model, audit)
    assert model.writes == []


def test_existing_private_copy_used_by_another_frame_is_not_modified():
    model = SectionModel([i_section("S", 1600)], {"223": "S", "OTHER": "S"})
    apply(model, prepare(model, ["223"], Corrugation()))
    assigned = model.assignments["223"]
    model.assignments["OTHER"] = assigned
    before = deepcopy(model.modifiers[assigned])
    audit = prepare(model, ["223"], Corrugation())
    with pytest.raises(ValueError, match="OTHER"):
        apply(model, audit)
    assert model.modifiers[assigned] == before


@pytest.mark.parametrize("failure", ["modifiers", "assignment"])
def test_failed_write_restores_frame_assignments_and_removes_copies(failure):
    model = SectionModel([i_section("S", 1600)], {"223": "S", "224": "S", "OTHER": "S"})
    audit = prepare(model, ["223", "224"], Corrugation())
    if failure == "assignment":
        model.fail_assignment = "224"
    else:
        model.fail_modifiers = audit["section_copies"][1]["target_assignment"]
    with pytest.raises(RuntimeError):
        apply(model, audit)
    assert model.assignments == {"223": "S", "224": "S", "OTHER": "S"}
    assert set(model.sections) == {"S"}
    assert model.modifiers["S"] == [1.0] * 8
    assert audit["rollback_errors"] == []


def test_dimension_change_after_preview_stops_before_writes():
    model = SectionModel([i_section("S", 1600)], {"223": "S", "OTHER": "S"})
    audit = prepare(model, ["223"], Corrugation())
    model.sections["S"].height = 1800
    with pytest.raises(ValueError, match="preview"):
        apply(model, audit)
    assert model.writes == []


@pytest.mark.parametrize("where", ["source", "frame", "parent"])
def test_conflicting_existing_modifiers_are_rejected_before_writes(where):
    model = nonprismatic_model()
    audit = prepare(model, ["NP1"], Corrugation())
    if where == "source":
        model.modifiers["MID"][0] = 0.25
    elif where == "frame":
        model.frame_modifiers["NP1"][5] = 0.5
    else:
        model.modifiers["TAPER"][5] = 0.5
    with pytest.raises(ValueError, match="modifiers"):
        apply(model, audit)
    assert model.writes == []


@pytest.mark.parametrize("change", ["segments", "offsets"])
def test_changed_nonprismatic_assignment_rejects_stale_preview(change):
    model = nonprismatic_model()
    audit = prepare(model, ["NP1"], Corrugation())
    if change == "segments":
        model.sections["TAPER"].np_lengths[0] = 3000.0
    else:
        model.np_offsets["NP1"] = (18000.0, 0.2)
    with pytest.raises(ValueError, match="preview"):
        apply(model, audit)
    assert model.writes == []


def test_nonprismatic_failure_restores_existing_copy_modifiers_and_offsets():
    model = nonprismatic_model()
    model.np_offsets["NP1"] = (12000.0, 0.0)
    apply(model, prepare(model, ["NP1"], Corrugation()))
    plan = prepare(model, ["NP1"], Corrugation())["section_copies"][0]
    first = plan["sections"][0]["target"]
    second = plan["sections"][1]["target"]
    model.modifiers[first] = [1.0] * 8
    model.modifiers[second] = [1.0] * 8
    before_sections = deepcopy(model.sections)
    before_modifiers = deepcopy(model.modifiers)
    before_assignments = deepcopy(model.assignments)
    model.fail_modifiers = second
    audit = prepare(model, ["NP1"], Corrugation())
    with pytest.raises(RuntimeError):
        apply(model, audit)
    assert model.sections == before_sections
    assert model.modifiers == before_modifiers
    assert model.assignments == before_assignments
    assert model.np_offsets["NP1"] == (12000.0, 0.0)
    assert audit["rollback_errors"] == []


def test_nonprismatic_api_reads_color_notes_guid():
    prop = FrameSection(name="NP")
    model = SimpleNamespace(PropFrame=SimpleNamespace(
        GetNonPrismatic=lambda *_: (1, ["LOW"], ["HIGH"], [1.0], [1], [3], [1],
                                   456, "section notes", "source-guid", 0)))
    prop._get_nonprismatic(model)
    assert (prop.color, prop.notes, prop.guid) == (456, "section notes", "source-guid")


@pytest.mark.parametrize("nonprismatic", [False, True])
def test_changing_wave_after_apply_recalculates_without_stacking(nonprismatic):
    model = nonprismatic_model() if nonprismatic else SectionModel(
        [i_section("S", 1600)], {"223": "S", "OTHER": "S"})
    frame = "NP1" if nonprismatic else "223"
    original_assignments = dict(model.assignments)
    original_sections = deepcopy(model.sections)
    default = Corrugation()
    custom = Corrugation(flat=450, slope_projection=300, slope_length=500,
                         wave_height=400, flat_limit=500)
    first = prepare(model, [frame], default)
    apply(model, first)
    first_assignment = model.assignments[frame]
    changed = prepare(model, [frame], custom)
    apply(model, changed)
    for plan in changed["section_copies"]:
        for item in plan["sections"]:
            row = next(row for row in changed["sections"] if row["section"] == item["source"])
            assert model.modifiers[item["target"]] == pytest.approx(row["target_modifiers"])
    assert changed["frames"][0]["uniform_extra_weight_kn_m"] != pytest.approx(
        first["frames"][0]["uniform_extra_weight_kn_m"])
    for other, assigned in original_assignments.items():
        if other != frame:
            assert model.assignments[other] == assigned
    for name, section in original_sections.items():
        assert model.sections[name] == section
        assert model.modifiers[name] == [1.0] * 8
    names = set(model.sections)
    apply(model, prepare(model, [frame], custom))
    assert set(model.sections) == names
    apply(model, prepare(model, [frame], default))
    assert model.assignments[frame] == first_assignment


def test_changed_wave_does_not_overwrite_manual_edits_to_previous_copy():
    model = SectionModel([i_section("S", 1600)], {"223": "S", "OTHER": "S"})
    apply(model, prepare(model, ["223"], Corrugation()))
    current = model.assignments["223"]
    model.modifiers[current][1] = 0.123
    custom = Corrugation(flat=450, slope_projection=300, slope_length=500,
                         wave_height=400, flat_limit=500)
    writes = list(model.writes)
    with pytest.raises(ValueError, match="conflicting modifiers"):
        apply(model, prepare(model, ["223"], custom))
    assert model.writes == writes
