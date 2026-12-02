# -*- coding: utf-8 -*-
"""Unit tests for RIGIDSECTION handling in sap2ansys export."""

import pytest as _pytest
_pytest.importorskip('examples.sap2ansys', reason="Optional workstation example is not included in this checkout")



class FakePointObj:
    def __init__(self):
        self.coords = {
            "1": (0.0, 0.0, 0.0),
            "2": (1000.0, 0.0, 0.0),
            "3": (1000.0, 1000.0, 0.0),
            "4": (0.0, 1000.0, 0.0),
        }

    def GetNameList(self, number_names, names):
        point_names = list(self.coords)
        return len(point_names), point_names, 0

    def GetCoordCartesian(self, name, x, y, z):
        return (*self.coords[str(name)], 0)

    def GetRestraint(self, name):
        return [False, False, False, False, False, False], 0


class FakePropMaterial:
    def GetNameList(self, number_names, names):
        return 1, ["STEEL"], 0

    def GetMPIsotropic(self, mat_name, e, nu, alpha, g):
        return 200000.0, 0.3, 1.2e-5, 0

    def GetWeightAndMass(self, mat_name, weight, mass):
        return 0.0, 7.85e-9, 0


class FakePropFrame:
    def GetNameList(self, number_names, names):
        return 2, ["R1", " rigidsection "], 0

    def GetNonPrismatic(self, *args):
        raise RuntimeError("not nonprismatic")

    def GetPipe(self, sec_name):
        raise RuntimeError("not pipe")

    def GetISection(self, sec_name):
        raise RuntimeError("not I")

    def GetTube(self, sec_name):
        raise RuntimeError("not tube")

    def GetRectangle(self, sec_name):
        if str(sec_name).strip().upper() == "RIGIDSECTION":
            raise RuntimeError("rigid section has no rectangle definition")
        return "", "STEEL", 300.0, 200.0, 0, "", "", 0

    def GetSDSection(self, sec_name):
        raise RuntimeError("not SD")


class FakeFrameObj:
    def GetNameList(self, number_names, names):
        return 2, ["1", "RIG-A"], 0

    def GetSection(self, frame_name, prop_name, s_auto):
        if str(frame_name) == "RIG-A":
            return " rigidsection ", "", 0
        return "R1", "", 0

    def GetPoints(self, frame_name, point_i, point_j):
        if str(frame_name) == "RIG-A":
            return "3", "4", 0
        return "1", "2", 0

    def GetReleases(self, frame_name):
        return [False] * 6, [False] * 6, 0


class FakeCableObj:
    def GetNameList(self, number_names, names):
        return 0, [], 0


class FakeAreaObj:
    def GetNameList(self, number_names, names):
        return 0, [], 0


class FakeGroupDef:
    def GetNameList(self, number_names, names):
        return 1, ["RIGID_GROUP"], 0

    def GetAssignments(self, group_name, number_items, object_types, object_names):
        return 3, [2, 2, 1], ["1", "RIG-A", "3"], 0


class FakeSapModel:
    def __init__(self):
        self.PointObj = FakePointObj()
        self.PropMaterial = FakePropMaterial()
        self.PropFrame = FakePropFrame()
        self.FrameObj = FakeFrameObj()
        self.CableObj = FakeCableObj()
        self.AreaObj = FakeAreaObj()
        self.GroupDef = FakeGroupDef()
        self.units = None

    def SetPresentUnits(self, units):
        self.units = units
        return 0


def test_rigidsection_frames_export_as_cp_and_not_frame_elements(tmp_path):
    from examples.sap2ansys import export_to_apdl

    export_to_apdl(FakeSapModel(), output_path=str(tmp_path / "main.mac"), renumber=False)

    main_text = (tmp_path / "main.mac").read_text(encoding="utf-8")
    assert "Frame_Define_Ansys.mac" in main_text
    assert "Cp_ANSYS.mac" in main_text
    assert main_text.find("Frame_Define_Ansys.mac") < main_text.find("Cp_ANSYS.mac")
    assert main_text.find("Cp_ANSYS.mac") < main_text.find("Areas_Ansys.mac")

    frame_define_text = (tmp_path / "Frame_Define_Ansys.mac").read_text(encoding="utf-8")
    assert "EN, 1, 1, 2" in frame_define_text
    assert "EN, RIG-A" not in frame_define_text

    frame_sections_text = (tmp_path / "Frame_Section_Ansys.mac").read_text(encoding="utf-8")
    assert "rigidsection" not in frame_sections_text.lower()

    cp_text = (tmp_path / "Cp_ANSYS.mac").read_text(encoding="utf-8")
    expected_cp_lines = [
        "CP, 1, UX, 3, 4",
        "CP, 2, UY, 3, 4",
        "CP, 3, UZ, 3, 4",
        "CP, 4, ROTX, 3, 4",
        "CP, 5, ROTY, 3, 4",
        "CP, 6, ROTZ, 3, 4",
    ]
    for line in expected_cp_lines:
        assert line in cp_text
    assert cp_text.count("CP,") == 6

    groups_text = (tmp_path / "Groups_Ansys.mac").read_text(encoding="utf-8")
    assert "ESEL, A, ELEM, , 1" in groups_text
    assert "ESEL, A, ELEM, , RIG-A" not in groups_text
    assert "RIG-A" in groups_text
