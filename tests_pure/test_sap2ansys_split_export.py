# -*- coding: utf-8 -*-
"""Pure tests for split ANSYS APDL export."""

import pytest as _pytest
_pytest.importorskip('examples.sap2ansys', reason="Optional workstation example is not included in this checkout")


from pathlib import Path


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
        if str(name) == "1":
            return [True, True, True, False, False, False], 0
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
        return 1, ["R1"], 0

    def GetNonPrismatic(self, *args):
        raise RuntimeError("not nonprismatic")

    def GetPipe(self, sec_name):
        raise RuntimeError("not pipe")

    def GetISection(self, sec_name):
        raise RuntimeError("not I")

    def GetTube(self, sec_name):
        raise RuntimeError("not tube")

    def GetRectangle(self, sec_name):
        return "", "STEEL", 300.0, 200.0, 0, "", "", 0

    def GetSDSection(self, sec_name):
        raise RuntimeError("not SD")


class FakeFrameObj:
    def GetNameList(self, number_names, names):
        return 1, ["1"], 0

    def GetSection(self, frame_name, prop_name, s_auto):
        return "R1", "", 0

    def GetPoints(self, frame_name, point_i, point_j):
        return "1", "2", 0

    def GetReleases(self, frame_name):
        return [False] * 6, [False] * 6, 0


class FakeCableObj:
    def GetNameList(self, number_names, names):
        return 0, [], 0


class FakeAreaObj:
    def GetNameList(self, number_names, names):
        return 1, ["200"], 0

    def GetPoints(self, area_name):
        return 4, ["1", "2", "3", "4"], 0


class FakeGroupDef:
    def GetNameList(self, number_names, names):
        return 1, ["测试组"], 0

    def GetAssignments(self, group_name, number_items, object_types, object_names):
        return 4, [1, 2, 3, 5], ["1", "1", "9999", "200"], 0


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


def test_export_to_apdl_writes_split_files_and_main_inputs(tmp_path):
    from examples.sap2ansys import export_to_apdl

    main_file = tmp_path / "main.mac"
    result = export_to_apdl(FakeSapModel(), output_path=str(main_file), renumber=False)

    expected_files = {
        "main.mac",
        "Joints_Ansys.mac",
        "Material_Isotropic_Ansys.mac",
        "Frame_Section_Ansys.mac",
        "Frame_Define_Ansys.mac",
        "Cp_ANSYS.mac",
        "Restrains_Ansys.mac",
        "Groups_Ansys.mac",
        "Areas_Ansys.mac",
    }
    assert Path(result) == main_file
    assert {path.name for path in tmp_path.iterdir()} == expected_files

    main_text = main_file.read_text(encoding="utf-8")
    expected_order = [
        "/PREP7",
        "Joints_Ansys.mac",
        "Material_Isotropic_Ansys.mac",
        "Frame_Section_Ansys.mac",
        "Frame_Define_Ansys.mac",
        "Cp_ANSYS.mac",
        "Areas_Ansys.mac",
        "Groups_Ansys.mac",
        "/SOLU",
        "Restrains_Ansys.mac",
    ]
    cursor = -1
    for text in expected_order:
        pos = main_text.find(text)
        assert pos > cursor
        cursor = pos

    restraints_text = (tmp_path / "Restrains_Ansys.mac").read_text(encoding="utf-8")
    assert "D, 1, UX, 0" in restraints_text
    assert "COMBIN14" not in restraints_text
    assert "\nR," not in restraints_text
    assert "70001" not in restraints_text

    frame_define_text = (tmp_path / "Frame_Define_Ansys.mac").read_text(encoding="utf-8")
    assert "/prep7" in frame_define_text
    assert "!单元选择" in frame_define_text
    assert "ET, 1, Beam188" in frame_define_text
    assert "keyopt,1, 3, 2" in frame_define_text
    assert "EN, 1, 1, 2" in frame_define_text
    assert "LINK10" not in frame_define_text

    cp_text = (tmp_path / "Cp_ANSYS.mac").read_text(encoding="utf-8")
    assert "CP," not in cp_text

    areas_text = (tmp_path / "Areas_Ansys.mac").read_text(encoding="utf-8")
    assert "LOCAL,11,0,0,0,0" in areas_text
    assert "/PREP7" in areas_text
    assert "ET,154,SURF154,,1,,1" in areas_text
    assert "R,154,,,,,,,0.1,0.1,0.1" in areas_text
    assert "TYPE, 154" in areas_text
    assert "REAL, 154" in areas_text
    assert "esys,11" in areas_text
    assert "EN, 200, 1, 2, 3, 4" in areas_text
    assert areas_text.strip().endswith("esys,0")
    assert "SHELL181" not in areas_text

    groups_text = (tmp_path / "Groups_Ansys.mac").read_text(encoding="utf-8")
    assert "9999" not in groups_text


def test_export_to_apdl_prints_text_progress(tmp_path, capsys):
    from examples.sap2ansys import export_to_apdl

    export_to_apdl(FakeSapModel(), output_path=str(tmp_path / "main.mac"), renumber=False)

    stdout = capsys.readouterr().out
    assert "导出进度" in stdout
    assert "1/9 Joints_Ansys.mac" in stdout
    assert "9/9 main.mac" in stdout
