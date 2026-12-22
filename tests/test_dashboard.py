"""The ready-made dashboard: what the integration tells the browser, and the browser script being offered."""

from datetime import timedelta

from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.cwfis import dashboard
from fakes import ENTRY_ID, fire, forecast, set_up

YEAR = dt_util.now().year


async def ask(hass, hass_ws_client):
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "cwfis/dashboard"})
    reply = await client.receive_json()
    assert reply["success"]
    return reply["result"]


async def test_the_layout_names_the_entities_to_show(hass, servers, hass_ws_client):
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    await set_up(hass, {"map_images": ["smoke"], "provinces": ["QC"]}, enable_all=False)
    er.async_get(hass).async_update_entity("sensor.cwfis_fire_danger_cottage", hidden_by=er.RegistryEntryHider.USER)
    layout = await ask(hass, hass_ws_client)

    home, cottage = layout["zones"]
    assert home["zone"] == "zone.home" and home["name"] == hass.config.location_name
    assert home["entities"]["fire_threat"] == "sensor.cwfis_fire_threat"
    assert "prescribed" not in home["entities"]  # disabled by default
    assert cottage == {
        "name": "Cottage",
        "zone": "zone.cottage",
        "entities": {
            "fire_threat": "sensor.cwfis_fire_threat_cottage",
            "smoke_impact": "sensor.cwfis_smoke_impact_cottage",
            "nearest": "sensor.cwfis_nearest_active_fire_cottage",
            "nearby": "sensor.cwfis_active_fires_nearby_cottage",
            "perimeter": "sensor.cwfis_nearest_fire_perimeter_cottage",
            "hotspots": "sensor.cwfis_hotspots_nearby_24h_cottage",
            # Fire danger is hidden, so the dashboard leaves it out.
        },
    }
    assert layout["national"]["fire_alert"] == "event.cwfis_fire_alert"
    assert layout["national"]["fire_upwind"] == "binary_sensor.cwfis_fire_upwind"
    assert layout["provinces"] == [
        {
            "name": "Quebec",
            "entities": {"active": "sensor.cwfis_active_fires_quebec", "area": "sensor.cwfis_area_burned_quebec"},
        }
    ]
    assert layout["maps"] == {"smoke": "image.cwfis_smoke_map"}
    assert layout["pm25"] == "sensor.pm25"
    assert (layout["language"], layout["miles"], layout["markers"]) == ("auto", False, True)


async def test_renamed_entities_are_found_by_their_unique_id(hass, servers, hass_ws_client):
    servers.data = {"fires": [], "last_year": []}
    await set_up(hass, {"zones": [], "map_fires": "none"})
    er.async_get(hass).async_update_entity("sensor.cwfis_fire_threat", new_entity_id="sensor.my_fire_threat")
    layout = await ask(hass, hass_ws_client)
    assert layout["zones"][0]["entities"]["fire_threat"] == "sensor.my_fire_threat"
    assert layout["markers"] is False


async def test_the_layout_is_null_until_cwfis_is_set_up(hass, servers, hass_ws_client):
    assert await async_setup_component(hass, "cwfis", {})
    assert await ask(hass, hass_ws_client) is None
    servers.data = {"fires": [], "last_year": [], "down": {"main"}}
    await set_up(hass)  # can't reach CWFIS, so it isn't loaded
    assert await ask(hass, hass_ws_client) is None
    assert hass.config_entries.async_get_entry(ENTRY_ID).state.recoverable


async def test_with_the_frontend_the_script_is_served_and_loaded_on_every_page(hass, monkeypatch):
    """The frontend itself isn't installed for the tests, so stand-ins record what CWFIS asks of it."""
    served, loaded = [], []

    class Http:
        async def async_register_static_paths(self, paths):
            served.extend(paths)

    hass.config.components.add("frontend")
    monkeypatch.setattr(hass, "http", Http(), raising=False)
    monkeypatch.setattr(dashboard.frontend, "add_extra_js_url", lambda hass, url: loaded.append(url))
    await dashboard.async_setup_dashboard(hass)
    assert [(path.url_path, path.path.endswith("frontend")) for path in served] == [("/cwfis_frontend", True)]
    version = (dashboard.Path(dashboard.__file__).parent / "manifest.json").read_text().split('"version": "')[1]
    version = version.split('"')[0]
    assert loaded == [f"/cwfis_frontend/{script}.js?v={version}" for script in ("cwfis-dashboard", "cwfis-card")]
    assert all((dashboard.Path(served[0].path) / script).is_file() for script in dashboard.SCRIPTS)


async def subscribe(hass, hass_ws_client):
    """Subscribe to the dashboard's data; returns the client, and what it was sent at once."""
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "cwfis/dashboard/data"})
    assert (await client.receive_json())["success"]
    return client, (await client.receive_json())["event"]


async def test_the_data_holds_what_the_card_draws(hass, servers, hass_ws_client):
    start = dt_util.utcnow().replace(minute=0, second=0, microsecond=0) - timedelta(hours=3)
    servers.data = {
        "fires": [
            fire("2026_QC_1", size=50, year=YEAR),
            fire("2026_QC_2", stage="BH", size=900, year=YEAR, _new=True),
            fire("2026_ON_3", stage="EX", size=5000, agency="ON", year=YEAR),
            fire("2026_ON_4", stage="EX", size=None, agency="ON", lat=None, lon=None, year=YEAR),
        ],
        "last_year": [fire("2025_QC_1", size=10)],
        "meteo": forecast(start, [5.0] * 10 + [80.0] + [5.0] * 60),
    }
    await set_up(hass, {"air_quality_scale": "us_aqi"})
    _, data = await subscribe(hass, hass_ws_client)

    assert data["season"] == {"active": 2, "reported_today": 1, "out": 2, "total": 4, "area": 5950}
    assert data["stages"] == {"out_of_control": 1, "being_held": 1, "under_control": 0}
    assert data["last_year"] == {"total": 1, "area": 10}
    numbers = {"active": 2, "out_of_control": 1, "reported_today": 1, "total": 2, "area": 950}
    assert data["provinces"][1] == {"name": "Quebec", **numbers}

    # Every list is largest first, except a zone's, which is nearest first.
    assert [row["fire"] for row in data["largest"]] == ["ON 3", "QC 2", "QC 1", "ON 4"]
    assert [row["fire"] for row in data["largest_active"]] == ["QC 2", "QC 1"]
    assert [row["fire"] for row in data["new_today"]] == ["QC 2"]
    out, unplaced = data["largest"][0], data["largest"][3]
    assert (out["stage"], out["entity"]) == ("EX", None) and 540 < out["distance"] < 570  # measured from Home
    assert (unplaced["distance"], unplaced["direction"], unplaced["size"]) == (None, None, None)

    home = data["zones"]["zone.home"]
    assert (home["count"], home["area"], len(home["fires"])) == (2, 950, 2)
    assert set(data["zones"]) == {"zone.home", "zone.cottage"}
    # The forecast runs from the current hour to 48 hours ahead, each hour with its level.
    assert 48 <= len(home["smoke"]) <= 49
    worst = max(home["smoke"], key=lambda hour: hour["pm25"])
    assert (worst["pm25"], worst["level"], worst["severity"]) == (80.0, "unhealthy", 3)


async def test_the_data_does_not_depend_on_which_sensors_are_enabled(hass, servers, hass_ws_client):
    """With every sensor disabled or hidden the layout is empty, which used to leave the Canada tab blank."""
    servers.data = {"fires": [fire("2026_QC_1", year=YEAR)], "last_year": None, "down": {"known", "meteo"}}
    entry = await set_up(hass)
    registry = er.async_get(hass)
    for registered in er.async_entries_for_config_entry(registry, entry.entry_id):
        registry.async_update_entity(registered.entity_id, hidden_by=er.RegistryEntryHider.USER)
    assert (await ask(hass, hass_ws_client))["national"] == {}
    _, data = await subscribe(hass, hass_ws_client)
    assert data["season"]["active"] == 1 and data["provinces"][0]["name"] == "Quebec"
    # What couldn't be fetched is unknown, not zero.
    assert data["last_year"] is None and data["new_today"] is None and data["provinces"][0]["reported_today"] is None
    assert data["zones"]["zone.home"]["smoke"] == []


async def test_the_data_is_sent_again_after_an_update_and_a_reload(hass, servers, hass_ws_client):
    assert await async_setup_component(hass, "cwfis", {})
    client, data = await subscribe(hass, hass_ws_client)
    assert data is None  # not set up yet
    servers.data = {"fires": [], "last_year": []}
    entry = await set_up(hass)
    assert (await client.receive_json())["event"]["season"]["active"] == 0

    servers.data["fires"] = [fire("2026_QC_1", year=YEAR)]
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert (await client.receive_json())["event"]["season"]["active"] == 1

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert (await client.receive_json())["event"] is None
    data = (await client.receive_json())["event"]
    assert data["season"]["active"] == 1

    # A dashboard that's closed stops listening.
    await client.send_json_auto_id({"type": "unsubscribe_events", "subscription": 1})
    assert (await client.receive_json())["success"]


async def test_a_fire_in_the_list_names_its_map_marker(hass, servers, hass_ws_client):
    servers.data = {"fires": [fire("2026_QC_1", year=YEAR)], "last_year": []}
    await set_up(hass)
    _, data = await subscribe(hass, hass_ws_client)
    assert hass.states.get(data["zones"]["zone.home"]["fires"][0]["entity"]).domain == "geo_location"


async def test_sensors_no_longer_configured_are_left_out(hass, servers, hass_ws_client):
    servers.data = {"fires": [], "last_year": []}
    entry = await set_up(hass)
    assert "fire_upwind" in (await ask(hass, hass_ws_client))["national"]
    hass.config_entries.async_update_entry(entry, options={**entry.options, "wind_entity": None})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    national = (await ask(hass, hass_ws_client))["national"]
    assert "fire_upwind" not in national and "wildfire_smoke" in national
