# Tesserae Heat Pump widget

An independent Tesserae widget plugin for Home Assistant heat-pump systems. It shows compressor activity, heating and hot-water modes and targets, circuit temperatures, today's heating/hot-water electricity use, and configured seasonal performance factors (SPF/COP).

## Local development

Requires Docker Desktop with Compose. From this repository, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Initialize-LocalDev.ps1
docker compose up -d
```

The setup script creates a random, stable `TESSERAE_SECRET_KEY` in the ignored local `.env` only if one does not already exist. Compose reads it automatically; keep the `.env` together with `data` to preserve encrypted settings across restarts. Neither file is committed.

Open [http://localhost:8765](http://localhost:8765), complete Tesserae's first-run password setup and onboarding, then configure Home Assistant Core in Tesserae. Enter your HA URL and a Home Assistant long-lived access token in its settings. Keep the token in Tesserae's local data/settings only; do not put credentials in this repository.

The Compose setup is intended for local preview on Windows and publishes Tesserae on port 8765. `./data` is bind-mounted to `/app/data` and ignored by Git, so configuration, pages, and schedules persist across container restarts and repository sessions. The plugin folder is bind-mounted read-only into `/app/plugins/ha_heat_pump`; edits are reflected after Tesserae reloads plugins or restarts.

### Windows-native alternative

If Docker is unavailable, use a local Tesserae source checkout with its development dependencies installed. The script creates a junction under this repository's ignored persistent `data\marketplace\ha_heat_pump` to the plugin directory, leaving the Tesserae source checkout untouched:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-HeatPumpDev.ps1 -TesseraePath C:\path\to\tesserae
```

The script creates the same ignored `.env` key if needed, exports it for Tesserae, and chooses the checkout's `.venv`, then `uv run`, then system `python` (or the Windows `py -3` launcher). It checks that the selected interpreter can import `app.main` before starting. To choose a particular interpreter explicitly, pass `-PythonPath C:\path\to\python.exe`. The server starts on `http://127.0.0.1:8765`; choose another port with `-Port`. It refuses to overwrite an existing `data\marketplace\ha_heat_pump` destination. The junction remains after the server exits so it can be reused; remove the junction itself (not its target) from this repository's `data\marketplace` when you no longer need this widget.

After Home Assistant Core is configured, create a page and add the **Home Assistant, Heat Pump** widget. Select the matching entities in its widget options; entity choices are loaded from HA by domain. Optional sensors can be left unset. Use the Tesserae editor preview (or its `/_test/render` preview endpoint) to inspect the widget while developing.

## Widget fields

The widget reads all HA states in one Core `get_states()` request. For yesterday's energy values it first uses each configured daily counter's `last_period` attribute; when that is unavailable, it falls back to the latest Home Assistant history sample from the previous local day. Select the daily total, heating, and hot-water daily counters in the widget options (the hot-water counter must expose its own `last_period`); do not select sensors that only report current-day ViCare values. Entity IDs are selected locally and are not embedded as defaults. Yesterday's readings appear in lighter, parenthesized text after their corresponding current values; no separate yesterday entities need configuration. The total is shown on the left under “Electricity today”; heating and hot-water values are stacked on its right. Missing, `unknown`, and `unavailable` entities produce blank values rather than breaking the render.

| Display | Suggested Home Assistant entity |
| --- | --- |
| Heating mode / target / current | `climate` |
| Hot-water mode / target / current | `water_heater` |
| Compressor activity | `binary_sensor` |
| Flow, return and hot-water tank temperatures | `sensor` |
| Total daily electricity, plus heating and hot-water daily electricity | `sensor` |
| Overall seasonal SPF | `sensor` |

## Tests

Run the mocked Home Assistant Core smoke tests with Python 3:

```powershell
python -m unittest discover -s ha_heat_pump/tests -v
```

The tests do not contact Home Assistant or any external service.
