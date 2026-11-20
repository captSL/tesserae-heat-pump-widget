# Tesserae Home Assistant Heat Pump Widget

An independent Tesserae 1.x widget for monitoring a Home Assistant heat pump. It displays compressor status, heating and hot-water temperatures and modes, current power, today's energy totals, optional yesterday comparisons, and overall seasonal performance (SPF).
Canvas fragments render edge-to-edge; the full widget retains the standard widget padding.

## Requirements and capabilities

- Tesserae 1.x with the **Home Assistant Core** plugin installed and configured (`ha_core`).
- Home Assistant Core reachable from Tesserae and an HA long-lived access token configured in the Core plugin settings.
- The widget declares `plugin:ha_core` and reads entities through that plugin. It makes no direct network requests, reads no plugin or app settings itself, and writes no files. The Home Assistant Core plugin owns the HA URL, token, and network access.

The browser renderer does not need network access. The backend reads the HA state snapshot and, when yesterday's display is enabled and no `last_period` value is available, queries HA history. The day boundary and clock use Tesserae's application timezone.

## Install

For a manual install, copy the `ha_heat_pump` directory into the Tesserae `plugins` directory, then reload plugins or restart Tesserae. Make sure Home Assistant Core is installed and configured first. Create a Tesserae page, add **Home Assistant, Heat Pump**, and select the entities in the widget options.

Optional entity selectors can be left blank. Heating and hot-water temperatures fall back to their configured `climate` and `water_heater` entities when a dedicated sensor is unavailable. Daily energy counters can provide `last_period`; if not, the widget uses HA history when **Show yesterday's energy** is enabled. Set **Show overall SPF** to false to hide the SPF reading.

| Widget option | Home Assistant entity or setting |
| --- | --- |
| Compressor status | `binary_sensor` |
| Heating temperature | `sensor`; optional `climate` fallback |
| Hot-water temperature | `sensor`; optional `water_heater` fallback |
| Current consumption | Optional `sensor` |
| Heating / hot-water modes | Optional `climate` / `water_heater` |
| Total, heating, hot-water daily electricity | Optional `sensor` counters |
| Overall seasonal performance | Optional `sensor` |
| Show heating / hot-water panels, yesterday, temperature gauge, overall SPF, monochrome display | Widget display settings |
| Title | Optional label |

Enable **Monochrome display** for grayscale panels. It uses a dark compressor tile with white text, gray temperature fills, and subtly differentiated gray energy cards.

## Local development

Requires Docker Desktop with Compose. The supplied Compose file runs Tesserae on port 8765, persists its data under the ignored `data` directory, and mounts this widget read-only for local preview.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Initialize-LocalDev.ps1
docker compose up -d
```

Open [http://localhost:8765](http://localhost:8765), complete Tesserae's first-run setup, and configure Home Assistant Core. The setup script generates a random, stable `TESSERAE_SECRET_KEY` in the ignored `.env` only if one does not already exist. Keep `.env` with `data` to preserve encrypted settings across restarts; neither is committed. Store the HA token in Home Assistant Core settings, not in this repository.

For Windows-native development with an existing Tesserae source checkout and dependencies installed, use:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-HeatPumpDev.ps1 -TesseraePath C:\path\to\tesserae
```

The script links the plugin into the ignored local Tesserae data directory and starts the development server on `http://127.0.0.1:8765`. Use `-Port` or `-PythonPath` to select a different port or Python interpreter. It refuses to overwrite an existing plugin path.

## Tests

Run the isolated, mocked Home Assistant Core tests with Python 3:

```powershell
python -m unittest discover -s ha_heat_pump/tests -v
```

The tests load the widget's `server.py` directly and stub only the Tesserae/Flask application dependencies. They do not import a Tesserae source checkout or contact Home Assistant or any external service.

## License

This project is distributed under the GNU Affero General Public License, version 3 or later. See [LICENSE](LICENSE).
