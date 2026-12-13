"""Repairs: a watch zone or sensor named on the Configure form that no longer exists."""

from datetime import UTC, datetime, timedelta

from homeassistant.core import CoreState
from homeassistant.helpers import issue_registry as ir

from custom_components.cwfis.const import DOMAIN
from fakes import FIRE_LAT, FIRE_LON, fire, set_up, update

DAY = datetime(2026, 10, 12, 15, tzinfo=UTC)
DATA = {"fires": [fire("2026_QC_1")], "last_year": []}


def issues(hass):
    """{issue ID: translation key} for every repair CWFIS has raised."""
    return {
        issue_id: issue.translation_key
        for (domain, issue_id), issue in ir.async_get(hass).issues.items()
        if domain == DOMAIN
    }


async def test_nothing_to_repair_when_every_setting_exists(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = DATA
    await set_up(hass)
    assert issues(hass) == {}


async def test_a_missing_zone_and_sensors_each_get_a_repair(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = DATA
    hass.states.async_remove("zone.cottage")
    hass.states.async_remove("sensor.wind")
    hass.states.async_remove("sensor.pm25")
    await set_up(hass)
    assert issues(hass) == {
        "missing_entity_zone.cottage": "missing_zones",
        "missing_entity_sensor.wind": "missing_wind_entity",
        "missing_entity_sensor.pm25": "missing_pm25_entity",
    }
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "missing_entity_sensor.wind")
    assert issue.translation_placeholders == {"entity_id": "sensor.wind"}
    assert issue.severity is ir.IssueSeverity.WARNING
    assert not issue.is_fixable


async def test_an_unavailable_sensor_isnt_missing(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = DATA
    hass.states.async_set("sensor.wind", "unavailable")
    await set_up(hass)
    assert issues(hass) == {}


async def test_the_repair_goes_away_once_the_zone_is_back(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = DATA
    hass.states.async_remove("zone.cottage")
    entry = await set_up(hass)
    assert list(issues(hass)) == ["missing_entity_zone.cottage"]

    hass.states.async_set(
        "zone.cottage", "0", {"latitude": FIRE_LAT, "longitude": FIRE_LON, "friendly_name": "Cottage"}
    )
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), DATA)
    assert issues(hass) == {}


async def test_the_repair_goes_away_once_the_setting_is_cleared(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = DATA
    hass.states.async_remove("sensor.pm25")
    entry = await set_up(hass)
    assert list(issues(hass)) == ["missing_entity_sensor.pm25"]

    options = {key: value for key, value in entry.options.items() if key != "pm25_entity"}
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert issues(hass) == {}


async def test_nothing_is_reported_missing_while_home_assistant_starts(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = DATA
    hass.states.async_remove("sensor.wind")
    hass.set_state(CoreState.starting)
    await set_up(hass)
    assert issues(hass) == {}

    # Once everything has started, the sensor really is missing.
    await hass.async_start()
    await hass.async_block_till_done()
    assert list(issues(hass)) == ["missing_entity_sensor.wind"]


async def test_removing_the_integration_removes_its_repairs(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = DATA
    hass.states.async_remove("sensor.wind")
    entry = await set_up(hass)
    assert issues(hass)
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert issues(hass) == {}
