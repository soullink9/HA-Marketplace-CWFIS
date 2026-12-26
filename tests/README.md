# Tests

The tests run a real Home Assistant inside pytest, with `pytest-homeassistant-custom-component`, and fake the CWFIS
and Open-Meteo servers at the HTTP layer, so they need no network. From the repository root, on Python 3.14:

```sh
python -m pip install -r requirements_test.txt
python -m pytest
node --test tests/frontend/*.test.mjs
```

`scripts/check.sh` runs them along with ruff, the type check and the zip build, as CI does. Home is a random spot on every run; the
seed is in pytest's header, and `CWFIS_TEST_SEED=<seed> python -m pytest` replays a run.

| File | What it checks |
|---|---|
| `conftest.py` | Shared fixtures: custom integrations enabled, Home and the sensors CWFIS reads, the fake servers |
| `fakes.py` | The fake servers, the test data builders (`fire()`, `forecast()`, `near()`), and setting up, updating and restarting the integration |
| `test_init.py` | Setup, every entity's unique ID, name and icon, which start disabled, retrying when CWFIS is down, unloading, and removal deleting the saved baseline |
| `test_config_flow.py` | One-click setup (checking CWFIS answers first, with no location, and the error while it doesn't), one entry only, and the Configure form (saving, reloading, the distance check) |
| `test_coordinator.py` | Requests: rounded locations, search boxes covering the radius, no redirects, JSON only, size limits, nothing private in the log |
| `test_sensor.py` | National, province and zone sensors, Smoke impact and Fire threat, across normal, dirty, hostile and partly failing data; device classes and units (areas stay in hectares with US units) |
| `test_binary_sensor.py` | Fire within alert radius, Fire upwind and Wildfire smoke, following the wind and PM2.5 sensors |
| `test_event.py` | Fire alert events, and the saved baseline across restarts, including unreadable saved files |
| `test_geo_location.py` | Map markers for all, nearby or no fires, following the fires; their registry entries come and go with them, across restarts too |
| `test_repairs.py` | Repairs for a watch zone, wind sensor or PM2.5 sensor that no longer exists: raised once Home Assistant has started, cleared once fixed or removed with the integration |
| `test_image.py` | Map images: only a real PNG within the size limit is shown; GeoServer's error text is logged short and plain |
| `test_diagnostics.py` | The diagnostics download, and that no location survives in it |
| `test_helpers.py` | The value checks, air quality levels, error text and location rounding |
| `test_texts.py` | The sentences CWFIS writes: both languages complete, miles or kilometres, the local clock, reasons and alert summaries on the real sensors |
| `test_dashboard.py` | The `cwfis/dashboard` answer (zones, entities by unique ID, hidden and disabled ones left out), the `cwfis/dashboard/data` subscription, and the scripts being served |
| `test_blueprints.py` | Both alert blueprints run as real automations: what they notify about, the message, and the page a tap opens |
| `test_smoke_blueprints.py` | Smoke mode and the window reminder run as real automations: what smoke mode changes and puts back, also after a restart, and what the reminder says and when |
| `frontend/cwfis-dashboard.test.mjs` | The dashboard's views and cards from a layout, the language, and leaving out what doesn't exist (`node --test tests/frontend/*.test.mjs`) |
| `frontend/cwfis-card.test.mjs` | The dashboard card's numbers, distances, sorting, axis and words |
| `test_repository.py` | No URLs in translations, Configure labels, the blueprints and their icon, the minimum Home Assistant everywhere it's named, README and docs links, the manifest, every quality scale rule met, strict typing on |
| `test_release.py` | The release scripts (date versions, notes, the zip, publishing to a fake Gitea, planning GitHub's releases) and the workflows (no telemetry, bash, no actions on Gitea, pinned actions) |
