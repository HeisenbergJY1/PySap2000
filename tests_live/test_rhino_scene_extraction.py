"""Scene directions verified against an owned SAP2000 model."""

import pytest
from PySap2000.com_helper import com_ret
from PySap2000.visualization import extract_scene


def test_scene_native_coordinate_systems(live_model, record_native):
    model = live_model
    print("SAP2000 runtime:", model.GetVersion())
    assert com_ret(model.PointObj.AddCartesian(0.0, 0.0, 0.0, "p1", "p1")) == 0
    assert com_ret(model.PointObj.AddCartesian(2.0, 0.0, 0.0, "p2", "p2")) == 0
    assert com_ret(model.PointObj.SetRestraint("p1", [True, False, False, False, False, True])) == 0
    assert com_ret(model.PointObj.SetLocalAxes("p1", 90.0, 0.0, 0.0)) == 0
    assert com_ret(model.PropMaterial.SetMaterial("scene-steel", 1)) == 0
    assert com_ret(model.PropFrame.SetRectangle("scene-R", "scene-steel", 0.4, 0.2)) == 0
    assert com_ret(model.FrameObj.AddByPoint("p1", "p2", "f", "scene-R", "f")) == 0
    point = model.PointObj.GetTransformationMatrix("p1", [0.0] * 9, True)
    frame = model.FrameObj.GetTransformationMatrix("f", [0.0] * 9)
    record_native("scene_point_matrix", point)
    record_native("scene_frame_matrix", frame)
    print("POINT MATRIX", point)
    print("FRAME MATRIX", frame)
    scene = extract_scene(model)
    support = next(r for r in scene.restraints if r.node == "p1")
    assert support.local_axes[0] == pytest.approx((0.0, 1.0, 0.0), abs=1e-8)
    member = next(f for f in scene.frames if f.name == "f")
    assert member.local_axes[0] == pytest.approx((1.0, 0.0, 0.0))
    assert member.local_axes[1] == pytest.approx((0.0, 0.0, 1.0))
