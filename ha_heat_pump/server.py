"""Heat-pump snapshot from configured Home Assistant entities."""

from __future__ import annotations

import math
import time
from datetime import datetime, timedelta, timezone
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


def _yesterday_data(
    states: list[dict[str, Any]], entity_id: Any, core: Any
) -> dict[str, Any]:
    current = _entity_data(states, entity_id, core)
    result = {**current, "value": None, "available": False, "error": None}
    if not isinstance(entity_id, str) or not entity_id:
        return result

    state = _lookup(states, entity_id)
    attrs = state.get("attributes") or {} if state else {}
    fallback = _numeric(attrs.get("last_period"))
    if fallback is not None:
        result.update(value=fallback, available=True)
        return result

    try:
        history = core.history(entity_id, hours=48)
    except Exception as err:
        result["error"] = core.coerce_error(err)
        if fallback is not None:
            result.update(value=fallback, available=True)
        return result

    samples: list[tuple[datetime, float]] = []
    for sample in history:
        value = _numeric(sample.get("state"))
        timestamp = sample.get("last_changed")
        if value is None or not isinstance(timestamp, str):
            continue
        try:
            changed_at = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError:
            continue
        if changed_at.tzinfo is None:
            changed_at = changed_at.astimezone()
        samples.append((changed_at, value))

    if samples:
        ha_today = (
            datetime.now(timezone.utc)
            .astimezone(samples[-1][0].tzinfo)
            .date()
        )
        yesterday = ha_today - timedelta(days=1)
        previous_day = [
            (changed_at, value)
            for changed_at, value in samples
            if changed_at.date() == yesterday
        ]
        if previous_day:
            result.update(
                value=max(previous_day, key=lambda item: item[0])[1],
                available=True,
            )
            return result

    if fallback is not None:
        result.update(value=fallback, available=True)
    return result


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
    daily_total = _entity_data(states, options.get("daily_energy_entity"), core)
    daily_total_yesterday = _yesterday_data(
        states, options.get("daily_energy_entity"), core
    )
    heating_today = _entity_data(states, options.get("heating_energy_entity"), core)
    heating_yesterday = _yesterday_data(
        states, options.get("heating_energy_entity"), core
    )
    hot_water_today = _entity_data(states, options.get("hot_water_energy_entity"), core)
    hot_water_yesterday = _yesterday_data(
        states, options.get("hot_water_energy_entity"), core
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
                ("flow", "flow_entity"),
                ("return", "return_entity"),
                ("hot_water", "hot_water_temperature_entity"),
            )
        },
        "energy": {
            "daily_total": daily_total,
            "daily_total_yesterday": daily_total_yesterday,
            "heating_today": heating_today,
            "heating_yesterday": heating_yesterday,
            "hot_water_today": hot_water_today,
            "hot_water_yesterday": hot_water_yesterday,
        },
        "seasonal_spf": {
            "overall": _entity_data(
                states, options.get("overall_spf_entity"), core
            )
        },
        "_fetched_at": int(time.time()),
    }
