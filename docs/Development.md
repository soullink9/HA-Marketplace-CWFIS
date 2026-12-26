# Development

This page explains how the code fits together. How to check a change and how to release are in the repository's [CONTRIBUTING.md](../CONTRIBUTING.md).

## File structure

```text
README.md                 the front page; CHANGELOG.md and CONTRIBUTING.md sit next to it
docs/                     every other page; images/blueprints/cwfis.svg is the source of the blueprints' icon
scripts/                  the checks and release helpers every workflow runs (see Tests and releases below)
.gitea/workflows/         tests and releases on Gitea, the main copy (no GitHub needed)
.github/workflows/        GitHub's checks (hassfest, the Marketplace's) and its copy of each release
requirements_test.txt     what the tests install: pytest-homeassistant-custom-component
requirements_typing.txt   what the type check installs (in .venv-typing/): mypy and the Home Assistant release targeted
tests/
├── README.md                   what each test checks
├── conftest.py                 shared fixtures: Home and its sensors, the fake servers
├── fakes.py                    the fake CWFIS and Open-Meteo servers, test data builders
├── test_<platform>.py          one per platform (sensor, binary_sensor, event, geo_location, image)
├── test_init.py, test_config_flow.py, test_coordinator.py, test_diagnostics.py, test_helpers.py
├── test_repairs.py             repairs for watch zones and sensors that no longer exist
├── test_texts.py, test_dashboard.py, test_blueprints.py   wording, the dashboard's layout, the blueprints run as automations
├── frontend/*.test.mjs         the dashboard's JavaScript (node --test)
├── test_smoke_blueprints.py    smoke mode and the window reminder, run as automations with made-up devices
├── test_repository.py          translations, the blueprints, versions, links and the quality scale
└── test_release.py             the release scripts and workflows, publishing against a fake Gitea
blueprints/automation/cwfis/  the blueprints (two for alerts, two for smoke at home) and the icon they share (icon.png, icon@2x.png)
custom_components/cwfis/
├── LICENSE                     MIT, the same as the repository's
├── __init__.py                 setup, unload and removal
├── manifest.json               metadata and version number
├── quality_scale.yaml          how each rule of Home Assistant's quality scale is met, or why it doesn't apply
├── const.py                    URLs, layer names, option keys, defaults, lookup tables
├── helpers.py                  small pure functions (distance, bearing, data clean-up)
├── coordinator.py              fetches all data once per update and does the calculations
├── entity.py                   base entity: shared device, naming and availability
├── sensor.py                   all sensors
├── binary_sensor.py            Fire within alert radius, Fire upwind, Wildfire smoke
├── event.py                    Fire alert event entity
├── geo_location.py             map markers
├── image.py                    map images
├── texts.py                    the sentences CWFIS writes itself (advice, reasons, summaries), in English and French
├── dashboard.py                the CWFIS dashboard: serves its scripts, and sends them its layout and data
├── frontend/cwfis-dashboard.js the CWFIS dashboard itself (a dashboard strategy, plain JavaScript)
├── frontend/cwfis-card.js      the dashboard's own card: fire tables, the smoke chart, Canada's numbers
├── config_flow.py              setup (after checking CWFIS can be reached) and the Configure form, in sections
├── diagnostics.py              the diagnostics download, every location detail redacted
├── translations/en.json, fr.json  entity names, form text, event types, error messages and repairs (French: AI-generated)
├── icons.json                  entity icons, by translation key
└── brand/                      integration icon (icon.png, icon@2x.png)
```

The blueprints' icon is drawn from `docs/images/blueprints/cwfis.svg`, on the same blueprint-paper tile as the icons in HA-Marketplace-Blueprints. After changing it, render it again at 256×256 (`icon.png`) and 512×512 (`icon@2x.png`) with any SVG renderer.

## How an update works

1. Every 30 minutes, `CwfisCoordinator._async_update_data()` in `coordinator.py` runs.
2. It fetches this season's reported fires, plus any older fire still burning. **This is the only required request**: if it fails, the update fails and Home Assistant retries.
3. Every other source is optional and wrapped in `_optional()`: fires known at midnight (for Reported today), prescribed burns, last year's numbers (cached for the day) and the Open-Meteo forecast. A failure there sets only its own value to `None`, which shows as "unknown".
4. For Home and each watch zone, `_zone_data()` fetches hotspots, perimeters and fire danger around that zone. It also works out the distance and bearing to every active fire. The small module-level helpers `_perimeter_distances()` and `_danger_codes()` turn the raw perimeter and danger layers into numbers, and `_by_province()` builds the per-agency totals.
5. Server data is untrusted. A response that isn't a GeoJSON feature collection counts as a failed request (`_wfs()`). Inside one, every fire record goes through `helpers.clean_fire()`, which turns a field with the wrong type or an impossible value (NaN, infinity, a huge number, `true` where a number belongs) into `None`, and every other number goes through `helpers.number()` with its range. The limits are in `const.py` (`MAX_FIRE_SIZE_HA`, `MAX_PM25`, `MAX_GEOMETRY_DEPTH`, `MAX_PERIMETER_VERTICES`, `MAX_MAP_BYTES`). A bad record or value is skipped, never fatal; add a case to the "Hostile data" scenario when a new one turns up.
6. Every request goes through `_get_json()` and the module-level `fetch_json()`: a timeout, no redirects (a moved server is a failed request), HTTP 200 with a JSON content type, and a size limit (`MAX_WFS_BYTES`, `MAX_FORECAST_BYTES`). At most `MAX_PARALLEL_REQUESTS` run at once. Home and each zone are rounded with `helpers.rounded()` before they go into a request; distances use the exact location. How each request went is kept in `coordinator.last_requests` for the diagnostics download. Failures are logged and reported with `helpers.error_reason()`, which never includes the request's address.
7. Everything is returned as one plain dict, `coordinator.data`. Every entity reads from it, so the servers are queried once per update no matter how many entities there are.
8. Once Home Assistant has started, each update also runs `check_settings()`: a watch zone, wind sensor or PM2.5 sensor on the Configure form that no longer exists raises a repair (Settings → Repairs), which clears itself once it's fixed.

Adding the integration first runs `async_check_service()`: one request for a single fire ID, with no location, so a Home Assistant that can't reach CWFIS gets an error on the setup form instead of an entry that keeps retrying.

## The data dict

| Key | Contents |
|---|---|
| `zones` | `{zone id: {...}}` for `home` and each watch zone: `name`, `all` (fires with distance and bearing, nearest first), `nearby`, `nearest`, `hotspots`, `perimeter`, `danger`, `prescribed` |
| `fires` | `{fire id: fire}`, measured from Home. Used by map markers and the "fire out" check. |
| `provinces` | `{agency code: {...}}` with `active`, `out_of_control`, `reported_today` (None: unknown), `total` and `area` (ha) |
| `new_today`, `largest`, `last_year` | For the dashboard: fires first reported today (None: unknown), the season's largest, and last year's totals (None: unknown) |
| `reported_today`, `active`, `out`, `total`, `area`, `fires_vs_last_year`, `area_vs_last_year`, `smoke_forecast` | National sensor values |
| `<key>_attrs` | Attributes for the national sensor with that key, picked up automatically |
| `smoke_pool` | Fires within the smoke radius of Home, used by the binary sensors |

## Entity naming and IDs

`entity.py` gives every entity a translation key and unique ID. The names are in `translations/en.json` and the icons
in `icons.json`, under `entity.<platform>.<translation key>`:

- National and Home entities use the key itself (`nearby`, "Active fires nearby"), with unique ID `<entry id>_<key>`.
- Extra zones use `<key>_zone`, whose name has a `{zone}` placeholder ("Active fires nearby ({zone})"), with unique
  ID `<entry id>_<zone id>_<key>`.
- Provinces use `<key>_province`, whose name has a `{province}` placeholder ("Active fires ({province})"), with
  unique ID `<entry id>_<code>_<key>`.

Unique IDs and the English names must never change: a new install's entity IDs come from the names.
`tests/test_init.py` fails if either does, or if an entity has no name or icon.

Map markers (`geo_location`) are named "CWFIS {fire}" (translation key `fire_marker`), belong to no device (there can be hundreds), and have the unique ID `<entry id>_fire_<national fire id>`, so a marker keeps its entity ID across restarts. A marker whose fire goes out is removed from the entity registry too, and at setup any marker left from a fire that went out while Home Assistant was stopped is cleared, so none are left orphaned.

Each zone's Prescribed burns sensor starts disabled on a new install (`DISABLED_BY_DEFAULT` in `sensor.py`): it's the least used number and never feeds an alert or Fire threat.

## Wording, languages and units

Home Assistant translates entity names, states and form text from `translations/<language>.json`. A whole sentence in an attribute (`advice`, `reason`, `summary`) can't be translated that way, so `texts.py` keeps those in English and French. `coordinator.wording` gives the `Wording` for the moment it's asked: the language (the **Language of advice and alerts** setting, or Home Assistant's), miles or kilometres from Home Assistant's unit system, and a 12- or 24-hour clock from its country. State values never change with the language, so automations keep working.

To add a language: copy `translations/en.json` to `<language>.json`, add the language's block to `TEXTS` in `texts.py` and to `TEXTS` in `frontend/cwfis-dashboard.js` and `frontend/cwfis-card.js`, and add it to `LANGUAGES` in `const.py` and to `selector.language` in every translation. The tests check every language has every string with the same placeholders.

## The dashboard

`async_setup()` in `__init__.py` calls `dashboard.async_setup_dashboard()`: it serves `frontend/` at `/cwfis_frontend`, has every page load `cwfis-dashboard.js?v=<version>` and `cwfis-card.js?v=<version>` (`frontend.add_extra_js_url`), and registers two read-only websocket commands. The script registers the `custom:cwfis` dashboard strategy and lists it under **Community dashboards** (`window.customStrategies`). Each time the dashboard opens it asks `cwfis/dashboard` for the zones, provinces, maps and the entity IDs of everything enabled (looked up by unique ID, so renamed entities are found), and `buildDashboard()` turns that into views. `buildDashboard()` is a pure function so `node --test` can check it without a browser.

Most cards are Home Assistant's own. `cwfis-card.js` draws the rest: fire tables, the smoke chart and Canada's numbers. Every card on the page shares one `cwfis/dashboard/data` subscription, which sends `dashboard_data()` at once, after every update (`follow_updates()`) and null when the entry unloads. That data doesn't depend on which entities are enabled, so build anything that must always show from it, and it keeps long lists out of entity attributes, which Home Assistant saves to its database. While the layout is null, every view holds a `waiting` card, which reloads the page once there's data; the views keep their paths, because Home Assistant shows a blank page for a view that's gone.

The frontend is an `after_dependency`, not a dependency: every Home Assistant with a user interface has it, and the tests (whose requirements don't include the frontend's package) still set the integration up.

## Data sources

All URLs and layer names are in `const.py`. The fire data follows Natural Resources Canada's [How to Access CWFIS Data Services](https://cwfis.cfs.nrcan.gc.ca/downloads/docs/en/how-tos/how-to-access-cwfis-data-services.pdf) guide:

- **CWFIF GeoServer** (`geoserver.cwfif.nrcan.gc.ca`): WFS 2.0 with CQL filters. `now() >= record_start AND now() <= record_end` selects each fire's current record.
- **Legacy CWFIS GeoServer** (`cwfis.cfs.nrcan.gc.ca`): WFS 1.0.0 for hotspots, perimeters and fire danger, using a lon/lat bounding box around each zone, and WMS 1.3.0 for the map images. NRCan plans to migrate these layers to CWFIF.
- **Open-Meteo** air-quality API: hourly `pm2_5` for Home, three days ahead.

To see what a layer contains, request `...?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=<layer>&COUNT=1&OUTPUTFORMAT=application/json` in a browser.

## Testing

```bash
python -m pip install --require-hashes --only-binary=:all: -r requirements-ci.txt
python -m pip install -r requirements_test.txt
python -m venv .venv-typing && .venv-typing/bin/python -m pip install -r requirements_typing.txt
scripts/check.sh
```

`scripts/install.sh` does the three installs. `scripts/check.sh` runs ruff, the type check (`mypy --strict` in `.venv-typing/`), the tests and the zip build.

The tests run a real Home Assistant inside pytest (`pytest-homeassistant-custom-component`). They set the integration up the way Home Assistant does, fake the CWFIS and Open-Meteo servers at the HTTP layer (`tests/fakes.py`), and read what Home Assistant shows through `hass.states`. Nothing touches the network. Home is a random spot on every run, and everything else is placed relative to it; the seed is in pytest's header, and `CWFIS_TEST_SEED=<seed>` replays a run. When a real-world data problem turns up, add the server data that caused it and the states you expect.

`pytest-homeassistant-custom-component` follows Home Assistant's releases with a delay. Until a version for the current release exists, the tests run on the newest one that works (named in `requirements_test.txt`), and each release is also tried on a real Home Assistant.

## Quality scale and security trade-offs

CWFIS meets Home Assistant's [integration quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/) up to **Platinum** (`"quality_scale": "platinum"` in `manifest.json`). `custom_components/cwfis/quality_scale.yaml` lists every rule as done or exempt; hassfest only checks that file for Home Assistant's own integrations, so `tests/test_repository.py` checks it here, and fails when Home Assistant adds a rule the file doesn't list. The Platinum rules in practice:

- **Strict typing:** every function is typed and `mypy --strict` passes (settings in `pyproject.toml`), against the Home Assistant release CWFIS targets (`requirements_typing.txt`). The coordinator's data stays plain dicts, named by the type aliases `CwfisData`, `ZoneData` and `Fire`, because the same dicts are saved, compared and shown as attributes.
- **Async, with Home Assistant's web session:** there's no library; every request goes through Home Assistant's shared aiohttp session.

The rules that don't apply, and why:

- **Authentication, reauthentication, reconfiguring:** the data is public and needs no account or address; everything adjustable is on the Configure form, and Home's location comes from Home Assistant itself.
- **Actions, triggers and conditions:** the integration registers none; the Fire alert event entity is the way to automate on fire changes.
- **Discovery, devices that come and go, stale devices:** there's one service device, created at setup. Map markers come and go with the fires, without a device.
- **Entity categories:** every entity is primary data; there are no settings or diagnostic entities (diagnostics come from the diagnostics download).
- **Config entry migrations:** the entry is still at version 1 and keeps nothing in `entry.data`. A change to what the options hold bumps the version and adds a step to `async_migrate_entry`.
- **A "Verify SSL" option:** every server is a public HTTPS service with a valid certificate, so verification is always on.
- **Blocking private network addresses:** the servers are fixed public addresses in `const.py`, never typed in by the user.
- **The raw server responses in diagnostics:** the fire layers run to megabytes of public data, so the download keeps each request's status, size and error instead (`coordinator.last_requests`), and the parsed results.

## Tests and releases: the files

Gitea is the main copy of this repository; it push-mirrors to GitHub, the public copy people install from.

| File | What it does |
|---|---|
| `scripts/install.sh` | Installs what the checks need from PyPI: ruff (pinned by hash), `requirements_test.txt`, and `requirements_typing.txt` in its own environment (`.venv-typing/`) |
| `scripts/check.sh` | Every check: ruff, the type check (mypy), the tests, and building and checking the zip. Each workflow runs it, so Gitea and GitHub check the same way |
| `.gitea/workflows/test.yml` | Runs every check on each push to Gitea (lint, the tests and building the zip, on Python 3.14), with no actions downloaded from GitHub |
| `.gitea/workflows/release.yml` | Publishes a release on Gitea (Run workflow button, or a pushed version tag); its tag then reaches GitHub through the push mirror |
| `.github/workflows/release.yml` | After any push from Gitea's mirror (or from its Run workflow button), publishes every version tag GitHub has no release for yet, with the same files, title and notes as Gitea's: the copy the Marketplace installs from |
| `.github/workflows/ci.yml` | GitHub's checks on every push: lint, the tests and Home Assistant's `hassfest` (which comes from GitHub, so it runs only there) |
| `.github/workflows/validate.yml` | The Marketplace's own checks (the HACS action), which its catalog requires; GitHub only, for the same reason |
| `scripts/release_notes.py` | Shared by both release workflows: checks the version, gives the release's title, writes the notes (install steps with the zip's address on GitHub, then the changelog section) |
| `scripts/build_package.py` | Builds `dist/cwfis.zip`, the same bytes every time, and checks it with `check_package.py` |
| `scripts/check_package.py` | Checks the zip the way it gets installed: one `cwfis/` folder, a manifest for that domain at the repository's version, the icon, exactly the integration's files |
| `scripts/publish_gitea_release.py` | Creates or updates the Gitea release and uploads its files, through Gitea's API (standard library only) |
| `scripts/plan_github_releases.py` | Used by the GitHub release workflow: lists the version tags GitHub has no published release for yet, oldest first by version number, and which one becomes "Latest" (standard library only) |
| `scripts/publish_github_release.sh` | Publishes one GitHub release with `gh`, on the tag Gitea sent and never creating one |
| `tests/test_release.py` | Tests the release scripts, publishing against a fake Gitea server, and checks the workflows: no telemetry, bash, no actions on Gitea, pinned actions on GitHub |
