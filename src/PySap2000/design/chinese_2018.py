# -*- coding: utf-8 -*-
"""Chinese 2018 steel design helpers.

Thin wrapper for ``SapModel.DesignSteel.Chinese_2018`` when SAP2000 exposes it.
"""

from __future__ import annotations

from PySap2000._mutation import invalidate_table_metadata

from enum import IntEnum
from typing import Any, Union

from PySap2000.com_helper import com_ret, required_values, valid_numbers


class Chinese2018UnsupportedError(RuntimeError):
    """Raised when the SAP2000 OAPI does not expose Chinese_2018 helpers."""


class PreferenceItem(IntEnum):
    """Supported high-frequency Chinese 2018 preference indices."""

    GAMMA0 = 2
    CONSIDER_DEFLECTION = 5
    DL_DEFLECTION_RATIO = 6
    SDL_LL_DEFLECTION_RATIO = 7
    LL_DEFLECTION_RATIO = 8
    TOTAL_DEFLECTION_RATIO = 9
    TOTAL_CAMBER_RATIO = 10
    DC_RATIO_LIMIT = 12
    SEISMIC_DESIGN_GRADE = 15


SUPPORTED_SETTINGS: dict[str, tuple[PreferenceItem, str]] = {
    "gamma0": (PreferenceItem.GAMMA0, "Importance factor."),
    "consider_deflection": (PreferenceItem.CONSIDER_DEFLECTION, "Enable deflection consideration, encoded as 0/1."),
    "dl_deflection_ratio": (PreferenceItem.DL_DEFLECTION_RATIO, "Dead-load deflection ratio limit."),
    "sdl_ll_deflection_ratio": (PreferenceItem.SDL_LL_DEFLECTION_RATIO, "Superimposed dead plus live-load deflection ratio limit."),
    "ll_deflection_ratio": (PreferenceItem.LL_DEFLECTION_RATIO, "Live-load deflection ratio limit."),
    "total_deflection_ratio": (PreferenceItem.TOTAL_DEFLECTION_RATIO, "Total deflection ratio limit."),
    "total_camber_ratio": (PreferenceItem.TOTAL_CAMBER_RATIO, "Total camber ratio limit."),
    "dc_ratio_limit": (PreferenceItem.DC_RATIO_LIMIT, "Demand-to-capacity ratio limit."),
    "seismic_design_grade": (PreferenceItem.SEISMIC_DESIGN_GRADE, "Seismic design grade numeric code."),
}


def _api(model: Any) -> Any:
    design_steel = getattr(model, "DesignSteel", None)
    api = getattr(design_steel, "Chinese_2018", None)
    if api is None:
        raise Chinese2018UnsupportedError("SAP2000 DesignSteel.Chinese_2018 API is not available in this SAP2000/PySap2000 environment.")
    return api


def chinese_2018_wrapper_available(model: Any) -> bool:
    """Return whether the active SAP2000 model exposes DesignSteel.Chinese_2018."""
    return getattr(getattr(model, "DesignSteel", None), "Chinese_2018", None) is not None


def get_chinese_2018_supported_settings() -> dict[str, str]:
    """Return supported MCP-safe Chinese 2018 preference names."""
    return {name: description for name, (_, description) in SUPPORTED_SETTINGS.items()}


def get_chinese_2018_preference(model: Any, item: Union[PreferenceItem, int]) -> float:
    """Read one Chinese 2018 steel-design preference."""
    api = _api(model)
    return required_values("DesignSteel.Chinese_2018.GetPreference", int(item),
                           lambda: api.GetPreference(int(item), 0.0), valid_numbers)[0]


def set_chinese_2018_preference(model: Any, item: Union[PreferenceItem, int], value: float) -> int:
    """Set one Chinese 2018 steel-design preference."""
    invalidate_table_metadata(model)
    return com_ret(_api(model).SetPreference(int(item), float(value)))


def get_chinese_2018_preferences(model: Any) -> dict[str, float]:
    """Read all supported high-frequency Chinese 2018 preferences."""
    return {
        name: get_chinese_2018_preference(model, item)
        for name, (item, _) in SUPPORTED_SETTINGS.items()
    }


def set_chinese_2018_preferences(model: Any, **settings: Union[Union[Union[float, bool], int], None]) -> dict[str, int]:
    """Set supported high-frequency Chinese 2018 preferences.

    ``None`` values are ignored so callers can pass optional keyword arguments.
    """
    from PySap2000.com_helper import run_write_steps
    pending = []
    for name, value in settings.items():
        if value is None:
            continue
        item = SUPPORTED_SETTINGS.get(name)
        if item is None:
            raise ValueError(f"Unsupported Chinese 2018 setting '{name}'.")
        pending.append((name, item[0], float(value)))
    returns: dict[str, int] = {}

    def write(name, item, value):
        code = set_chinese_2018_preference(model, item, value)
        returns[name] = code
        return code

    steps = [(name, lambda n=name, i=item, v=value: write(n, i, v))
             for name, item, value in pending]
    run_write_steps(steps, context="set_chinese_2018_preferences")
    return returns
