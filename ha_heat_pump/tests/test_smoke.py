import importlib.util
import json
import sys
import types
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo


PLUGIN_DIR = Path(__file__).resolve().parents[1]


def _load_server():
    flask = types.ModuleType("flask")
    flask.current_app = None
    app = types.ModuleType("app")
    app.__path__ = []
    timezone = types.ModuleType("app.tz_resolve")
    timezone.app_timezone = lambda: ZoneInfo("UTC")
    spec = importlib.util.spec_from_file_location(
        "ha_heat_pump_server_under_test", PLUGIN_DIR / "server.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the widget server module.")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(
        sys.modules,
        {"flask": flask, "app": app, "app.tz_resolve": timezone},
    ):
        spec.loader.exec_module(module)
    return module


server = _load_server()


def entity(entity_id, state, **attributes):
    return {"entity_id": entity_id, "state": state, "attributes": attributes}


class FakeCore:
    def __init__(
        self,
        states=None,
        history=None,
        *,
        states_error=None,
        history_error=None,
    ):
        self.states = states or []
        self.history_samples = history or {}
        self.states_error = states_error
        self.history_error = history_error
        self.history_calls = []

    def get_states(self):
        if self.states_error:
            raise self.states_error
        return self.states

    def entity_choices(self, domains):
        return [{"value": domains[0] + ".example", "label": domains[0]}]

    @staticmethod
    def friendly_name(state):
        return str(
            state.get("attributes", {}).get("friendly_name") or state["entity_id"]
        )

    def history(self, entity_id, *, hours):
        if hours != 48:
            raise AssertionError(f"Unexpected history window: {hours}")
        self.history_calls.append(entity_id)
        if self.history_error:
            raise self.history_error
        return self.history_samples.get(entity_id, [])

    @staticmethod
    def coerce_error(error):
        return str(error)


def _app_for(core):
    return SimpleNamespace(
        config={"PLUGIN_REGISTRY": {"ha_core": SimpleNamespace(server_module=core)}}
    )


class WidgetSmokeTests(unittest.TestCase):
    def fetch(self, core, options=None):
        with patch.object(server, "current_app", _app_for(core)):
            return server.fetch(options or {}, {}, ctx={})

    def test_fragment_roots_bleed_to_their_bounds(self):
        client = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")
        self.assertIn("`is-bleed hp-fragment-${fragment}`", client)

    def test_fragment_panels_use_square_corners(self):
        client = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")
        self.assertIn('.hp[class*="hp-fragment-"] { --radius-1: 0px; }', client)

    def test_temperature_fragment_typography_is_enlarged(self):
        client = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")
        self.assertIn(
            ".hp-fragment-heating .hp-reading-label,\n"
            "    .hp-fragment-heating .hp-reading-mode-label,\n"
            "    .hp-fragment-hot_water .hp-reading-label,\n"
            "    .hp-fragment-hot_water .hp-reading-mode-label "
            "{ font-size: calc(var(--fs-label) * 2.25); }",
            client,
        )
        self.assertIn(
            ".hp-fragment-heating .hp-reading-value,\n"
            "    .hp-fragment-hot_water .hp-reading-value "
            "{ font-size: calc(clamp(var(--fs-lead), 5cqw, var(--fs-display)) * 1.5); }",
            client,
        )
        self.assertIn(
            ".hp-fragment-heating .hp-temperature-scale,\n"
            "    .hp-fragment-hot_water .hp-temperature-scale "
            "{ font-size: calc(var(--fs-caption) * 2.25); }",
            client,
        )

    def test_readings_use_widget_locale_and_weight_fallbacks(self):
        client = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")
        self.assertIn('const locale = ctx?.locale || "en";', client)
        self.assertIn("new Intl.NumberFormat(locale || \"en\"", client)
        self.assertIn("font-weight: var(--fw-black, 900)", client)
        self.assertIn("font-weight: var(--fw-bold, 800)", client)

    def test_compressor_fragment_keeps_green_surface_and_white_text(self):
        client = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")
        self.assertIn(
            ".hp-fragment-compressor .hp-hero { width: 100%; height: 100%; "
            "box-sizing: border-box; color: #fff; background: var(--accent-3-soft); }",
            client,
        )
        self.assertIn(
            ".hp-fragment-compressor .hp-hero .hp-hero-label,\n"
            "    .hp-fragment-compressor .hp-hero .hp-hero-spf-value { color: #fff; }",
            client,
        )

    def test_monochrome_option_uses_grayscale_surfaces_and_fills(self):
        manifest = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
        options = {option["name"]: option for option in manifest["cell_options"]}
        self.assertFalse(options["monochrome"]["default"])
        self.assertTrue(options["monochrome"]["advanced"])

        client = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")
        self.assertIn('options.monochrome === true || options.monochrome === "true"', client)
        self.assertIn(".hp-monochrome.hp-fragment-compressor .hp-hero { color: #fff; background: #444; }", client)
        self.assertIn(".hp-monochrome .hp-reading-value,\n    .hp-monochrome .hp-energy-card strong { color: #111; }", client)
        self.assertIn(".hp-monochrome .hp-energy-water { background: #ccc; }", client)

    def test_fetch_maps_entities_and_daily_period_counters(self):
        core = FakeCore(
            [
                entity("binary_sensor.pump", "on", friendly_name="Compressor"),
                entity("sensor.flow", "35.5", unit_of_measurement="°C"),
                entity("sensor.tank", "48", unit_of_measurement="°C"),
                entity("sensor.power", "1.4", unit_of_measurement="kW"),
                entity(
                    "sensor.total", "18.7", unit_of_measurement="kWh", last_period="15.3"
                ),
                entity(
                    "sensor.heating", "12.4", unit_of_measurement="kWh", last_period="14.1"
                ),
                entity(
                    "sensor.water", "3.2", unit_of_measurement="kWh", last_period="2.1"
                ),
                entity("climate.heating", "heat", current_temperature="34"),
                entity("water_heater.tank", "eco", current_temperature="47"),
            ]
        )
        zone = ZoneInfo("Europe/Berlin")

        class FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                if tz is not zone:
                    raise AssertionError("Widget clock did not use app timezone.")
                return cls(2026, 9, 28, 20, 5, tzinfo=tz)

        with (
            patch.object(server, "current_app", _app_for(core)),
            patch.object(server, "datetime", FixedDateTime),
            patch.object(server, "app_timezone", return_value=zone),
        ):
            result = server.fetch(
                {
                    "compressor_entity": "binary_sensor.pump",
                    "flow_entity": "sensor.flow",
                    "hot_water_temperature_entity": "sensor.tank",
                    "power_entity": "sensor.power",
                    "heating_entity": "climate.heating",
                    "hot_water_entity": "water_heater.tank",
                    "daily_energy_entity": "sensor.total",
                    "heating_energy_entity": "sensor.heating",
                    "hot_water_energy_entity": "sensor.water",
                },
                {},
                ctx={},
            )

        self.assertEqual(result["time"], "20:05")
        self.assertEqual(result["compressor"]["active"], True)
        self.assertEqual(result["compressor"]["name"], "Compressor")
        self.assertEqual(result["heating_temperature"]["value"], 35.5)
        self.assertEqual(result["hot_water_temperature"]["value"], 48)
        self.assertEqual(result["heating_mode"]["mode"], "heat")
        self.assertEqual(result["hot_water_mode"]["mode"], "eco")
        self.assertEqual(result["power"]["value"], 1.4)
        self.assertEqual(result["energy"]["daily_total_yesterday"]["value"], 15.3)
        self.assertEqual(result["energy"]["heating_yesterday"]["value"], 14.1)
        self.assertEqual(result["energy"]["hot_water_yesterday"]["value"], 2.1)
        self.assertEqual(core.history_calls, [])

    def test_unavailable_and_non_numeric_states_are_not_readings(self):
        core = FakeCore(
            [
                entity("binary_sensor.pump", "unavailable"),
                entity("sensor.unknown", "unknown", unit_of_measurement="°C"),
                entity("sensor.invalid", "not-a-number", unit_of_measurement="kWh"),
                entity("sensor.infinite", "NaN", unit_of_measurement="kW"),
                entity("climate.heating", "unavailable"),
            ]
        )
        result = self.fetch(
            core,
            {
                "compressor_entity": "binary_sensor.pump",
                "flow_entity": "sensor.unknown",
                "power_entity": "sensor.infinite",
                "daily_energy_entity": "sensor.invalid",
                "heating_entity": "climate.heating",
                "show_yesterday": False,
            },
        )

        self.assertIsNone(result["compressor"]["active"])
        self.assertIsNone(result["compressor"]["state"])
        self.assertFalse(result["heating_temperature"]["available"])
        self.assertIsNone(result["heating_temperature"]["value"])
        self.assertFalse(result["power"]["available"])
        self.assertIsNone(result["power"]["value"])
        self.assertFalse(result["energy"]["daily_total"]["available"])
        self.assertIsNone(result["energy"]["daily_total"]["value"])
        self.assertIsNone(result["heating_mode"]["mode"])
        self.assertEqual(core.history_calls, [])

    def test_missing_entities_are_unavailable(self):
        core = FakeCore()
        result = self.fetch(
            core,
            {
                "compressor_entity": "binary_sensor.missing",
                "flow_entity": "sensor.missing",
                "daily_energy_entity": "sensor.missing",
            },
        )

        self.assertIsNone(result["compressor"]["active"])
        self.assertFalse(result["heating_temperature"]["available"])
        self.assertFalse(result["energy"]["daily_total"]["available"])
        self.assertFalse(result["energy"]["daily_total_yesterday"]["available"])
        self.assertEqual(core.history_calls, ["sensor.missing"])

    def test_state_fetch_errors_are_reported(self):
        result = self.fetch(
            FakeCore(states_error=ConnectionError("Home Assistant is unreachable"))
        )
        self.assertEqual(result, {"error": "Home Assistant is unreachable"})

    def test_history_errors_are_reported_without_losing_current_reading(self):
        core = FakeCore(
            [entity("sensor.energy", "8.5", unit_of_measurement="kWh")],
            history_error=TimeoutError("history timed out"),
        )
        result = self.fetch(core, {"daily_energy_entity": "sensor.energy"})

        self.assertEqual(result["energy"]["daily_total"]["value"], 8.5)
        self.assertIsNone(result["energy"]["daily_total_yesterday"]["value"])
        self.assertEqual(
            result["energy"]["daily_total_yesterday"]["error"], "history timed out"
        )
        self.assertEqual(core.history_calls, ["sensor.energy"])

    def test_disabling_yesterday_skips_history_requests(self):
        core = FakeCore(
            [
                entity("sensor.total", "18.7", unit_of_measurement="kWh"),
                entity("sensor.heating", "12.4", unit_of_measurement="kWh"),
                entity("sensor.water", "3.2", unit_of_measurement="kWh"),
            ]
        )
        result = self.fetch(
            core,
            {
                "daily_energy_entity": "sensor.total",
                "heating_energy_entity": "sensor.heating",
                "hot_water_energy_entity": "sensor.water",
                "show_yesterday": False,
            },
        )

        self.assertEqual(result["energy"]["daily_total"]["value"], 18.7)
        self.assertFalse(result["energy"]["daily_total_yesterday"]["available"])
        self.assertFalse(result["energy"]["heating_yesterday"]["available"])
        self.assertFalse(result["energy"]["hot_water_yesterday"]["available"])
        self.assertEqual(core.history_calls, [])

    def test_yesterday_boundary_uses_application_timezone(self):
        zone = ZoneInfo("Europe/Berlin")
        core = FakeCore(
            [entity("sensor.energy", "8.5", unit_of_measurement="kWh")],
            history={
                "sensor.energy": [
                    {"state": "5.2", "last_changed": "2026-09-27T21:30:00+00:00"},
                    {"state": "99", "last_changed": "2026-09-27T22:30:00+00:00"},
                ]
            },
        )

        class FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                if tz is not zone:
                    raise AssertionError("Widget clock did not use app timezone.")
                return cls(2026, 9, 28, 0, 45, tzinfo=tz)

        with (
            patch.object(server, "current_app", _app_for(core)),
            patch.object(server, "datetime", FixedDateTime),
            patch.object(server, "app_timezone", return_value=zone),
        ):
            result = server.fetch({"daily_energy_entity": "sensor.energy"}, {}, ctx={})

        self.assertEqual(result["time"], "00:45")
        self.assertEqual(result["energy"]["daily_total_yesterday"]["value"], 5.2)
        self.assertEqual(core.history_calls, ["sensor.energy"])

    def test_entity_choices_are_domain_scoped(self):
        core = FakeCore()
        with patch.object(server, "current_app", _app_for(core)):
            self.assertEqual(server.choices("heating")[0]["value"], "climate.example")
            self.assertEqual(
                server.choices("hot_water")[0]["value"], "water_heater.example"
            )
            self.assertEqual(
                server.choices("binary_sensor")[0]["value"], "binary_sensor.example"
            )
            self.assertEqual(server.choices("unknown"), [])

    def test_manifest_and_locales_define_defaults_capabilities_and_modes(self):
        manifest = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
        english = json.loads(
            (PLUGIN_DIR / "strings" / "en.json").read_text(encoding="utf-8")
        )
        german = json.loads(
            (PLUGIN_DIR / "strings" / "de.json").read_text(encoding="utf-8")
        )
        options = {option["name"]: option for option in manifest["cell_options"]}

        self.assertEqual(manifest["supports"]["sizes"], ["xs", "sm", "md", "lg"])
        self.assertEqual(manifest["requires"], ["plugin:ha_core"])
        for name in (
            "compressor_entity",
            "flow_entity",
            "hot_water_temperature_entity",
            "power_entity",
            "heating_entity",
            "hot_water_entity",
            "daily_energy_entity",
            "heating_energy_entity",
            "hot_water_energy_entity",
            "overall_spf_entity",
        ):
            self.assertEqual(options[name]["default"], "")
        self.assertTrue(options["show_yesterday"]["default"])
        self.assertFalse(options["show_temperature_gauge"]["default"])
        self.assertTrue(options["show_overall_spf"]["default"])
        self.assertTrue(options["show_overall_spf"]["advanced"])
        for translations in (english, german):
            self.assertTrue(translations["not_available"])
            for mode in ("auto", "on", "off", "heat", "eco", "heat_pump", "performance", "electric", "high_demand"):
                self.assertIn(f"mode_{mode}", translations)
        self.assertEqual(set(english), set(german))

        client = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")
        self.assertIn('t("not_available", "N/A")', client)
        self.assertIn("options.show_overall_spf", client)
        self.assertIn("modeLabel", client)


if __name__ == "__main__":
    unittest.main()
