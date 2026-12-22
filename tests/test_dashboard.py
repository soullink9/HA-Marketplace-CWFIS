"""The ready-made dashboard: what the integration tells the browser, and the browser script being offered."""

from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.cwfis import dashboard
from fakes import ENTRY_ID, fire, set_up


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
    assert layout["maps"] == ["image.cwfis_smoke_map"]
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
    assert loaded == [f"/cwfis_frontend/cwfis-dashboard.js?v={version.split('"')[0]}"]
