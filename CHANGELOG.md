# Changelog

## 2026.12.25.2

Two new blueprints for smoke at home. No changes to the integration.

- **CWFIS smoke mode.** While wildfire smoke is in the air, it turns on air purifiers, runs the HVAC fan, closes fresh-air
  intakes, turns off exhaust fans, and pauses automations that would pull smoke in. It puts things back once the air
  has been clean for an hour, except what you changed yourself. It needs a toggle helper, which also lets you start or
  end it by hand, and it carries on after a restart.
- **CWFIS windows and smoke reminder.** Tells you which windows and doors are open when smoke arrives or is forecast,
  warns you if one is opened while it's smoky, and says when you can air out the house again. Forecast and airing out
  messages wait until morning.
- Both send messages to a phone, a Matrix room or any other notify entity. How to set them up is in
  [Dashboards and Automations](docs/Dashboards-and-Automations.md#smoke-at-home).

### Repository

- New `tests/test_smoke_blueprints.py` runs both as real automations with made-up devices: smoke that comes back, a
  restart in the middle, changes made by hand, and a thermostat without the chosen fan speed. They haven't been tried
  with real devices.

## 2026.12.25

No changes to the integration. The blueprints now have a picture.

- **Blueprint icon.** An `icon.png` (256×256) and an `icon@2x.png` (512×512) sit next to the two blueprints, for tools
  that install and update blueprints and show the picture they find there: a wildfire among trees, in the style of
  the HA-Marketplace-Blueprints icons. Both blueprints share it. The blueprints themselves haven't changed.

### Repository

- The icon's SVG source is `docs/images/blueprints/cwfis.svg`, and a test checks that the source and both sizes exist.

## 2026.12.22

A much fuller CWFIS dashboard, and the Canada tab is no longer blank.

- **The Canada tab always has something to show.** It was built only from the Canada-wide sensors (Active fires, Area
  burned and so on), so with those disabled or hidden it was completely blank. It now gets its numbers from the
  integration itself, whichever sensors are on. Opening any tab while CWFIS was restarting could also leave a blank
  page: every tab now says CWFIS isn't ready, and fills in by itself once it is.
- **Fires tab.** Up to 20 fires inside each zone's alert radius, fires reported today across Canada, the largest
  active ones, the Fire alert log, and how many fires were nearby over the last 90 days. Select a fire to open its map
  marker.
- **Smoke tab.** An hour-by-hour PM2.5 forecast for the next 48 hours for each zone, coloured by air quality level. With
  your own sensors set, also your PM2.5 readings over the last week and the fires upwind of Home.
- **A fuller Canada tab.** Active fires by stage of control, this season against the same date last year, the ten largest
  fires of the season, and for each province the active and out-of-control fires, today's new ones, the season's total and
  the area burned.
- **A fuller Overview.** Each zone adds the 48-hour smoke forecast and how its threat and smoke levels changed over the
  last 7 days.
- The Fire alert log moved from the Canada tab to the Fires tab, and the smoke map picture to the Smoke tab.
- A wind or PM2.5 sensor you've cleared from the settings no longer leaves an unavailable tile on the dashboard.

If the new tabs don't show after updating, refresh the page once (Ctrl+Shift+R). A dashboard you took control of is
yours and doesn't change; add CWFIS again under **Settings → Dashboards** to get the new one.

### Repository

- New `frontend/cwfis-card.js`, the dashboard's own card for what Home Assistant's cards can't show (plain JavaScript, no
  build step, nothing downloaded), and the read-only `cwfis/dashboard/data` websocket subscription that feeds it.
  Nothing new is requested from CWFIS or Open-Meteo, and nothing is added to entity attributes or the database.
- The coordinator keeps the hourly forecast, today's new fires, the season's largest and more numbers per province. The
  hourly forecast is redacted in the diagnostics download.
- Tried in a running Home Assistant 2026.12.3 with made-up fires, in and out of fire season, in English and French, on
  desktop and phone sizes, with CWFIS down, and with the sensors hidden.

## 2026.12.21.2

Fixes a failed check on GitHub. Nothing changes in how CWFIS works.

### Repository

- `manifest.json` lists its keys in the order Home Assistant's own check (hassfest) requires: domain, name, then
  alphabetical. 2026.12.21 added two in the wrong place, so hassfest failed on GitHub. A test now checks the order.

## 2026.12.21

Polish: a ready-made dashboard, alerts that read well in your own units, a tidier settings form, and French.

- **A ready-made CWFIS dashboard.** **Settings → Dashboards → Add dashboard** now lists **CWFIS** under Community
  dashboards. It has an overview of every zone (a coloured box saying what needs attention and what to do, every
  number, and a table of the closest fires), a map with a fire icon for each active fire, and a Canada view with the
  season, its trend, every province, your map pictures and the Fire alert log. It follows your zones, provinces and
  maps by itself. If it isn't listed, refresh the page once after updating.
- **Alerts in miles or kilometres, as your Home Assistant uses.** Fire threat's `reason`, the advice and the new
  summaries now give distances in your units, fire IDs as short as their map markers ("BC K71668", not
  "2026_BC_2026_K71668"), and sizes with acres added for people who use miles. The wording of `reason` changes a
  little; its state values don't.
- **Smoke impact says when.** A new `summary` attribute says when smoke will be at its worst, for example "PM2.5 peaks
  at 74 µg/m³ tomorrow at 5 AM", and the local impact alert blueprint now includes it.
- **A ready-made line for every Fire alert.** Each event carries a `summary`, such as "New fire BC K71668, 26 mi NNW of
  Cottage: out of control, 12 ha (30 acres)".
- **New fire alert blueprint.** **CWFIS fire alert** notifies your phone about new fires near a zone and fires that
  grew (and, if you like, stage changes and fires declared out), one notification per alert.
- **Notifications open the map when tapped.** Both blueprints have a new **Page to open when tapped** setting,
  `/map` by default. To get this and the clearer wording in automations you already made from the local impact alert
  blueprint, re-import it: **Settings → Automations & scenes → Blueprints → ⋮ → Re-import blueprint**.
- **A tidier Configure form.** The settings are grouped into **Alerts**, **Smoke** and **Maps and provinces**.
  Your saved settings carry over unchanged.
- **French.** Entity names, the Configure form, repairs and errors follow Home Assistant's language, and a new
  **Language of advice and alerts** setting picks the language of the sentences CWFIS writes and of the dashboard
  (automatic by default). **The French translation is AI-generated and may contain errors**; the form, the dashboard
  and the docs say so.
- **Easier to read.** Distances show whole miles or kilometres and areas whole hectares (more decimals can be picked
  in a sensor's settings), and Smoke impact and Fire threat have an icon for every level.
- **Screenshots** in the README and the docs.

### Repository

- New `texts.py` holds the sentences CWFIS writes, in both languages; `translations/fr.json` is the French
  translation. Tests check that both languages have every string with the same placeholders, and that the French is
  marked as AI-generated.
- New `dashboard.py` and `frontend/cwfis-dashboard.js` (plain JavaScript, no build step, nothing downloaded): the
  dashboard strategy and the read-only `cwfis/dashboard` websocket command it asks. Its tests run with
  `node --test tests/frontend/*.test.mjs` (no npm packages), which `scripts/check.sh` now runs; `scripts/install.sh`
  installs Debian's Node.js where it's missing (Gitea's Python image).
- New `tests/test_blueprints.py` runs both blueprints as real automations; new `test_texts.py` and
  `test_dashboard.py`.
- `requirements_test.txt` pins `habluetooth` 7.1.2 and `bleak` 3.0.2, Home Assistant 2026.10.4's own versions:
  `habluetooth` 8 (2026-12-14) dropped a function `pytest-homeassistant-custom-component` 0.13.375 patches, which
  failed every test before it started. Remove both with the next `pytest-homeassistant-custom-component`.
- The dashboard, the Configure form and the French were also tried in a running Home Assistant 2026.12.2 with made-up
  fire data. The blueprints were run as automations in the tests, not with a real phone.

## 2026.12.13

CWFIS now meets Home Assistant's integration quality scale up to its top tier, Platinum. What you'll notice:

- **Setup checks CWFIS can be reached.** Adding the integration now makes one small request (no location) first. If
  CWFIS can't be reached, the setup form says so and **Submit** tries again, instead of adding an entry that keeps
  retrying.
- **Repairs for settings that point nowhere.** When a watch zone, wind sensor or PM2.5 sensor picked on the Configure
  form no longer exists, **Settings → Repairs** says which one and how to fix it. It clears itself once fixed.
- **Map markers keep their entity IDs.** Each fire's marker now has a unique ID, so it keeps its entity ID (and any
  name you give it) across restarts while the fire burns, and is removed completely when the fire goes out.
- **Prescribed burns nearby starts disabled on new installs.** It's the least used sensor and never feeds alerts or
  Fire threat. Existing installs keep it as it is; turn it on under **Settings → Entities** if you want it.
- **Area burned is an area.** The area sensors now have Home Assistant's area device class, so you can show them in
  acres from the sensor's settings. They stay in hectares unless you change that, with US units too.
- **Fire danger lists its levels.** It's now an enum sensor (Low, Moderate, High, Very high, Extreme), so
  automations and dashboards can offer the levels to pick from. The state values are the same as before.

### Repository

- `custom_components/cwfis/quality_scale.yaml` records how each quality scale rule is met, or why it doesn't apply,
  and `manifest.json` declares `"quality_scale": "platinum"`. A test checks every rule of every tier is listed, so a
  new rule can't be missed.
- Strict typing: the whole integration is typed and passes `mypy --strict` (settings in `pyproject.toml`). The type
  check runs in `scripts/check.sh`, in its own environment with the Home Assistant release CWFIS targets
  (`requirements_typing.txt`: Home Assistant 2026.12.2 and mypy 2.4.1), because the tests' requirements still bring
  Home Assistant 2026.10.4.
- New tests for the setup check, repairs, marker registry entries, device classes and disabled-by-default sensors.

## 2026.12.12

Dependency update. Nothing changes in how CWFIS works.

### Repository

- CI moves to the latest pinned versions: `ruff` 0.17.7 (was 0.17.6), and Gitea's `python:3.14-trixie` image to
  the 2026-12-08 build with Python 3.14.11 (was 3.14.10), which brings that release's security fixes and Debian's
  latest package updates. `actions/checkout` v7.0.1, `actions/setup-python` v7.1.0, the hassfest and HACS actions
  were already the latest.
- `pytest-homeassistant-custom-component` 0.13.375 is still the latest, so the tests still run on Home Assistant
  2026.10.4 and its pinned libraries, including Pillow 12.3.0 and orjson 3.11.9, which have published advisories.
  Those libraries are only installed on the CI runner for the tests; CWFIS has no requirements of its own, and Home
  Assistant 2026.12 ships the fixed versions to users.

## 2026.11.29

Versions are now release dates. This release follows 1.4.3, and the Marketplace offers it as an update in the usual
way: any date version counts as newer than 1.x.

- **Every Fire alert after a restart is reported.** When several fires changed while Home Assistant was stopped,
  only the last of the events reached Home Assistant after the restart; automations now see each one.
- **Your location is sent rounded to about 1 km.** Home and your watch zones are rounded to two decimal places
  before they're sent to CWFIS or Open-Meteo. Distances are still measured from the exact spot, and the searches are
  widened by the rounding, so no fire near the edge of your radius is missed.
- **Diagnostics download.** **Settings → Devices & services → CWFIS → ⋮ → Download diagnostics** gives a file for
  bug reports: the settings, what the last update found and how each request to the servers went, with every
  location, distance and direction hidden.
- **Stricter requests.** A server that redirects elsewhere, answers with something other than JSON, or sends an
  oversized response now counts as a failed request (only that source's sensors go unknown). Log lines and error
  messages no longer include request addresses, which for the zone searches held a location.
- **Renaming an entity ID keeps the entity in place** (Home Assistant 2026.11), instead of removing and re-adding it.
- The message shown when CWFIS can't be reached at startup now comes from the integration's translations.

### Repository

- Versions are `YYYY.M.D`, with a fourth number from 2 for a second release on the same day (`2026.11.29.2`), and
  tags `v<version>`. The release scripts accept only that form, compare versions number by number, and no longer
  publish pre-releases; release titles are `V<version>`. Older headings below keep their `X.Y.Z (date)` form.
- The tests now run with pytest and `pytest-homeassistant-custom-component`: a real Home Assistant in the test
  process, the servers faked at the HTTP layer. Every old scenario carried over, split by platform, plus tests for
  diagnostics, the Configure form, request rules and the workflows. That package has no version for Home Assistant
  2026.11 yet, so the tests run on 2026.10.4 (see `requirements_test.txt`).
- Every workflow runs its steps with bash and calls the same scripts: `scripts/install.sh`, `scripts/check.sh` and
  `scripts/publish_github_release.sh`. Gitea's release workflow is one job. Gitea's jobs move to the
  `python:3.14-trixie` image (was bookworm), pinned by digest.
- GitHub's CI fetches the code with plain git instead of `actions/checkout`, which sends GitHub a report on pull
  requests that can't be turned off.
- `check_package.py` also checks `brand/icon@2x.png`, and that both icons are PNGs of the right size.
- New `SECURITY.md`; the README, CONTRIBUTING.md, the Code of Conduct (now the Contributor Covenant 2.1) and the
  Privacy and Development pages follow the project's standard layout.

## 1.4.3 (2026-11-25)

Telemetry audit. Nothing changes in how CWFIS works: the integration itself never had analytics or tracking, and still
only contacts the servers listed in [Privacy](docs/Privacy.md).

### Repository

- Every CI workflow now sets `GH_TELEMETRY=false` and `DO_NOT_TRACK=1`. Since v2.91.0 the GitHub CLI (`gh`, used by
  GitHub's release workflow) sends usage telemetry unless told not to; this turns it off, along with any other tool
  that honours `DO_NOT_TRACK`. A new check in `tests/test_release.py` fails if a workflow leaves either out.

## 1.4.2 (2026-11-25)

Dependency update. Nothing changes in how CWFIS works; it still has no Python requirements of its own.

### Repository

- CI moves to the latest pinned versions: `actions/checkout` v7.0.1 (was v5.1.0), `actions/setup-python` v7.1.0
  (was v6.3.0), the latest `hassfest` from Home Assistant's actions, and a fresh `python:3.14-bookworm` image digest
  (Python 3.14.10) for the Gitea jobs. `ruff` 0.17.6 and the HACS action were already the latest.

## 1.4.1 (2026-11-22)

Hardening from a security review. Nothing changes in how CWFIS looks or what its entities are called.

- **Bad data from a server no longer takes everything down.** A malformed fire record, a value of the wrong type,
  NaN, infinity or an impossible number is now skipped or treated as missing, instead of failing the whole update and
  making every entity unavailable. Fire sizes, PM2.5 values, coordinates, fire danger codes and dates are all checked
  against believable ranges, so Smoke impact and Fire threat can't show nonsense.
- **Each optional source fails on its own.** A malformed hotspot, perimeter, fire danger or smoke forecast response
  now leaves only its own sensors unknown. **Reported today** is now optional too: if its query fails, only it shows
  unknown.
- **Fire alerts survive a restart.** What Fire alert last saw is saved, so changes made while Home Assistant was
  stopped are still announced, and the "Fire grew" baseline keeps adding up. After more than 12 hours off it starts
  afresh rather than sending a burst of old news. The saved file is removed with the integration.
- **Map images** accept only a real PNG of at most 10 MB, and the log shows only the map server's own error message,
  short and as plain text, never the raw response.
- Very deep or very large fire perimeters are capped, so an oversized response can't tie up Home Assistant.
- A sensor of yours (wind, PM2.5) that reports `nan` or `inf` now counts as unavailable.

### Repository

- Every GitHub action is pinned to a commit SHA, the Gitea job image to a digest, and `ruff` to a version and hashes
  (`requirements-ci.txt`), so an upstream change can't slip into a run that publishes a release.
- GitHub's release workflow grants write access only to the publishing job, and checkouts no longer keep the token.
- The release scripts and Gitea's release workflow refuse anything but a plain version tag (`v1.2.3`,
  `v1.3.0-beta`).
- New test scenarios for hostile server data, malformed optional responses, map downloads, and the saved alert
  baseline (restart, long time off, unreadable file).

## 1.4.0 (2026-11-21)

- **What it means for you.** Two new sensors for Home and every watch zone turn the fire and smoke data into a
  level you can act on, each with plain-language advice:
  - **Smoke impact**: how smoky the air is now or will be over the next 24 hours, on the US Air Quality Index or
    Canada's AQHI. It uses your own PM2.5 sensor for Home when you have one.
  - **Fire threat**: None, Watch, Warning or Danger, from how close fires, perimeters and hotspots are, whether a
    fire is under control, and the local fire danger.
- New settings: **Air quality scale** (automatic from Home Assistant's country, US AQI or Canada's AQHI) and the
  **danger** and **warning distances** for Fire threat.
- The smoke forecast now covers every watch zone, not just Home.
- A **Local impact** dashboard card and a **CWFIS local impact alert** blueprint that notifies your phone when smoke
  or fire threat gets worse, and can run your own actions such as turning on an air purifier. See
  [Dashboards and Automations](docs/Dashboards-and-Automations.md#local-impact).

## 1.3.0 (2026-11-15)

- **Needs Home Assistant 2026.11 or newer.** CWFIS now follows the latest Home Assistant release only, and the
  Marketplace won't offer this version to older ones. Nothing changes in how it works, and entity IDs and history are
  kept.
- Entity names and icons now come from the integration's translations, the way Home Assistant expects, so names
  follow Home Assistant's naming of devices and entities. The English names are unchanged.
- The Configure form's lists (Fires on map, Map images) are translated the same way.
- Built for Home Assistant 2026.11: `probatio` for the settings form, Python 3.14, typed setup throughout, and the
  map images download through the same connection as the rest of the data.

### Repository

- Every check and release runs on Python 3.14, the version Home Assistant 2026.11 runs on.
- The tests also check that every entity's name and icon resolve, and that the names never change.
- Gitea is the main copy: its runner checks every push and publishes releases (`.gitea/workflows/`), with nothing
  downloaded from GitHub, so it keeps working when GitHub can't be reached. Gitea push-mirrors to GitHub, and every
  push from it publishes on GitHub the releases GitHub doesn't have yet, with the same files and notes, where the
  Marketplace installs from.
- The release helpers live in `scripts/` and are used by both: the version check and notes, building the zip, and
  publishing on Gitea. Every release's notes now start with how to install it.
- The release's zip is now always `cwfis.zip` (it had the version in its name), so
  `.../releases/latest/download/cwfis.zip` always gets the newest. Each zip is checked before it's published.

## 1.2.0 (2026-11-04)

- Moved to its own repository, [HA-Marketplace-CWFIS](https://github.com/soullink9/HA-Marketplace-CWFIS), so it can be installed and updated
  from the Home Assistant Marketplace (Home Assistant 2026.11 and newer). Installing by hand works as before.
- Lists its categories, so it shows up in the right place when browsing the Marketplace. No other changes to how
  the integration works.

## 1.1.1 (2026-11-02)

- No changes to the integration.

## 1.1.0 (2026-11-01)

- No changes to the integration.

## 1.0.2 (2026-11-01)

- No changes to the integration.
- The simulation test now runs from a random Home location on every run.

## 1.0.0 (2026-11-01)

Initial release.

- National summary sensors: reported today, active, out, total fires and area burned this season.
- Same-date-last-year comparison sensors for fires and area burned.
- Per-province (agency) breakdown in attributes, plus optional dedicated province sensors.
- Proximity sensors for Home and any extra watch zones: nearest active fire, fires nearby, nearest fire perimeter, satellite hotspots (24 h), prescribed burns and fire danger.
- Binary sensors: Fire within alert radius (per zone), Fire upwind (with a wind sensor) and Wildfire smoke (with a PM2.5 sensor).
- Fire alert event entity: new fire nearby, stage changed, fire grew, fire out.
- 24/48-hour PM2.5 smoke forecast for Home (Open-Meteo / ECMWF CAMS).
- Map markers for active fires (all, nearby only, or none) and optional Canada-wide map images (fire danger today and tomorrow, smoke, hotspots).
- UI-only setup and options. No YAML, API keys or extra packages.
- Built-in integration icon (Home Assistant 2026.3+).
- Offline simulation test suite (`tests/simulate.py`).
