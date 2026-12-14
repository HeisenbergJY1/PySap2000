# 示例代码库

以下示例连接已经运行的 SAP2000。先打开并保存测试模型；设置明确单位后再
创建或读取数据。创建示例使用未占用的名称，并假设 `W14X30` 截面已定义；
荷载与结果示例假设节点、杆件及 `DEAD` 荷载模式/工况已存在。请在模型副本上试用。

## 1. 基础操作

### 连接和创建简单模型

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

---

## 2. 批量操作

### 批量创建节点网格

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

---

## 3. 添加支座和荷载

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

---

## 4. 运行分析并获取结果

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

---

## 5. 错误处理最佳实践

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

---

## 6. 对只读查询使用重试机制

仅对可以安全重复的读取重试。写入或分析回执不明确时，先核对模型与已完成步骤。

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
