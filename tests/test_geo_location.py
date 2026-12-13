"""Map markers: one per active fire, added and removed as fires start and go out."""

from datetime import UTC, datetime, timedelta

from homeassistant.helpers import entity_registry as er

from fakes import fire, near, restart, set_up, update

DAY = datetime(2026, 10, 12, 15, tzinfo=UTC)
FAR = near(-8, 0)  # outside the 600 km alert radius of Home and the Cottage


def markers(hass):
    """The marker entity IDs, sorted."""
    return sorted(hass.states.async_entity_ids("geo_location"))


async def test_a_marker_for_every_active_fire_from_home(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {
        "fires": [fire("2026_QC_1"), fire("2026_ON_2", agency="ON", lat=FAR[0], lon=FAR[1]), fire("2026_QC_3", "EX")],
        "last_year": [],
    }
    await set_up(hass)
    assert markers(hass) == ["geo_location.cwfis_on_2", "geo_location.cwfis_qc_1"]
    marker = hass.states.get("geo_location.cwfis_qc_1")
    assert marker.attributes["source"] == "cwfis"
    assert marker.attributes["unit_of_measurement"] == "km"
    assert 540 < float(marker.state) < 570  # ~555 km from Home


async def test_markers_follow_the_fires(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    entry = await set_up(hass)
    later = {"fires": [fire("2026_QC_1", "EX"), fire("2026_QC_4")], "last_year": []}
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), later)
    assert markers(hass) == ["geo_location.cwfis_qc_4"]


async def test_only_nearby_fires_get_a_marker_when_asked(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {
        "fires": [fire("2026_QC_1"), fire("2026_ON_2", agency="ON", lat=FAR[0], lon=FAR[1])],
        "last_year": [],
    }
    await set_up(hass, {"map_fires": "nearby"})
    assert markers(hass) == ["geo_location.cwfis_qc_1"]


async def test_no_markers_when_turned_off(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    await set_up(hass, {"map_fires": "none"})
    assert markers(hass) == []


def registered_markers(hass, entry):
    """The marker unique IDs (without the entry ID) in the entity registry."""
    registry = er.async_get(hass)
    return sorted(
        e.unique_id.removeprefix(f"{entry.entry_id}_")
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        if e.domain == "geo_location"
    )


async def test_markers_are_registered_and_leave_the_registry_with_their_fire(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    entry = await set_up(hass)
    assert registered_markers(hass, entry) == ["fire_2026_QC_1"]
    marker = hass.states.get("geo_location.cwfis_qc_1")
    assert marker.attributes["friendly_name"] == "CWFIS QC 1"
    assert er.async_get(hass).async_get("geo_location.cwfis_qc_1").translation_key == "fire_marker"

    later = {"fires": [fire("2026_QC_1", "EX")], "last_year": []}
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), later)
    assert markers(hass) == []
    assert registered_markers(hass, entry) == []


async def test_a_marker_keeps_its_entity_id_across_a_restart(hass, servers, freezer):
    freezer.move_to(DAY)
    data = {"fires": [fire("2026_QC_1")], "last_year": []}
    servers.data = data
    entry = await set_up(hass)
    er.async_get(hass).async_update_entity("geo_location.cwfis_qc_1", new_entity_id="geo_location.my_fire")
    await hass.async_block_till_done()
    await restart(hass, entry, servers, freezer, DAY + timedelta(hours=1), data)
    assert markers(hass) == ["geo_location.my_fire"]


async def test_markers_for_fires_that_went_out_during_a_restart_are_cleared(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1"), fire("2026_QC_2")], "last_year": []}
    entry = await set_up(hass)
    later = {"fires": [fire("2026_QC_2")], "last_year": []}
    await restart(hass, entry, servers, freezer, DAY + timedelta(hours=1), later)
    assert registered_markers(hass, entry) == ["fire_2026_QC_2"]
    assert markers(hass) == ["geo_location.cwfis_qc_2"]


async def test_turning_markers_off_clears_them_from_the_registry(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    entry = await set_up(hass)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "map_fires": "none"})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert registered_markers(hass, entry) == []
    assert markers(hass) == []
