"""Map markers: one per active fire, added and removed as fires start and go out."""

from datetime import UTC, datetime, timedelta

from fakes import fire, near, set_up, update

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
