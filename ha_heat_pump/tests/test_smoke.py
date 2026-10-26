import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR))

import server  # noqa: E402


class FakeCore:
    def __init__(self, states=None, error=None, history=None):
        self.states = states or []
        self.error = error
        self.history_states = history or {}
        self.history_error = None
        self.calls = 0
        self.history_calls = []

    def get_states(self):
        self.calls += 1
        if self.error:
            raise self.error
        return self.states

    def history(self, entity_id, *, hours=24):
        self.history_calls.append((entity_id, hours))
        if self.history_error:
            raise self.history_error
        return self.history_states.get(entity_id, [])

    @staticmethod
    def friendly_name(state):
        return state.get("attributes", {}).get("friendly_name", state["entity_id"])

    @staticmethod
    def entity_choices(domains):
        return [{"label": domain, "value": f"{domain}.example"} for domain in domains]

    @staticmethod
    def coerce_error(error):
        return str(error)


def entity(entity_id, state, **attributes):
    return {
        "entity_id": entity_id,
        "state": state,
        "attributes": attributes,
    }


class WidgetSmokeTests(unittest.TestCase):
    def setUp(self):
        now = datetime.now(timezone.utc).astimezone()
        yesterday = now.date() - timedelta(days=1)
        today = now.date()

        def sample(day, hour, minute, state):
            changed_at = now.replace(
                year=day.year,
                month=day.month,
                day=day.day,
                hour=hour,
                minute=minute,
                second=0,
                microsecond=0,
            )
            return {"state": str(state), "last_changed": changed_at.isoformat()}

        self.core = FakeCore(
            [
                entity(
                    "climate.heating",
                    "heat",
                    friendly_name="Heating",
                    current_temperature="20.5",
                    temperature="21",
                ),
                entity(
                    "water_heater.hot_water",
                    "eco",
                    friendly_name="Hot water",
                    current_temperature=48,
                    target_temperature=50,
                ),
                entity(
                    "binary_sensor.compressor",
                    "on",
                    friendly_name="Compressor",
                ),
                entity("sensor.flow", "35", unit_of_measurement="°C"),
                entity("sensor.return", "29", unit_of_measurement="°C"),
                entity(
                    "sensor.daily_electricity",
                    "18.7",
                    unit_of_measurement="kWh",
                    last_period="15.3",
                ),
                entity(
                    "sensor.heating_energy",
                    "12.4",
                    unit_of_measurement="kWh",
                    last_period="14.1",
                ),
                entity(
                    "sensor.hot_water_energy",
                    "3.2",
                    unit_of_measurement="kWh",
                    last_period="1.2",
                ),
                entity("sensor.spf", "4.2"),
                entity("sensor.unavailable", "unavailable", unit_of_measurement="°C"),
            ],
            history={
                "sensor.daily_electricity": [
                    sample(yesterday, 12, 0, 9.5),
                    sample(yesterday, 23, 50, 15.3),
                    sample(today, 0, 0, 0),
                    sample(today, 12, 0, 8.0),
                ],
                "sensor.heating_energy": [
                    sample(yesterday, 23, 45, 11.1),
                    sample(today, 0, 0, 0),
                ],
                "sensor.hot_water_energy": [
                    sample(yesterday, 23, 40, 2.8),
                    sample(today, 0, 0, 0),
                ],
            },
        )
        self.app = SimpleNamespace(
            config={"PLUGIN_REGISTRY": {"ha_core": SimpleNamespace(server_module=self.core)}}
        )
        self.patch = patch.object(server, "current_app", self.app)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_snapshot_uses_one_core_call_and_exposes_configured_metrics(self):
        result = server.fetch(
            {
                "label": "House",
                "heating_entity": "climate.heating",
                "hot_water_entity": "water_heater.hot_water",
                "compressor_entity": "binary_sensor.compressor",
                "flow_entity": "sensor.flow",
                "return_entity": "sensor.return",
                "buffer_entity": "sensor.legacy_buffer",
                "heating_spf_entity": "sensor.legacy_heating_spf",
                "hot_water_spf_entity": "sensor.legacy_hot_water_spf",
                "outdoor_entity": "sensor.legacy_outdoor",
                "heating_energy_entity": "sensor.heating_energy",
                "daily_energy_entity": "sensor.daily_electricity",
                "hot_water_energy_entity": "sensor.hot_water_energy",
                "overall_spf_entity": "sensor.spf",
            },
            {},
            ctx={},
        )

        self.assertEqual(self.core.calls, 1)
        self.assertEqual(self.core.history_calls, [])
        self.assertEqual(result["place"], "House")
        self.assertTrue(result["compressor"]["active"])
        self.assertEqual(result["heating"]["target_temperature"], 21)
        self.assertEqual(result["hot_water"]["current_temperature"], 48)
        self.assertEqual(
            set(result["temperatures"]), {"flow", "return", "hot_water"}
        )
        self.assertEqual(result["energy"]["heating_today"]["unit"], "kWh")
        self.assertEqual(result["energy"]["daily_total"]["value"], 18.7)
        self.assertEqual(result["energy"]["daily_total"]["unit"], "kWh")
        self.assertEqual(result["energy"]["daily_total_yesterday"]["value"], 15.3)
        self.assertEqual(result["energy"]["heating_yesterday"]["value"], 14.1)
        self.assertEqual(result["energy"]["hot_water_today"]["value"], 3.2)
        self.assertEqual(result["energy"]["hot_water_yesterday"]["value"], 1.2)
        self.assertEqual(result["seasonal_spf"]["overall"]["value"], 4.2)
        self.assertEqual(set(result["seasonal_spf"]), {"overall"})

    def test_missing_and_unavailable_values_are_safe(self):
        result = server.fetch(
            {
                "flow_entity": "sensor.missing",
                "hot_water_temperature_entity": "sensor.unavailable",
                "compressor_entity": "binary_sensor.missing",
                "heating_entity": "climate.missing",
            },
            {},
            ctx={},
        )

        self.assertIsNone(result["temperatures"]["hot_water"]["value"])
        self.assertFalse(result["temperatures"]["hot_water"]["available"])
        self.assertFalse(result["temperatures"]["flow"]["available"])
        self.assertIsNone(result["compressor"]["active"])
        self.assertIsNone(result["heating"]["mode"])
        self.assertIsNone(result["energy"]["daily_total_yesterday"]["value"])
        self.assertFalse(result["energy"]["daily_total_yesterday"]["available"])

    def test_entity_choices_are_domain_scoped(self):
        self.assertEqual(server.choices("heating")[0]["value"], "climate.example")
        self.assertEqual(server.choices("hot_water")[0]["value"], "water_heater.example")
        self.assertEqual(server.choices("sensor")[0]["value"], "sensor.example")
        self.assertEqual(server.choices("unknown"), [])

    def test_core_error_is_returned_as_widget_error(self):
        self.core.error = RuntimeError("Home Assistant offline")
        result = server.fetch({}, {}, ctx={})
        self.assertEqual(result, {"error": "Home Assistant offline"})
        self.assertEqual(self.core.calls, 1)

    def test_history_error_is_exposed_when_no_last_period_is_available(self):
        self.core.history_error = RuntimeError("Recorder unavailable")
        daily_state = next(
            state
            for state in self.core.states
            if state["entity_id"] == "sensor.daily_electricity"
        )
        daily_state["attributes"].pop("last_period")
        result = server.fetch(
            {"daily_energy_entity": "sensor.daily_electricity"},
            {},
            ctx={},
        )
        yesterday = result["energy"]["daily_total_yesterday"]
        self.assertIsNone(yesterday["value"])
        self.assertFalse(yesterday["available"])
        self.assertEqual(yesterday["error"], "Recorder unavailable")

    def test_history_window_snapshot_is_not_treated_as_yesterday_change(self):
        yesterday = (datetime.now(timezone.utc).astimezone().date() - timedelta(days=1))
        changed_at = datetime.now().astimezone().replace(
            year=yesterday.year,
            month=yesterday.month,
            day=yesterday.day,
            hour=23,
            minute=59,
            second=0,
            microsecond=0,
        )
        self.core.history_states["sensor.hot_water_energy"] = [
            {"state": "3.2", "last_updated": changed_at.isoformat()}
        ]
        hot_water_state = next(
            state
            for state in self.core.states
            if state["entity_id"] == "sensor.hot_water_energy"
        )
        hot_water_state["attributes"].pop("last_period")
        result = server.fetch(
            {"hot_water_energy_entity": "sensor.hot_water_energy"},
            {},
            ctx={},
        )
        yesterday_data = result["energy"]["hot_water_yesterday"]
        self.assertIsNone(yesterday_data["value"])
        self.assertFalse(yesterday_data["available"])

    def test_hot_water_yesterday_uses_its_own_daily_counter(self):
        result = server.fetch(
            {
                "daily_energy_entity": "sensor.daily_electricity",
                "heating_energy_entity": "sensor.heating_energy",
                "hot_water_energy_entity": "sensor.hot_water_energy",
            },
            {},
            ctx={},
        )
        hot_water = result["energy"]["hot_water_yesterday"]
        self.assertEqual(hot_water["value"], 1.2)
        self.assertEqual(hot_water["unit"], "kWh")
        self.assertTrue(hot_water["available"])
        self.assertEqual(hot_water["name"], "sensor.hot_water_energy")

    def test_hot_water_yesterday_is_not_derived_when_counter_has_no_value(self):
        hot_water_state = next(
            state
            for state in self.core.states
            if state["entity_id"] == "sensor.hot_water_energy"
        )
        hot_water_state["attributes"].pop("last_period")
        self.core.history_states["sensor.hot_water_energy"] = []
        result = server.fetch(
            {
                "daily_energy_entity": "sensor.daily_electricity",
                "heating_energy_entity": "sensor.heating_energy",
                "hot_water_energy_entity": "sensor.hot_water_energy",
            },
            {},
            ctx={},
        )
        hot_water = result["energy"]["hot_water_yesterday"]
        self.assertIsNone(hot_water["value"])
        self.assertFalse(hot_water["available"])

    def test_manifest_has_no_personal_entity_defaults_and_all_sizes(self):
        manifest = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["supports"]["sizes"], ["xs", "sm", "md", "lg"])
        self.assertIn("de", manifest["locales"])
        selectors = [o for o in manifest["cell_options"] if o["type"] == "select"]
        option_names = {o["name"] for o in manifest["cell_options"]}
        self.assertFalse(
            option_names
            & {
                "outdoor_entity",
                "buffer_entity",
                "heating_spf_entity",
                "hot_water_spf_entity",
            }
        )
        self.assertTrue(selectors)
        self.assertTrue(all(o["default"] == "" for o in selectors))
        client = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")
        self.assertIn("export default function render(shadow, ctx)", client)
        self.assertIn("ctx?.cell?.size", client)
        self.assertIn("if (data.error)", client)
        self.assertIn("spectra-widgets.css", client)
        self.assertIn("overall_spf", client)
        self.assertIn("energy.daily_total", client)
        self.assertIn("daily_energy_entity", option_names)
        self.assertIn(
            "daily_energy_entity",
            (PLUGIN_DIR / "server.py").read_text(encoding="utf-8"),
        )
        self.assertIn("hp-energy-split", client)
        self.assertIn("hp-energy-total", client)
        self.assertIn("hp-yesterday", client)
        self.assertIn('class="hp-detail hp-yesterday"', client)
        self.assertIn('(${escapeHtml(yesterdayLabel)} ${sensorValue(yesterday)})', client)
        self.assertIn('t("yesterday", "Yesterday")', client)
        energy_metric = client[client.index("function energyMetric"):client.index("function temperatureGauge")]
        self.assertNotIn("t(", energy_metric)
        self.assertIn("var(--text-muted)", client)
        self.assertNotIn("daily_yesterday_energy_entity", option_names)
        self.assertNotIn("heating_yesterday_energy_entity", option_names)
        self.assertNotIn("hot_water_yesterday_energy_entity", option_names)
        energy_markup = client[client.index("const energyMarkup"):client.index("const layout")]
        self.assertLess(
            energy_markup.index("hp-energy-total"),
            energy_markup.index("hp-energy-split"),
        )
        self.assertLess(
            energy_markup.index('t("heating"'),
            energy_markup.index('t("hot_water"'),
        )
        self.assertIn(".hp-energy-total .hp-metric { align-items:flex-start; text-align:left; }", client)
        self.assertIn(".hp-energy-total { display:flex; min-height:100%; align-items:center; justify-content:flex-start; }", client)
        self.assertIn(".hp-energy-total .hp-label { font-size:1.3em; }", client)
        self.assertIn(".hp-energy-total .hp-metric strong { font-size:2.5em; }", client)
        self.assertIn("flow", client)
        self.assertIn("return", client)
        self.assertIn("hot_water_tank", client)
        self.assertIn("<svg class=\"hp-temperature-gauge\"", client)
        self.assertIn('role="meter"', client)
        self.assertIn("hp-gauge-track", client)
        self.assertIn("hp-gauge-value", client)
        self.assertIn("hp-gauge-reading", client)
        self.assertIn("stroke-dashoffset", client)
        self.assertEqual(client.count("${temperatureGauge("), 3)
        self.assertIn("temperatures.flow", client)
        self.assertIn("temperatures.return", client)
        self.assertIn("temperatures.hot_water", client)
        self.assertNotIn("heating_now", client)
        self.assertNotIn("Heating now", client)
        self.assertIn(".hp-modes { grid-template-columns:repeat(3,minmax(0,1fr)); }", client)
        self.assertIn(".hp-energy-split { display:flex", client)
        self.assertEqual(client.count('<div class="hp-energy">${energyMarkup}</div>'), 2)
        modes_start = client.index('class="hp-grid hp-modes"')
        spf_position = client.index('t("overall_spf"', modes_start)
        temperatures_position = client.index("hp-temperature-panel", modes_start)
        self.assertLess(spf_position, temperatures_position)
        self.assertNotIn('t("overall_spf"', energy_markup)
        self.assertNotIn('t("outdoor"', client)
        self.assertNotIn('t("buffer"', client)
        self.assertNotIn("border:", client)
        self.assertNotRegex(client, r"#[0-9a-fA-F]{3,8}\b")
        self.assertNotIn("climate.e3_vitocal_17", client)
        english = json.loads((PLUGIN_DIR / "strings" / "en.json").read_text(encoding="utf-8"))
        german = json.loads((PLUGIN_DIR / "strings" / "de.json").read_text(encoding="utf-8"))
        self.assertEqual(set(english), set(german))
        self.assertEqual(english["yesterday"], "Yesterday")
        self.assertEqual(german["yesterday"], "Gestern")
        option_names = {option["name"] for option in manifest["cell_options"]}
        self.assertIn("daily_energy_entity", option_names)


if __name__ == "__main__":
    unittest.main()
