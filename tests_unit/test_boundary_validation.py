"""Reject invalid engineering input before touching the model."""
import pytest

pytestmark = pytest.mark.smoke
from PySap2000.point.support import set_point_restraint
from PySap2000.loads.point_load import set_point_load_force
from PySap2000.structure_core import Material
from PySap2000.section.frame_section import FrameSection, FrameSectionType
from PySap2000.database_tables import DatabaseTables, TableData
from PySap2000.edit.edit_general import extrude_frame_to_area_linear

class NoCOM:
    def __getattr__(self, name):
        pytest.fail("Invalid input reached COM: " + name)

@pytest.mark.parametrize("values", [[True], [True] * 7, [1] * 6])
def test_invalid_restraint(values):
    with pytest.raises((ValueError, TypeError)):
        set_point_restraint(NoCOM(), "P", values)

@pytest.mark.parametrize("values", [[1.0], [0.] * 7, [0., 0., float("nan"), 0., 0., 0.]])
def test_invalid_force(values):
    with pytest.raises((ValueError, TypeError)):
        set_point_load_force(NoCOM(), "P", "DEAD", values)

@pytest.mark.parametrize("values", [dict(e=-1), dict(e=200., u=0.5), dict(e=200., w=-1), dict(e=float("nan"))])
def test_invalid_material(values):
    with pytest.raises((ValueError, TypeError)):
        Material(name="M", **values)._create(NoCOM())

@pytest.mark.parametrize("section", [
    FrameSection(name="R", material="M", property_type=FrameSectionType.RECTANGULAR, height=-1, width=1),
    FrameSection(name="P", material="M", property_type=FrameSectionType.PIPE, outer_diameter=1, wall_thickness=0.6),
])
def test_invalid_section(section):
    with pytest.raises((ValueError, TypeError)):
        section._create(NoCOM())


def test_invalid_table_shape():
    with pytest.raises(ValueError):
        DatabaseTables.set_table_for_editing(NoCOM(), TableData(table_key="T", field_keys=["A", "B"], num_records=2, data=["1"]))

@pytest.mark.parametrize("count,names,dx", [(0,["F"],1), (1.5,["F"],1), (1,"F",1), (1,["F"],float("inf"))])
def test_invalid_extrusion(count,names,dx):
    with pytest.raises((ValueError, TypeError)):
        extrude_frame_to_area_linear(NoCOM(),count,dx,0,0,names=names)
