# -*- coding: utf-8 -*-
"""
draw_areas.py - 在 Rhino 中绘制 SAP2000 面单元

从 SAP2000 提取所有 Area 单元的节点坐标，在 Rhino 中绘制为 Surface/Mesh。
需要在 Rhino Python (EditPythonScript / Rhino.Python) 环境中运行。

前置条件:
    - SAP2000 已打开并加载模型
    - Rhino 已打开
    - PySap2000 已安装到 Rhino Python 环境

Usage:
    # 方式1: 在 Rhino Python 编辑器中直接运行本脚本
    
    # 方式2: 在 Rhino Python 中导入使用
    from PySap2000.visualization.rhino.draw_areas import draw_areas_in_rhino
    draw_areas_in_rhino()
    
    # 方式3: 仅绘制指定组的面单元
    draw_areas_in_rhino(group_name="Floor")
    
    # 方式4: 使用已有的 model 对象
    from PySap2000 import Application
    app = Application()
    draw_areas_in_rhino(model=app.model, unit_scale=0.001)
"""

import rhinoscriptsyntax as rs
from typing import List, Optional, Dict, Tuple


def _get_area_data(model, unit_scale: float = 1.0, group_name: str = None) -> List[dict]:
    """
    从 SAP2000 提取面单元数据
    
    Args:
        model: SapModel 对象
        unit_scale: 单位缩放系数 (如 0.001 表示 mm -> m)
        group_name: 按组过滤 (None 表示全部)
        
    Returns:
        面单元数据列表, 每项包含 name, points, section, material, group
    """
    # 获取面单元名称列表
    if group_name:
        ret = model.GroupDef.GetAssignments(group_name, 0, [], [])
        if isinstance(ret, (list, tuple)) and len(ret) >= 3:
            obj_types = list(ret[1]) if ret[1] else []
            obj_names = list(ret[2]) if ret[2] else []
            # type=5 是 Area
            area_names = [obj_names[i] for i in range(len(obj_types)) if obj_types[i] == 5]
        else:
            area_names = []
    else:
        ret = model.AreaObj.GetNameList(0, [])
        if isinstance(ret, (list, tuple)) and len(ret) >= 3 and ret[-1] == 0:
            area_names = list(ret[1]) if ret[1] else []
        else:
            area_names = []
    
    if not area_names:
        print("未找到面单元")
        return []
    
    print(f"正在提取 {len(area_names)} 个面单元...")
    
    areas = []
    for idx, area_name in enumerate(area_names):
        try:
            # 获取面单元的节点名称
            ret = model.AreaObj.GetPoints(str(area_name), 0, [])
            if not isinstance(ret, (list, tuple)) or len(ret) < 3 or ret[2] != 0:
                continue
            
            num_points = ret[0]
            point_names = list(ret[1]) if ret[1] else []
            
            if num_points < 3 or not point_names:
                continue
            
            # 获取每个节点的坐标
            coords = []
            for pt_name in point_names:
                ret_pt = model.PointObj.GetCoordCartesian(str(pt_name), 0.0, 0.0, 0.0)
                if isinstance(ret_pt, (list, tuple)) and len(ret_pt) >= 4 and ret_pt[3] == 0:
                    coords.append((
                        ret_pt[0] * unit_scale,
                        ret_pt[1] * unit_scale,
                        ret_pt[2] * unit_scale
                    ))
                else:
                    coords = []
                    break
            
            if len(coords) < 3:
                continue
            
            # 获取截面属性名称
            section = ""
            ret_sec = model.AreaObj.GetProperty(str(area_name), "")
            if isinstance(ret_sec, (list, tuple)) and len(ret_sec) >= 2:
                section = ret_sec[0] or ""
            
            areas.append({
                "name": area_name,
                "points": coords,
                "section": section,
                "num_points": num_points,
            })
            
        except Exception as e:
            print(f"  跳过面单元 '{area_name}': {e}")
            continue
    
    print(f"成功提取 {len(areas)} 个面单元")
    return areas


def _draw_area_surface(coords: List[Tuple[float, float, float]], name: str):
    """
    在 Rhino 中绘制单个面单元
    
    三角形/四边形用 AddSrfPt, 多边形用 Mesh
    
    Args:
        coords: 顶点坐标列表 [(x,y,z), ...]
        name: 面单元名称
        
    Returns:
        Rhino 对象 GUID, 失败返回 None
    """
    n = len(coords)
    
    if n == 3 or n == 4:
        # 三角形或四边形: 用 AddSrfPt 创建曲面
        pts = [rs.CreatePoint(c[0], c[1], c[2]) for c in coords]
        guid = rs.AddSrfPt(pts)
        return guid
    else:
        # 多边形: 用 Mesh 创建
        vertices = [rs.CreatePoint(c[0], c[1], c[2]) for c in coords]
        # 扇形三角剖分: 以第一个点为中心
        face_vertices = []
        for i in range(1, n - 1):
            face_vertices.append((0, i, i + 1, i + 1))  # 三角面用 (a,b,c,c)
        
        guid = rs.AddMesh(vertices, face_vertices)
        return guid


def draw_areas_in_rhino(
    model=None,
    unit_scale: float = 1.0,
    group_name: str = None,
    layer_name: str = "SAP2000_Areas",
    color: tuple = (0, 180, 0),
    organize_by_section: bool = False,
):
    """
    从 SAP2000 提取面单元并在 Rhino 中绘制
    
    Args:
        model: SapModel 对象, None 则自动连接 SAP2000
        unit_scale: 单位缩放 (默认 1.0, 不缩放; 如 SAP2000 是 mm 而 Rhino 是 m 则用 0.001)
        group_name: 按组过滤 (None 表示全部)
        layer_name: Rhino 图层名称
        color: 面单元颜色 (R, G, B)
        organize_by_section: 是否按截面属性分子图层
        
    Returns:
        创建的 Rhino 对象 GUID 列表
        
    Example:
        # 基本用法 (自动连接 SAP2000)
        guids = draw_areas_in_rhino()
        
        # 指定组和颜色
        guids = draw_areas_in_rhino(group_name="Slab", color=(100, 200, 100))
        
        # 按截面分图层
        guids = draw_areas_in_rhino(organize_by_section=True)
    """
    # 连接 SAP2000
    if model is None:
        from PySap2000 import Application
        app = Application()
        model = app.model
    
    # 提取数据
    areas = _get_area_data(model, unit_scale, group_name)
    if not areas:
        print("没有面单元可绘制")
        return []
    
    # 准备 Rhino 图层
    rs.EnableRedraw(False)
    
    if rs.IsLayer(layer_name):
        # 清除旧图层对象
        old_objs = rs.ObjectsByLayer(layer_name, select=False)
        if old_objs:
            rs.DeleteObjects(old_objs)
    else:
        rs.AddLayer(layer_name, color)
    
    # 绘制面单元
    guids = []
    total = len(areas)
    failed = 0
    
    print(f"正在绘制 {total} 个面单元...")
    
    for idx, area in enumerate(areas):
        # 进度显示
        if total > 10 and (idx + 1) % max(1, total // 10) == 0 or idx == total - 1:
            pct = int((idx + 1) / total * 100)
            print(f"  进度: {pct}% ({idx + 1}/{total})")
        
        try:
            # 确定图层
            if organize_by_section and area["section"]:
                sub_layer = f"{layer_name}::{area['section']}"
                if not rs.IsLayer(sub_layer):
                    rs.AddLayer(sub_layer, color)
                rs.CurrentLayer(sub_layer)
            else:
                rs.CurrentLayer(layer_name)
            
            # 绘制
            guid = _draw_area_surface(area["points"], area["name"])
            
            if guid:
                rs.ObjectName(guid, area["name"])
                rs.ObjectColor(guid, color)
                guids.append(guid)
            else:
                failed += 1
                
        except Exception as e:
            failed += 1
            continue
    
    rs.EnableRedraw(True)
    rs.ZoomExtents()
    
    # 统计
    print("=" * 50)
    print(f"绘制完成: 成功 {len(guids)}, 失败 {failed}, 共 {total}")
    print("=" * 50)
    
    return guids


# 直接运行入口
if __name__ == "__main__":
    draw_areas_in_rhino()
