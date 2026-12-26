"""The smoke blueprints, run as real automations: what smoke mode changes and puts back, and what the window reminder
says and when."""

import asyncio
from datetime import timedelta

from homeassistant.core import CoreState
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import load_yaml_dict, substitute
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service
from test_blueprints import BLUEPRINTS, DAY, QUIET

from fakes import forecast, set_up

SENSOR = "sensor.cwfis_smoke_impact"
TOGGLE = "input_boolean.smoke_mode"
SMOKE = {**QUIET, "meteo": forecast(DAY - timedelta(hours=2), [80] * 60)}
CLEAN = {**QUIET, "meteo": forecast(DAY - timedelta(hours=2), [5] * 60)}
LATER = {**QUIET, "meteo": forecast(DAY - timedelta(hours=2), [5] * 12 + [80] * 48)}


async def settle(hass):
    """Let everything that's ready run. async_block_till_done would wait for smoke mode itself to end."""
    for _ in range(100):
        await asyncio.sleep(0)


async def update(hass, entry, servers, freezer, when, data):
    """Move the clock to `when`, have the servers answer `data`, and run one update."""
    freezer.move_to(when)
    servers.data = data
    await entry.runtime_data.async_refresh()
    await settle(hass)


async def add(hass, name, **inputs):
    """Set the blueprint up as an automation with its default inputs, changed by `inputs`."""
    config = load_yaml_dict(str(BLUEPRINTS / f"{name}.yaml"))
    fields = {}
    for section in config.pop("blueprint")["input"].values():
        fields |= section["input"]
    defaults = {field: value["default"] for field, value in fields.items() if "default" in value}
    config = substitute(config, {**defaults, "smoke_sensor": SENSOR, **inputs})
    other = {"alias": "bathroom", "triggers": [], "actions": []}
    assert await async_setup_component(hass, "automation", {"automation": [{"alias": name, **config}, other]})
    await settle(hass)
    assert hass.states.get(f"automation.{name}").state == "on"


async def wait(hass, freezer, **time):
    """Let time pass, running every timer that comes due."""
    freezer.tick(timedelta(**time))
    async_fire_time_changed(hass, dt_util.utcnow())
    await settle(hass)


class House:
    """Devices that do what they're told. `calls` lists every action as (action, entity ID)."""

    def __init__(self, hass):
        """Register the devices' actions and put every device in its usual state."""
        self.hass, self.calls = hass, []
        effects = {
            "homeassistant": {"turn_on": "on", "turn_off": "off"},
            "cover": {"open_cover": "open", "close_cover": "closed"},
            "valve": {"open_valve": "open", "close_valve": "closed"},
            "fan": {"set_percentage": None, "set_preset_mode": None},
            "climate": {"set_fan_mode": None, "set_hvac_mode": None},
        }
        for domain, actions in effects.items():
            for action, state in actions.items():
                hass.services.async_register(domain, action, self._effect(domain, action, state))
        self.put("fan.bedroom", "off", supported_features=1, percentage=0)
        self.put("fan.office", "on", supported_features=1, percentage=30, preset_mode=None)
        self.put("switch.hall_purifier", "off")
        self.put("cover.damper", "open")
        self.put("valve.vent", "closed")
        self.put("switch.hrv", "on")
        self.put("fan.bathroom", "on")
        self.put("climate.home", "off", fan_modes=["Auto", "On"], fan_mode="Auto")

    def put(self, entity_id, state, **attributes):
        """Set a device's state, as someone using it by hand would."""
        old = self.hass.states.get(entity_id)
        self.hass.states.async_set(entity_id, state, {**(old.attributes if old else {}), **attributes})

    def _effect(self, domain, action, state):
        async def run(call):
            for entity_id in call.data["entity_id"]:
                self.calls.append((f"{domain}.{action}", entity_id))
                data = {key: value for key, value in call.data.items() if key != "entity_id"}
                self.put(entity_id, data.pop("hvac_mode", None) or state or self.state(entity_id), **data)

        return run

    def state(self, entity_id):
        """A device's state."""
        return self.hass.states.get(entity_id).state

    def all(self):
        """Every device's state, with the speeds that matter."""
        return {
            "bedroom": self.state("fan.bedroom"),
            "office": self.hass.states.get("fan.office").attributes["percentage"],
            "hall": self.state("switch.hall_purifier"),
            "damper": self.state("cover.damper"),
            "vent": self.state("valve.vent"),
            "hrv": self.state("switch.hrv"),
            "bathroom": self.state("fan.bathroom"),
            "hvac": (self.state("climate.home"), self.hass.states.get("climate.home").attributes["fan_mode"]),
            "automation": self.state("automation.bathroom"),
        }


BEFORE = {
    "bedroom": "off",
    "office": 30,
    "hall": "off",
    "damper": "open",
    "vent": "closed",
    "hrv": "on",
    "bathroom": "on",
    "hvac": ("off", "Auto"),
    "automation": "on",
}
DURING = {
    "bedroom": "on",
    "office": 80,
    "hall": "on",
    "damper": "closed",
    "vent": "closed",
    "hrv": "off",
    "bathroom": "off",
    "hvac": ("fan_only", "On"),
    "automation": "off",
}
DEVICES = {
    "smoke_toggle": TOGGLE,
    "purifiers": ["fan.bedroom", "fan.office", "switch.hall_purifier"],
    "purifier_speed": 80,
    "intakes": ["cover.damper", "valve.vent", "switch.hrv"],
    "exhausts": ["fan.bathroom"],
    "paused": ["automation.bathroom"],
    "use_hvac": True,
    "thermostat": "climate.home",
    "fan_only_when_off": True,
}


@pytest.fixture
def expected_lingering_timers():
    """The reminder's morning trigger is still waiting when a test ends."""
    return True


@pytest.fixture
async def devices(hass, servers, freezer):
    """CWFIS with clean air, the toggle helper and the devices. Gives (entry, house, sent messages)."""
    freezer.move_to(DAY)
    servers.data = CLEAN
    assert await async_setup_component(hass, "input_boolean", {"input_boolean": {"smoke_mode": {}}})
    entry = await set_up(hass, {"zones": [], "pm25_entity": None, "wind_entity": None})
    return entry, House(hass), async_mock_service(hass, "notify", "send_message")


async def smoke_arrives(hass, entry, servers, freezer):
    """Smoky air at the next update, for long enough to count."""
    await update(hass, entry, servers, freezer, dt_util.utcnow() + timedelta(minutes=30), SMOKE)
    await wait(hass, freezer, minutes=11)


async def smoke_clears(hass, entry, servers, freezer):
    """Clean air at the next update, for long enough to count."""
    await update(hass, entry, servers, freezer, dt_util.utcnow() + timedelta(minutes=30), CLEAN)
    await wait(hass, freezer, minutes=61)


async def test_smoke_mode_changes_the_house_and_puts_it_back(hass, devices, servers, freezer):
    entry, house, sent = devices
    await add(hass, "smoke_mode", **DEVICES, notify_target={"entity_id": ["notify.phone"]})
    assert house.all() == BEFORE
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), SMOKE)
    assert house.all() == BEFORE  # not until it has lasted
    await wait(hass, freezer, minutes=11)
    assert house.all() == DURING
    assert hass.states.get(TOGGLE).state == "on"
    assert sent[0].data["message"] == "PM2.5 outside is 80 µg/m³. Keep windows and doors closed."

    await update(hass, entry, servers, freezer, DAY + timedelta(hours=2), CLEAN)
    await wait(hass, freezer, minutes=40)
    assert house.all() == DURING  # clean, but not for long enough
    await update(hass, entry, servers, freezer, DAY + timedelta(hours=3), SMOKE)
    await wait(hass, freezer, minutes=70)
    assert house.all() == DURING  # the smoke came back, so the hour starts again
    await smoke_clears(hass, entry, servers, freezer)
    assert house.all() == BEFORE
    assert hass.states.get(TOGGLE).state == "off"
    assert [call.data["title"] for call in sent] == ["Smoke mode is on", "Smoke mode is off"]


async def test_smoke_mode_waits_for_smoke_that_is_only_forecast(hass, devices, servers, freezer):
    entry, house, _ = devices
    await add(hass, "smoke_mode", **DEVICES)
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), LATER)
    await wait(hass, freezer, minutes=20)
    assert hass.states.get(SENSOR).state == "unhealthy"
    assert house.calls == []


async def test_smoke_mode_leaves_alone_what_someone_changed_meanwhile(hass, devices, servers, freezer):
    entry, house, _ = devices
    await add(hass, "smoke_mode", **DEVICES)
    await smoke_arrives(hass, entry, servers, freezer)
    house.put("fan.bedroom", "off")
    house.put("climate.home", "heat", fan_mode="Auto")
    house.calls.clear()
    await smoke_clears(hass, entry, servers, freezer)
    assert "fan.bedroom" not in {entity_id for _, entity_id in house.calls}
    assert house.all()["hvac"] == ("heat", "Auto")


async def test_turning_the_toggle_off_ends_smoke_mode_and_it_stays_off(hass, devices, servers, freezer):
    entry, house, _ = devices
    await add(hass, "smoke_mode", **DEVICES)
    await smoke_arrives(hass, entry, servers, freezer)
    await hass.services.async_call("input_boolean", "turn_off", {"entity_id": TOGGLE}, blocking=True)
    await settle(hass)
    assert house.all() == BEFORE
    await update(hass, entry, servers, freezer, dt_util.utcnow() + timedelta(minutes=30), SMOKE)
    await wait(hass, freezer, minutes=30)
    assert house.all() == BEFORE


async def test_turning_the_toggle_on_starts_smoke_mode_until_the_air_has_been_clean(hass, devices, servers, freezer):
    _, house, _ = devices
    await add(hass, "smoke_mode", **DEVICES)
    await hass.services.async_call("input_boolean", "turn_on", {"entity_id": TOGGLE}, blocking=True)
    await settle(hass)
    assert house.all() == DURING
    await wait(hass, freezer, minutes=61)
    assert house.all() == BEFORE


@pytest.mark.parametrize("still_smoky", [True, False])
async def test_smoke_mode_finishes_after_a_restart(hass, devices, servers, freezer, still_smoky):
    """The toggle is back on, the devices are as smoke mode left them, and what was on before isn't known."""
    entry, house, _ = devices
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), SMOKE if still_smoky else CLEAN)
    hass.states.async_set(TOGGLE, "on")
    house.put("fan.bedroom", "on", percentage=80)
    house.put("fan.office", "on", percentage=80)
    house.put("switch.hall_purifier", "on")
    house.put("cover.damper", "closed")
    house.put("switch.hrv", "off")
    house.put("fan.bathroom", "off")
    house.put("climate.home", "fan_only", fan_mode="On")
    hass.set_state(CoreState.starting)
    await add(hass, "smoke_mode", **DEVICES)
    await hass.services.async_call("automation", "turn_off", {"entity_id": "automation.bathroom"}, blocking=True)
    hass.set_state(CoreState.running)
    hass.bus.async_fire("homeassistant_start")
    hass.bus.async_fire("homeassistant_started")
    await settle(hass)
    assert house.all() == DURING
    if still_smoky:
        await smoke_clears(hass, entry, servers, freezer)
    else:
        await wait(hass, freezer, minutes=61)
    after = house.all()
    assert (after["bedroom"], after["hall"], house.state("fan.office")) == ("off", "off", "off")
    assert (after["damper"], after["hrv"], after["automation"]) == ("open", "on", "on")
    assert after["hvac"] == ("off", "Auto")
    assert after["bathroom"] == "off"
    assert hass.states.get(TOGGLE).state == "off"


async def test_smoke_mode_says_when_the_thermostat_lacks_the_fan_speed(hass, devices, servers, freezer):
    entry, house, _ = devices
    problems = async_mock_service(hass, "persistent_notification", "create")
    await add(hass, "smoke_mode", **{**DEVICES, "smoke_fan_mode": "turbo"})
    await smoke_arrives(hass, entry, servers, freezer)
    assert 'has no "turbo" fan speed. It offers: Auto, On.' in problems[0].data["message"]
    assert house.all() == {**DURING, "hvac": ("off", "Auto")}
    await smoke_clears(hass, entry, servers, freezer)
    assert house.all() == BEFORE


async def test_smoke_mode_runs_with_only_a_toggle(hass, devices, servers, freezer):
    entry, house, _ = devices
    await add(hass, "smoke_mode", smoke_toggle=TOGGLE)
    await smoke_arrives(hass, entry, servers, freezer)
    assert hass.states.get(TOGGLE).state == "on"
    await smoke_clears(hass, entry, servers, freezer)
    assert hass.states.get(TOGGLE).state == "off"
    assert house.calls == []


def window(hass, name, state):
    """Open ("on") or close ("off") a window."""
    hass.states.async_set(f"binary_sensor.{name}", state, {"friendly_name": f"{name.title()} window"})


async def reminder(hass, **inputs):
    """The window reminder for two windows, with the bedroom one open."""
    window(hass, "kitchen", "off")
    window(hass, "bedroom", "on")
    windows = ["binary_sensor.kitchen", "binary_sensor.bedroom"]
    await add(hass, "smoke_window_reminder", windows=windows, notify_target={"entity_id": ["notify.phone"]}, **inputs)


def messages(sent):
    """The messages so far, which are then forgotten."""
    found = [call.data["message"].strip() for call in sent]
    sent.clear()
    return found


async def test_the_reminder_follows_smoke_from_forecast_to_all_clear(hass, devices, servers, freezer):
    entry, _, sent = devices
    await reminder(hass)
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), LATER)
    assert messages(sent) == ["PM2.5 peaks at 80 µg/m³ today at 8 PM. Open now: Bedroom window."]
    await smoke_arrives(hass, entry, servers, freezer)
    assert messages(sent) == ["PM2.5 is 80 µg/m³. Still open: Bedroom window."]
    window(hass, "kitchen", "on")
    await settle(hass)
    await wait(hass, freezer, minutes=3)
    assert messages(sent) == ["Kitchen window is open and PM2.5 is 80 µg/m³. Close it to keep smoke out."]
    await smoke_clears(hass, entry, servers, freezer)
    assert messages(sent) == ["The smoke has cleared: PM2.5 outside is 5 µg/m³."]


async def test_the_reminder_is_quiet_when_nothing_is_open_or_the_air_is_clean(hass, devices, servers, freezer):
    entry, _, sent = devices
    await reminder(hass, remind_clear=False)
    window(hass, "kitchen", "on")
    await wait(hass, freezer, minutes=3)
    window(hass, "kitchen", "off")
    window(hass, "bedroom", "off")
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), LATER)
    await smoke_arrives(hass, entry, servers, freezer)
    await smoke_clears(hass, entry, servers, freezer)
    assert messages(sent) == []


async def test_at_night_forecast_and_airing_out_messages_wait_for_morning(hass, devices, servers, freezer):
    entry, _, sent = devices
    night = dt_util.now().replace(hour=1, minute=0) + timedelta(days=1)
    await reminder(hass)
    await update(hass, entry, servers, freezer, night, SMOKE)
    await wait(hass, freezer, minutes=11)
    assert len(messages(sent)) == 1  # smoke that's here is announced at any hour
    await smoke_clears(hass, entry, servers, freezer)
    assert messages(sent) == []
    tomorrow = {**QUIET, "meteo": forecast(DAY - timedelta(hours=2), [5] * 40 + [80] * 20)}
    await update(hass, entry, servers, freezer, night.replace(hour=5), tomorrow)
    assert messages(sent) == []
    freezer.move_to(night.replace(hour=8, second=1))
    async_fire_time_changed(hass, dt_util.utcnow())
    await settle(hass)
    forecast_line, clear_line = sorted(messages(sent))
    assert forecast_line.startswith("PM2.5 peaks at 80") and "Open now: Bedroom window." in forecast_line
    assert "Close up again afterwards, more is forecast:" in clear_line


async def test_a_reload_with_clean_air_does_not_say_the_smoke_has_cleared(hass, devices, servers, freezer):
    entry, _, sent = devices
    await reminder(hass)
    await hass.config_entries.async_reload(entry.entry_id)
    await settle(hass)
    await wait(hass, freezer, minutes=61)
    assert messages(sent) == []
