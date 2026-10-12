import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR))

import server  # noqa: E402


class FakeCore:
    def __init__(self, states=None, error=None):
        self.states = states or []
        self.error = error
        self.calls = 0

    def get_states(self):
        self.calls += 1
        if self.error:
            raise self.error
        return self.states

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
                entity("sensor.outdoor", "-2.5", unit_of_measurement="°C"),
                entity("sensor.flow", "35", unit_of_measurement="°C"),
                entity("sensor.return", "29", unit_of_measurement="°C"),
                entity("sensor.heating_energy", "12.4", unit_of_measurement="kWh"),
                entity("sensor.spf", "4.2"),
                entity("sensor.unavailable", "unavailable", unit_of_measurement="°C"),
            ]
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
                "outdoor_entity": "sensor.outdoor",
                "flow_entity": "sensor.flow",
                "return_entity": "sensor.return",
                "heating_energy_entity": "sensor.heating_energy",
                "overall_spf_entity": "sensor.spf",
            },
            {},
            ctx={},
        )

        self.assertEqual(self.core.calls, 1)
        self.assertEqual(result["place"], "House")
        self.assertTrue(result["compressor"]["active"])
        self.assertEqual(result["heating"]["target_temperature"], 21)
        self.assertEqual(result["hot_water"]["current_temperature"], 48)
        self.assertEqual(result["temperatures"]["outdoor"]["value"], -2.5)
        self.assertEqual(result["energy"]["heating_today"]["unit"], "kWh")
        self.assertEqual(result["seasonal_spf"]["overall"]["value"], 4.2)
        self.assertIsNone(result["seasonal_spf"]["heating"]["value"])

    def test_missing_and_unavailable_values_are_safe(self):
        result = server.fetch(
            {
                "outdoor_entity": "sensor.unavailable",
                "flow_entity": "sensor.missing",
                "compressor_entity": "binary_sensor.missing",
                "heating_entity": "climate.missing",
            },
            {},
            ctx={},
        )

        self.assertIsNone(result["temperatures"]["outdoor"]["value"])
        self.assertFalse(result["temperatures"]["outdoor"]["available"])
        self.assertFalse(result["temperatures"]["flow"]["available"])
        self.assertIsNone(result["compressor"]["active"])
        self.assertIsNone(result["heating"]["mode"])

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

    def test_manifest_has_no_personal_entity_defaults_and_all_sizes(self):
        manifest = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["supports"]["sizes"], ["xs", "sm", "md", "lg"])
        self.assertIn("de", manifest["locales"])
        selectors = [o for o in manifest["cell_options"] if o["type"] == "select"]
        self.assertTrue(selectors)
        self.assertTrue(all(o["default"] == "" for o in selectors))
        client = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")
        self.assertIn("export default function render(shadow, ctx)", client)
        self.assertIn("ctx?.cell?.size", client)
        self.assertIn("if (data.error)", client)
        self.assertIn("spectra-widgets.css", client)
        self.assertNotIn("border:", client)
        self.assertNotRegex(client, r"#[0-9a-fA-F]{3,8}\b")
        self.assertNotIn("climate.e3_vitocal_17", client)
        english = json.loads((PLUGIN_DIR / "strings" / "en.json").read_text(encoding="utf-8"))
        german = json.loads((PLUGIN_DIR / "strings" / "de.json").read_text(encoding="utf-8"))
        self.assertEqual(set(english), set(german))


if __name__ == "__main__":
    unittest.main()
