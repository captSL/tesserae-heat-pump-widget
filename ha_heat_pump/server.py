"""Heat-pump snapshot from configured Home Assistant entities."""

from __future__ import annotations

import math
import time
from datetime import datetime
from typing import Any

from flask import current_app


def _core() -> Any:
    plugin = current_app.config["PLUGIN_REGISTRY"].get("ha_core")
    return plugin.server_module if plugin is not None else None


def choices(name: str) -> list[dict[str, str]]:
    """Return live entity choices scoped to the relevant HA domain."""
    domains = {
        "heating": ("climate",),
        "hot_water": ("water_heater",),
        "binary_sensor": ("binary_sensor",),
        "sensor": ("sensor",),
    }
    core = _core()
    if core is not None and name in domains:
        return core.entity_choices(domains=domains[name])
    return []


def _numeric(value: Any) -> float | None:
    if value in (None, "", "unknown", "unavailable"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _lookup(states: list[dict[str, Any]], entity_id: Any) -> dict[str, Any] | None:
    if not isinstance(entity_id, str) or not entity_id:
        return None
    for state in states:
        if state.get("entity_id") == entity_id:
            return state
    return None


def _available_state(state: dict[str, Any] | None) -> str | None:
    if state is None:
        return None
    value = str(state.get("state") or "").strip()
    return value if value.lower() not in ("", "unknown", "unavailable") else None


def _entity_data(
    states: list[dict[str, Any]], entity_id: Any, core: Any
) -> dict[str, Any]:
    state = _lookup(states, entity_id)
    raw_value = _available_state(state)
    if state is None:
        name = str(entity_id or "")
    else:
        name = core.friendly_name(state)
    attrs = state.get("attributes") or {} if state else {}
    return {
        "name": name,
        "value": _numeric(raw_value),
        "unit": str(attrs.get("unit_of_measurement") or ""),
        "available": raw_value is not None,
    }


def _attribute_number(attrs: dict[str, Any], *names: str) -> float | None:
    for name in names:
        number = _numeric(attrs.get(name))
        if number is not None:
            return number
    return None


def _climate_data(
    states: list[dict[str, Any]], entity_id: Any, core: Any
) -> dict[str, Any]:
    state = _lookup(states, entity_id)
    attrs = state.get("attributes") or {} if state else {}
    return {
        "mode": _available_state(state),
        "name": core.friendly_name(state) if state else str(entity_id or ""),
        "current_temperature": _attribute_number(attrs, "current_temperature"),
        "target_temperature": _attribute_number(
            attrs, "temperature", "target_temperature"
        ),
    }


def _water_heater_data(
    states: list[dict[str, Any]], entity_id: Any, core: Any
) -> dict[str, Any]:
    state = _lookup(states, entity_id)
    attrs = state.get("attributes") or {} if state else {}
    return {
        "mode": _available_state(state),
        "name": core.friendly_name(state) if state else str(entity_id or ""),
        "current_temperature": _attribute_number(attrs, "current_temperature"),
        "target_temperature": _attribute_number(
            attrs, "temperature", "target_temperature"
        ),
    }


def fetch(
    options: dict[str, Any], settings: dict[str, Any], *, ctx: dict[str, Any]
) -> dict[str, Any]:
    del settings, ctx
    core = _core()
    if core is None:
        return {"error": "Install the Home Assistant Core plugin to use this widget."}

    try:
        states = core.get_states()
    except Exception as err:
        return {"error": core.coerce_error(err)}

    compressor_state = _lookup(states, options.get("compressor_entity"))
    compressor_status = _available_state(compressor_state)
    compressor_active = (
        compressor_status.lower() in ("on", "true", "running")
        if compressor_status is not None
        else None
    )

    return {
        "place": str(options.get("label") or "Heat pump"),
        "time": datetime.now().strftime("%H:%M"),
        "compressor": {
            "active": compressor_active,
            "state": compressor_status,
            "name": (
                core.friendly_name(compressor_state)
                if compressor_state
                else str(options.get("compressor_entity") or "")
            ),
        },
        "heating": _climate_data(states, options.get("heating_entity"), core),
        "hot_water": _water_heater_data(
            states, options.get("hot_water_entity"), core
        ),
        "temperatures": {
            key: _entity_data(states, options.get(option), core)
            for key, option in (
                ("outdoor", "outdoor_entity"),
                ("flow", "flow_entity"),
                ("return", "return_entity"),
                ("buffer", "buffer_entity"),
                ("hot_water", "hot_water_temperature_entity"),
            )
        },
        "energy": {
            "heating_today": _entity_data(
                states, options.get("heating_energy_entity"), core
            ),
            "hot_water_today": _entity_data(
                states, options.get("hot_water_energy_entity"), core
            ),
        },
        "seasonal_spf": {
            key: _entity_data(states, options.get(option), core)
            for key, option in (
                ("overall", "overall_spf_entity"),
                ("heating", "heating_spf_entity"),
                ("hot_water", "hot_water_spf_entity"),
            )
        },
        "_fetched_at": int(time.time()),
    }
