```python
from PySap2000 import Application
from PySap2000.global_parameters import Units, UnitSystem

# Connect to running instance (default)
with Application() as app:
    model = app.model
    Units.set_present_units(model, UnitSystem.KN_M_C)
    # work with model

# Attach to a specific running SAP2000 process (optional).
# with Application(process_id=1234) as app:
#     model = app.model

# Start a new instance using automatic executable discovery.
with Application(attach_to_instance=False) as app:
    model = app.model
    Units.set_present_units(model, UnitSystem.KN_M_C)
    # work with model
```

```python
from PySap2000.structure_core import Point, Frame

# Create nodes
app.create_object(Point(no=1, x=0, y=0, z=0))
app.create_object(Point(no=2, x=10, y=0, z=0))

# Create frame
app.create_object(Frame(no=1, start_point=1, end_point=2, section="W14X30"))
```

```python
from PySap2000.point import set_point_restraint
from PySap2000.frame import set_frame_section

# Fixed support
set_point_restraint(app.model, "1", [True]*6)

# Assign section
set_frame_section(app.model, "1", "W14X30")
```

```python
from PySap2000.loads import set_point_load_force

# Global (Fx, Fy, Fz, Mx, My, Mz)
set_point_load_force(
    app.model, "2", "DEAD",
    forces=(0.0, 0.0, -10.0, 0.0, 0.0, 0.0),
)
```

```python
# Save the model, then run analysis.
app.save_model()
app.calculate()

# Or use analyze module
from PySap2000.analyze import run_analysis
run_analysis(app.model)
```

```python
from PySap2000.results import PointResults, FrameResults, result_output_selection

point_results = PointResults(app.model)
disp = point_results.get_displacement("2", load_case="DEAD")

frame_results = FrameResults(app.model)
with result_output_selection(app.model, load_cases=["DEAD"]):
    forces = frame_results.forces("1")
```

```python
from PySap2000 import Application
from PySap2000.structure_core import Point, Frame
from PySap2000.global_parameters import Units, UnitSystem

# 连接到 SAP2000
with Application() as app:
    # 设置单位
    Units.set_present_units(app.model, UnitSystem.KN_M_C)

    # 创建节点
    app.create_object(Point(no=1, x=0, y=0, z=0))
    app.create_object(Point(no=2, x=10, y=0, z=0))

    # 创建杆件
    app.create_object(Frame(no=1, start_point=1, end_point=2, section="W14X30"))

    print("模型创建成功！")
```

```python
from PySap2000 import Application
from PySap2000.structure_core import Point
from PySap2000.global_parameters import Units, UnitSystem

with Application() as app:
    Units.set_present_units(app.model, UnitSystem.KN_M_C)
    # 创建 10x10 节点网格
    points = []
    for i in range(10):
        for j in range(10):
            no = i * 10 + j + 1
            points.append(Point(no=no, x=i*5, y=j*5, z=0))

    # 批量创建（自动管理视图刷新）
    result = app.create_objects(points)
    print(f"创建成功 {result.created} 个节点")
```

```python
from PySap2000 import Application
from PySap2000.point import set_point_restraint
from PySap2000.loads import set_point_load_force
from PySap2000.global_parameters import Units, UnitSystem

with Application() as app:
    Units.set_present_units(app.model, UnitSystem.KN_M_C)
    # 添加固定支座
    set_point_restraint(app.model, "1", [True]*6)

    # 添加节点荷载
    set_point_load_force(app.model, "2", "DEAD", (0, 0, -100, 0, 0, 0))

    print("支座和荷载添加完成")
```

```python
from PySap2000 import Application
from PySap2000.results import PointResults, FrameResults, result_output_selection
from PySap2000.global_parameters import Units, UnitSystem

with Application() as app:
    Units.set_present_units(app.model, UnitSystem.KN_M_C)
    # 先保存，再运行分析
    app.save_model()
    app.calculate()

    # 获取节点位移
    point_results = PointResults(app.model)
    disp = point_results.get_displacement("2", load_case="DEAD")
    print(f"节点2位移: UZ = {disp.uz:.3f} m")

    # 获取杆件内力
    frame_results = FrameResults(app.model)
    with result_output_selection(app.model, load_cases=["DEAD"]):
        forces = frame_results.forces("1")
    print(f"杆件1轴力: P = {forces[0].p:.2f} kN")
```

```python
from PySap2000 import Application
from PySap2000.exceptions import SAP2000NotRunningError, ConnectionError
from PySap2000.logger import setup_logger
from PySap2000.global_parameters import Units, UnitSystem

# 启用日志
setup_logger(level="INFO", log_file="app.log")

try:
    with Application(model_file="bridge.sdb") as app:
        Units.set_present_units(app.model, UnitSystem.KN_M_C)
        app.save_model()
        app.calculate()

except SAP2000NotRunningError:
    print("错误：请先启动 SAP2000 并打开模型")

except ConnectionError as e:
    print(f"连接错误：{e}")
    if e.details:
        print(f"详情：{e.details}")

except Exception as e:
    print(f"未知错误：{e}")
```

```python
from PySap2000 import Application
from PySap2000.utils.retry import retry_on_com_error
from PySap2000.structure_core import Frame
from PySap2000.global_parameters import Units, UnitSystem

@retry_on_com_error(max_retries=3, delay=1.0, backoff=2.0)
def read_frame_names_with_retry(app):
    """重试读取杆件名称，不执行建模或分析。"""
    return Frame.get_name_list(app.model)

with Application() as app:
    Units.set_present_units(app.model, UnitSystem.KN_M_C)
    names = read_frame_names_with_retry(app)
    print(f"杆件数量: {len(names)}")
```
