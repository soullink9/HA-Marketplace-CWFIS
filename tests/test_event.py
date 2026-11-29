"""The Fire alert event entity: new fires, stage changes, growth and fires going out, also across restarts."""

from datetime import UTC, datetime, timedelta

from custom_components.cwfis.const import ALERT_BASELINE_MAX_AGE, ALERT_STORAGE_KEY
from fakes import ENTRY_ID, fire, near, record_alerts, restart, set_up, update

DAY = datetime(2026, 10, 12, 15, tzinfo=UTC)
BEFORE = {"fires": [fire("2026_QC_1", "OC", 50), fire("2026_QC_2", "UC", 5)], "last_year": []}
AFTER = {
    "fires": [
        fire("2026_QC_1", "BH", 80),
        fire("2026_QC_2", "EX", 5),
        fire("2026_QC_8", lat=near(3.98, 0.11)[0], lon=near(3.98, 0.11)[1]),
    ],
    "last_year": [],
}
# Each alert fires once per zone the fire is in (Home and Cottage both cover these fires).
EVERY_ALERT = sorted(
    [("new_fire_nearby", "2026_QC_8")] * 2
    + [("stage_changed", "2026_QC_1")] * 2
    + [("fire_grew", "2026_QC_1")] * 2
    + [("fire_out", "2026_QC_2")] * 2
)


async def test_alerts_new_fire_stage_change_growth_and_fire_out(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = BEFORE
    entry = await set_up(hass)
    alerts = record_alerts(hass)
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), AFTER)
    assert sorted(alerts) == EVERY_ALERT


async def test_no_alerts_for_fires_already_there_at_first_start(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = BEFORE
    alerts = record_alerts(hass)
    await set_up(hass)
    assert alerts == []


async def test_what_changed_while_stopped_is_still_reported_after_a_restart(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = BEFORE
    entry = await set_up(hass)
    alerts = record_alerts(hass)
    await restart(hass, entry, servers, freezer, DAY + timedelta(hours=1), AFTER)
    assert sorted(alerts) == EVERY_ALERT


async def test_slow_growth_keeps_adding_up_from_the_last_alerts_size(hass, servers, freezer):
    slow = {"fires": [fire("2026_QC_1", "OC", 100)], "last_year": []}
    freezer.move_to(DAY)
    servers.data = slow
    entry = await set_up(hass)
    alerts = record_alerts(hass)
    await update(
        hass, entry, servers, freezer, DAY + timedelta(minutes=30), {**slow, "fires": [fire("2026_QC_1", "OC", 115)]}
    )
    assert alerts == []  # 15 % isn't enough
    await restart(
        hass, entry, servers, freezer, DAY + timedelta(hours=1), {**slow, "fires": [fire("2026_QC_1", "OC", 130)]}
    )
    assert alerts == [("fire_grew", "2026_QC_1")] * 2  # 100 -> 130 ha is 30 %, though no step was 25 %


async def test_after_a_long_time_off_it_starts_afresh(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = BEFORE
    entry = await set_up(hass)
    alerts = record_alerts(hass)
    await restart(hass, entry, servers, freezer, DAY + ALERT_BASELINE_MAX_AGE + timedelta(hours=1), AFTER)
    assert alerts == []  # rather than a burst of old news


def saved(data, version=1):
    """A saved baseline as Home Assistant's .storage file holds it."""
    key = ALERT_STORAGE_KEY.format(entry_id=ENTRY_ID)
    return key, {"version": version, "minor_version": 1, "key": key, "data": data}


JUNK = {
    "saved": (DAY - timedelta(minutes=5)).isoformat(),
    "fires": [
        "x",
        {"zone_id": "home", "zone": "Home", "fire": {"national_fire_id": "2026_QC_1"}},  # no distance/bearing
        {"zone_id": None, "fire": fire("2026_QC_1", distance=1, bearing=1)},
        {"zone_id": "home", "zone": "Home", "fire": fire("2026_QC_1", distance=float("nan"), bearing=1)},
        {"zone_id": "home", "zone": ["x"], "fire": fire("2026_QC_9", distance=5.0, bearing=90)},
    ],
}


async def test_unreadable_saved_entries_are_skipped_one_by_one(hass, servers, freezer, hass_storage):
    key, stored = saved(JUNK)
    hass_storage[key] = stored
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    alerts = record_alerts(hass)
    await set_up(hass)
    # Only QC_9's entry holds up, so QC_1 is new to the baseline, and QC_9 has gone out.
    assert sorted(alerts) == sorted([("new_fire_nearby", "2026_QC_1")] * 2 + [("fire_out", "2026_QC_9")])


async def test_a_saved_file_that_isnt_a_baseline_is_ignored(hass, servers, freezer, hass_storage):
    key, stored = saved(["x"])
    hass_storage[key] = stored
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    alerts = record_alerts(hass)
    await set_up(hass)
    assert alerts == []


async def test_an_older_saved_layout_starts_afresh(hass, servers, freezer, hass_storage, caplog):
    key, stored = saved(JUNK, version=0)
    hass_storage[key] = stored
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    alerts = record_alerts(hass)
    await set_up(hass)
    assert alerts == []
    assert "Couldn't read the saved fire alert baseline" in caplog.text
