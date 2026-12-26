"""The blueprints, run as real automations: what they notify about, what the message says, and what a tap opens."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from homeassistant.setup import async_setup_component
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from homeassistant.util.yaml import load_yaml_dict, substitute
import pytest
from pytest_homeassistant_custom_component.common import async_capture_events

from fakes import FIRE_ALERT, fire, forecast, near, set_up, update

BLUEPRINTS = Path(__file__).resolve().parents[1] / "blueprints" / "automation" / "cwfis"
DAY = datetime(2026, 10, 12, 15, tzinfo=UTC)
QUIET = {"fires": [], "last_year": [], "meteo": forecast(DAY, [5] * 48)}
CLOSE = near(0.09, 0)  # 10 km north of Home, inside the danger distance


async def automation(hass, name, **inputs):
    """Set the blueprint up as an automation; returns the notifications it sends, as they come.

    The phone's notify action needs a registered phone, so an event with the same title, message and data stands in.
    """
    config = load_yaml_dict(str(BLUEPRINTS / f"{name}.yaml"))
    declared = config.pop("blueprint")["input"]
    defaults = {}
    for key, item in declared.items():
        fields = item.get("input", {key: item})  # a section of the form, or one field
        defaults |= {field: value["default"] for field, value in fields.items() if "default" in value}
    config = substitute(config, {**defaults, "notify_device": "phone", **inputs})
    notify = config["actions"][0]
    assert (notify["domain"], notify["type"], notify["device_id"]) == ("mobile_app", "notify", "phone")
    sent = {key: notify[key] for key in ("title", "message", "data")}
    config["actions"][0] = {"event": "test_notification", "event_data": sent}
    assert await async_setup_component(hass, "automation", {"automation": {"alias": name, **config}})
    await hass.async_block_till_done()
    return async_capture_events(hass, "test_notification")


async def test_fire_alert_names_the_fire_in_the_users_units_and_opens_the_map(hass, servers, freezer):
    hass.config.units = US_CUSTOMARY_SYSTEM
    freezer.move_to(DAY)
    servers.data = QUIET
    entry = await set_up(hass, {"zones": []})
    sent = await automation(hass, "fire_alert", fire_alert=FIRE_ALERT)
    burning = fire("2026_QC_1", "OC", 10, *CLOSE)
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), {**QUIET, "fires": [burning]})
    assert [event.data for event in sent] == [
        {
            "title": "CWFIS: Home",
            "message": "New fire QC 1, 6.2 mi N of Home: out of control, 10 ha (25 acres)",
            "data": {"url": "/map", "clickAction": "/map", "group": "cwfis"},
        }
    ]


async def test_fire_alert_sends_each_alert_of_one_update_and_only_the_chosen_types(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {**QUIET, "fires": [fire("2026_QC_1", "OC", 10, *CLOSE), fire("2026_QC_2", "OC", 10, *CLOSE)]}
    entry = await set_up(hass, {"zones": []})
    sent = await automation(hass, "fire_alert", fire_alert=FIRE_ALERT)
    after = [
        fire("2026_QC_1", "UC", 10, *CLOSE),  # only its stage changed, which isn't chosen by default
        fire("2026_QC_2", "OC", 1500, *CLOSE),
        fire("2026_QC_3", "BH", 4, *CLOSE),
    ]
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), {**QUIET, "fires": after})
    assert sorted(event.data["message"] for event in sent) == [
        "Grown from 10 ha to 1,500 ha: fire QC 2, 10 km N of Home",
        "New fire QC 3, 10 km N of Home: being held, 4 ha",
    ]


async def test_fire_alert_stays_quiet_when_the_last_event_comes_back_after_a_reload(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = QUIET
    entry = await set_up(hass, {"zones": []})
    sent = await automation(hass, "fire_alert", fire_alert=FIRE_ALERT)
    burning = {**QUIET, "fires": [fire("2026_QC_1", "OC", 10, *CLOSE)]}
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), burning)
    assert len(sent) == 1
    freezer.move_to(DAY + timedelta(hours=1))
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(FIRE_ALERT).attributes["event_type"] == "new_fire_nearby"  # the old event is back
    assert len(sent) == 1


async def test_local_impact_says_why_when_and_what_to_do(hass, servers, freezer):
    freezer.move_to(DAY)  # 10 AM local time
    servers.data = QUIET
    entry = await set_up(hass, {"zones": []})
    sent = await automation(
        hass,
        "local_impact_alert",
        smoke_sensor="sensor.cwfis_smoke_impact",
        fire_sensor="sensor.cwfis_fire_threat",
        tap_path="/dashboard-cwfis/map",
        notify_all_clear=True,
    )
    worse = {
        "fires": [fire("2026_QC_1", "OC", 10, *CLOSE)],
        "last_year": [],
        "meteo": forecast(DAY, [5] * 5 + [80] + [5] * 42),
    }
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), worse)
    smoke, threat = sorted((event.data for event in sent), key=lambda data: "threat" in data["title"])
    assert smoke["title"] == "CWFIS Smoke impact: Unhealthy"
    assert smoke["message"].startswith("PM2.5 peaks at 80 µg/m³ today at 3 PM. Everyone should cut back")
    assert smoke["data"]["url"] == "/dashboard-cwfis/map"
    assert threat["title"] == "CWFIS Fire threat: Danger"
    assert threat["message"].startswith("Out of control fire QC 1, 10 km N. A fire is very close.")

    sent.clear()
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=60), QUIET)
    assert sorted(event.data["message"] for event in sent) == [
        "Air quality is good. No action needed.",
        "No reported fire is close enough to matter here.",
    ]


@pytest.mark.parametrize("name", ["fire_alert", "local_impact_alert", "smoke_mode", "smoke_window_reminder"])
def test_the_source_address_is_the_blueprints_own(name):
    source = load_yaml_dict(str(BLUEPRINTS / f"{name}.yaml"))["blueprint"]["source_url"]
    assert (
        source == f"https://github.com/soullink9/HA-Marketplace-CWFIS/blob/main/blueprints/automation/cwfis/{name}.yaml"
    )
