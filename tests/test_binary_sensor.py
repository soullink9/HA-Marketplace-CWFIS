"""The binary sensors: Fire within alert radius, Fire upwind and Wildfire smoke."""

from datetime import UTC, datetime

from fakes import fire, near, set_up, states

DAY = datetime(2026, 10, 12, 15, tzinfo=UTC)
FAR = near(-8, 0)  # ~890 km south of Home: outside the 600 km alert radius, inside the 1500 km smoke radius


async def test_fire_within_alert_radius(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1"), fire("2026_QC_2", lat=FAR[0], lon=FAR[1])], "last_year": []}
    entry = await set_up(hass)
    assert states(hass, entry, "fire_nearby", "zone.cottage_fire_nearby") == {
        "fire_nearby": "on",
        "zone.cottage_fire_nearby": "on",
    }


async def test_no_fire_within_alert_radius(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_2", lat=FAR[0], lon=FAR[1])], "last_year": []}
    entry = await set_up(hass)
    assert states(hass, entry, "fire_nearby") == {"fire_nearby": "off"}


async def test_fire_upwind_and_wildfire_smoke_follow_the_wind_and_pm25_sensors(hass, servers, freezer):
    """They re-evaluate as soon as a watched sensor changes, without waiting for the next update."""
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}  # ~555 km north of Home
    entry = await set_up(hass)
    # Wind from the north-west (315°) misses a fire due north by more than 45°; PM2.5 unavailable.
    assert states(hass, entry, "fire_upwind", "wildfire_smoke") == {"fire_upwind": "off", "wildfire_smoke": "unknown"}

    hass.states.async_set("sensor.wind", "0")  # from the north, where the fire is
    hass.states.async_set("sensor.pm25", "50")  # above the 35 µg/m³ threshold
    await hass.async_block_till_done()
    assert states(hass, entry, "fire_upwind", "wildfire_smoke") == {"fire_upwind": "on", "wildfire_smoke": "on"}

    hass.states.async_set("sensor.pm25", "20")
    await hass.async_block_till_done()
    assert states(hass, entry, "wildfire_smoke") == {"wildfire_smoke": "off"}

    hass.states.async_set("sensor.wind", "nan")  # a broken sensor counts as unavailable
    await hass.async_block_till_done()
    assert states(hass, entry, "fire_upwind") == {"fire_upwind": "unknown"}
