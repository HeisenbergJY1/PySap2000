# -*- coding: utf-8 -*-
"""
point_results.py - Point result data objects.
Wraps SAP2000 `Results.JointDispl` and `Results.JointReact`.

SAP2000 API signatures:

JointDispl(Name, ItemTypeElm, NumberResults, Obj, Elm, LoadCase, StepType, StepNum, U1, U2, U3, R1, R2, R3)
    Returned tuple indexes:
        [0] = NumberResults
        [1] = Obj[]
        [2] = Elm[]
        [3] = LoadCase[]
        [4] = StepType[]
        [5] = StepNum[]
        [6] = U1[] - local-1 displacement [L]
        [7] = U2[] - local-2 displacement [L]
        [8] = U3[] - local-3 displacement [L]
        [9] = R1[] - rotation about local axis 1 [rad]
        [10] = R2[] - rotation about local axis 2 [rad]
        [11] = R3[] - rotation about local axis 3 [rad]
        [-1] = ret (return code)

JointReact(Name, ItemTypeElm, NumberResults, Obj, Elm, LoadCase, StepType, StepNum, F1, F2, F3, M1, M2, M3)
    Returned tuple indexes:
        [0] = NumberResults
        [1] = Obj[]
        [2] = Elm[]
        [3] = LoadCase[]
        [4] = StepType[]
        [5] = StepNum[]
        [6] = F1[] - local-1 reaction [F]
        [7] = F2[] - local-2 reaction [F]
        [8] = F3[] - local-3 reaction [F]
        [9] = M1[] - reaction moment about local axis 1 [FL]
        [10] = M2[] - reaction moment about local axis 2 [FL]
        [11] = M3[] - reaction moment about local axis 3 [FL]
        [-1] = ret (return code)

ItemTypeElm:
    0 = ObjectElm (elements associated with the joint object)
    1 = Element (element)
    2 = GroupElm (all elements in the group)
    3 = SelectionElm (selected elements)
"""

from contextlib import nullcontext
from dataclasses import dataclass, field, fields
from typing import List, Dict, Any, Union
from .enums import ItemTypeElm
from .metadata import ResultMetadata
from ._records import result_dataclass
from .joint_results import get_joint_displ, get_joint_react
from .base_react import get_base_react
from .setup import result_output_selection
from PySap2000.exceptions import ResultError


@result_dataclass
class PointDisplacement:
    """
    Point displacement result.

    Matches the return values of SAP2000 `Results.JointDispl`.
    
    Attributes:
        point: Point name
        element: Element name
        load_case: Load case or combo name
        step_type: Step type
        step_num: Step number
        u1, u2, u3: Displacement components [L]
        r1, r2, r3: Rotation components [rad]
    """
    point: str = ""
    element: str = ""
    load_case: str = ""
    step_type: str = ""
    step_num: float = 0.0
    
    # Displacements in the local coordinate system
    u1: float = 0.0     # Local-1 displacement
    u2: float = 0.0     # Local-2 displacement
    u3: float = 0.0     # Local-3 displacement
    
    # Rotations in the local coordinate system
    r1: float = 0.0     # Rotation about local axis 1
    r2: float = 0.0     # Rotation about local axis 2
    r3: float = 0.0     # Rotation about local axis 3
    
    # Backward-compatible property aliases
    metadata: Union[ResultMetadata, None] = field(default=None)

    @property
    def ux(self) -> float:
        return self.u1
    
    @property
    def uy(self) -> float:
        return self.u2
    
    @property
    def uz(self) -> float:
        return self.u3
    
    @property
    def rx(self) -> float:
        return self.r1
    
    @property
    def ry(self) -> float:
        return self.r2
    
    @property
    def rz(self) -> float:
        return self.r3


@result_dataclass
class PointReaction:
    """
    Point reaction result.

    Matches the return values of SAP2000 `Results.JointReact`.
    
    Attributes:
        point: Point name
        element: Element name
        load_case: Load case or combo name
        step_type: Step type
        step_num: Step number
        f1, f2, f3: Reaction force components [F]
        m1, m2, m3: Reaction moment components [FL]
    """
    point: str = ""
    element: str = ""
    load_case: str = ""
    step_type: str = ""
    step_num: float = 0.0
    
    # Reactions in the local coordinate system
    f1: float = 0.0     # Local-1 reaction
    f2: float = 0.0     # Local-2 reaction
    f3: float = 0.0     # Local-3 reaction
    
    # Reaction moments in the local coordinate system
    m1: float = 0.0     # Reaction moment about local axis 1
    m2: float = 0.0     # Reaction moment about local axis 2
    m3: float = 0.0     # Reaction moment about local axis 3
    
    # Backward-compatible property aliases
    metadata: Union[ResultMetadata, None] = field(default=None)

    @property
    def fx(self) -> float:
        return self.f1
    
    @property
    def fy(self) -> float:
        return self.f2
    
    @property
    def fz(self) -> float:
        return self.f3
    
    @property
    def mx(self) -> float:
        return self.m1
    
    @property
    def my(self) -> float:
        return self.m2
    
    @property
    def mz(self) -> float:
        return self.m3


class PointResults:
    """Convenience queries over the shared result readers.

    Single-result methods require exactly one row. Use the plural methods for
    multiple cases, modes or time steps. Output selections are restored after
    explicit case/combo queries, and unchanged when neither is supplied.
    """
    def __init__(self, model):
        self._model = model

    def _selection(self, load_case, load_combo):
        if not load_case and not load_combo:
            return nullcontext()
        return result_output_selection(self._model,
            load_cases=[load_case] if load_case else [],
            load_combos=[load_combo] if load_combo else [])

    def _query(self, name, item_type, load_case, load_combo, reader, row_type):
        with self._selection(load_case, load_combo):
            rows = reader(self._model, name, item_type)
        return [row_type(point=row.obj, element=row.elm,
            **{f.name: getattr(row, f.name) for f in fields(row_type)
               if f.name not in {"point", "element"}}) for row in rows]

    @staticmethod
    def _single(rows, operation):
        if len(rows) != 1:
            raise ResultError(f"{operation} requires exactly one result row; use a plural query for cases or steps",
                              details={"result_count": len(rows), "operation": operation})
        return rows[0]

    def get_displacements(self, point, load_case="", load_combo="", item_type=ItemTypeElm.OBJECT_ELM) -> List[PointDisplacement]:
        return self._query(point, item_type, load_case, load_combo, get_joint_displ, PointDisplacement)

    def get_displacement(self, point, load_case="", load_combo="", item_type=ItemTypeElm.OBJECT_ELM) -> PointDisplacement:
        return self._single(self.get_displacements(point, load_case, load_combo, item_type), "get_displacement")

    def get_all_displacements(self, load_case="", load_combo="", group="ALL") -> List[PointDisplacement]:
        return self.get_displacements(group, load_case, load_combo, ItemTypeElm.GROUP_ELM)

    def get_reactions(self, point, load_case="", load_combo="", item_type=ItemTypeElm.OBJECT_ELM) -> List[PointReaction]:
        return self._query(point, item_type, load_case, load_combo, get_joint_react, PointReaction)

    def get_reaction(self, point, load_case="", load_combo="", item_type=ItemTypeElm.OBJECT_ELM) -> PointReaction:
        return self._single(self.get_reactions(point, load_case, load_combo, item_type), "get_reaction")

    def get_all_reactions(self, load_case="", load_combo="", group="ALL") -> List[PointReaction]:
        return self.get_reactions(group, load_case, load_combo, ItemTypeElm.GROUP_ELM)

    def get_max_displacement(self, load_case="", load_combo="", direction="u3") -> Dict[str, Any]:
        if direction not in {"u1", "u2", "u3", "r1", "r2", "r3", "ux", "uy", "uz", "rx", "ry", "rz"}:
            raise ValueError(f"Unknown displacement direction: {direction}")
        rows = self.get_all_displacements(load_case, load_combo)
        if not rows:
            raise ResultError("No displacement results available")
        highest = max(rows, key=lambda row: getattr(row, direction))
        lowest = min(rows, key=lambda row: getattr(row, direction))
        return {"max_value": getattr(highest, direction), "max_point": highest.point,
                "min_value": getattr(lowest, direction), "min_point": lowest.point, "direction": direction}

    def get_base_reaction(self, load_case="", load_combo="") -> Dict[str, float]:
        with self._selection(load_case, load_combo):
            row = self._single(get_base_react(self._model), "get_base_reaction")
        return {target: getattr(row, source) for target, source in
                zip(("f1", "f2", "f3", "m1", "m2", "m3"), ("fx", "fy", "fz", "mx", "my", "mz"))}
