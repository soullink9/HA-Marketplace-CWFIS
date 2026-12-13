"""Setting up, retrying, unloading and removing the integration, and the entities it creates."""

from datetime import UTC, datetime
import json
from pathlib import Path

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er

from custom_components.cwfis.const import ALERT_STORAGE_KEY
from fakes import ENTRY_ID, fire, set_up

DAY = datetime(2026, 10, 12, 15, tzinfo=UTC)
INTEGRATION = Path(__file__).resolve().parents[1] / "custom_components" / "cwfis"
ICONS = json.loads((INTEGRATION / "icons.json").read_text(encoding="utf-8"))

# Unique IDs (without the entry ID) must never change between versions, or users' entities and history break.
EXPECTED_UNIQUE_IDS = sorted(
    ["reported_today", "active", "out", "total", "area", "fires_vs_last_year", "area_vs_last_year", "smoke_forecast"]
    + [f"{p}_{k}" for p in ("qc", "on") for k in ("active", "area")]
    + [
        f"{z}{k}"
        for z in ("", "zone.cottage_")
        for k in (
            "nearest",
            "nearby",
            "perimeter",
            "hotspots",
            "prescribed",
            "danger",
            "fire_nearby",
            "smoke_impact",
            "fire_threat",
        )
    ]
    + ["fire_upwind", "wildfire_smoke", "fire_alert", "map_fire_danger", "map_fire_danger_tomorrow"]
    + ["fire_2026_QC_1"]  # the map marker for the one active fire
)
# Less used sensors that start disabled on a new install.
DISABLED_BY_DEFAULT = {"prescribed", "zone.cottage_prescribed"}

# Entity names, by unique ID without the entry ID. A new install's entity IDs come from them, so they stay the same
# from version to version too. They come from translations/en.json, with icons from icons.json (see entity.py).
EXPECTED_NAMES = {
    "active": "Active fires",
    "area": "Area burned",
    "area_vs_last_year": "Area burned vs last year",
    "danger": "Fire danger",
    "fire_alert": "Fire alert",
    "fire_threat": "Fire threat",
    "fire_nearby": "Fire within alert radius",
    "fire_upwind": "Fire upwind",
    "fires_vs_last_year": "Fires vs last year",
    "fire_2026_QC_1": "QC 1",
    "hotspots": "Hotspots nearby (24h)",
    "map_fire_danger": "Fire danger map",
    "map_fire_danger_tomorrow": "Fire danger forecast map (tomorrow)",
    "nearby": "Active fires nearby",
    "nearest": "Nearest active fire",
    "on_active": "Active fires (Ontario)",
    "on_area": "Area burned (Ontario)",
    "out": "Out fires",
    "perimeter": "Nearest fire perimeter",
    "prescribed": "Prescribed burns nearby",
    "qc_active": "Active fires (Quebec)",
    "qc_area": "Area burned (Quebec)",
    "reported_today": "Reported today",
    "smoke_impact": "Smoke impact",
    "smoke_forecast": "Smoke forecast PM2.5 (24h max)",
    "total": "Total fires",
    "wildfire_smoke": "Wildfire smoke",
    "zone.cottage_danger": "Fire danger (Cottage)",
    "zone.cottage_fire_nearby": "Fire within alert radius (Cottage)",
    "zone.cottage_fire_threat": "Fire threat (Cottage)",
    "zone.cottage_smoke_impact": "Smoke impact (Cottage)",
    "zone.cottage_hotspots": "Hotspots nearby (24h) (Cottage)",
    "zone.cottage_nearby": "Active fires nearby (Cottage)",
    "zone.cottage_nearest": "Nearest active fire (Cottage)",
    "zone.cottage_perimeter": "Nearest fire perimeter (Cottage)",
    "zone.cottage_prescribed": "Prescribed burns nearby (Cottage)",
}


async def test_setup_creates_every_entity_with_its_id_name_and_icon(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    entry = await set_up(hass, enable_all=False)
    assert entry.state is ConfigEntryState.LOADED

    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, entry.entry_id)
    assert sorted(e.unique_id.removeprefix(f"{ENTRY_ID}_") for e in entities) == EXPECTED_UNIQUE_IDS
    for entity in entities:
        key = entity.unique_id.removeprefix(f"{ENTRY_ID}_")
        assert "default" in ICONS["entity"][entity.domain][entity.translation_key], f"{key} has no icon"
        if key in DISABLED_BY_DEFAULT:
            assert entity.disabled_by is er.RegistryEntryDisabler.INTEGRATION
            assert entity.original_name == EXPECTED_NAMES[key]
            continue
        assert entity.disabled_by is None
        state = hass.states.get(entity.entity_id)
        assert state is not None, f"{entity.entity_id} has no state"
        assert state.attributes["friendly_name"] == f"CWFIS {EXPECTED_NAMES[key]}"
    # One map marker for the one active fire, named after it.
    assert hass.states.async_entity_ids("geo_location") == ["geo_location.cwfis_qc_1"]


async def test_main_server_down_retries_later(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [], "down": {"main"}}
    entry = await set_up(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    # The reason comes from translations/en.json, and carries no address or location.
    assert entry.reason == "Couldn't get the reported fires from CWFIS (ClientError). Home Assistant will try again"


async def test_main_response_not_a_feature_collection_retries_later(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [], "raw": {"public:cwfif_national_reportedfires": {"features": "oops"}}}
    entry = await set_up(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload_removes_every_entity(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    entry = await set_up(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert all(state.state == "unavailable" for state in hass.states.async_all() if "cwfis" in state.entity_id)


async def test_removing_the_integration_deletes_its_saved_baseline(hass, servers, freezer, hass_storage):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    key = ALERT_STORAGE_KEY.format(entry_id=ENTRY_ID)
    hass_storage[key] = {"version": 1, "minor_version": 1, "key": key, "data": {"saved": DAY.isoformat()}}
    entry = await set_up(hass)
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage
