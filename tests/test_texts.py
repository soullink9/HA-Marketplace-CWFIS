"""The sentences CWFIS writes itself: both languages complete, miles or kilometres, and times on the local clock."""

from datetime import UTC, datetime, timedelta
import re

from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
import pytest

from custom_components.cwfis.texts import TEXTS, Wording, text_language
from fakes import fire, forecast, near, set_up

DAY = datetime(2026, 10, 12, 15, tzinfo=UTC)  # 10 AM local time in the tests
ENGLISH, FRENCH = Wording("en"), Wording("fr")
MILES = Wording("en", miles=True, twelve_hour=True)


def placeholders(text):
    return sorted(re.findall(r"{(\w+)}", text))


def test_both_languages_have_every_sentence_with_the_same_placeholders():
    assert TEXTS["fr"].keys() == TEXTS["en"].keys()
    for key, english in TEXTS["en"].items():
        assert placeholders(TEXTS["fr"][key]) == placeholders(english), key
        assert not re.search(r"https?://", english + TEXTS["fr"][key])


@pytest.mark.parametrize(
    ("setting", "home_assistant", "expected"),
    [("auto", "en", "en"), ("auto", "fr", "fr"), ("auto", "fr-CA", "fr"), ("auto", "de", "en"), ("fr", "en", "fr"),
     ("en", "fr", "en")],
)  # fmt: skip
def test_the_language_follows_the_setting_then_home_assistant(setting, home_assistant, expected):
    assert text_language(setting, home_assistant) == expected


@pytest.mark.parametrize(
    ("wording", "km", "expected"),
    [(ENGLISH, 42.04, "42 km"), (ENGLISH, 2.35, "2.4 km"), (ENGLISH, 1234, "1,234 km"), (MILES, 42.04, "26 mi"),
     (FRENCH, 2.35, "2,4 km"), (FRENCH, 1234, "1\u00a0234 km")],
)  # fmt: skip
def test_distances(wording, km, expected):
    assert wording.distance(km) == expected


def test_sizes_add_acres_for_people_who_use_miles():
    assert ENGLISH.size(1500) == "1,500 ha"
    assert MILES.size(10) == "10 ha (25 acres)"
    assert FRENCH.size(0.5) == "0,5 ha"


def test_directions_and_stages():
    assert ENGLISH.direction(290) == "WNW"
    assert FRENCH.direction(290) == "ONO"
    assert ENGLISH.stage("BH") == "being held"
    assert FRENCH.stage("OC") == "hors contrôle"
    assert ENGLISH.stage(None) == "active"
    assert ENGLISH.stage("XX") == "XX"


@pytest.mark.parametrize(
    ("wording", "hours", "expected"),
    [(Wording("en"), 5, "today at 15:00"), (MILES, 5, "today at 3 PM"), (MILES, 14, "tomorrow at 12 AM"),
     (FRENCH, 5.5, "aujourd'hui à 15 h 30")],
)  # fmt: skip
async def test_times_are_on_home_assistants_clock(hass, freezer, wording, hours, expected):
    freezer.move_to(DAY)
    assert wording.when(DAY + timedelta(hours=hours)) == expected


async def test_smoke_summary(hass, freezer):
    freezer.move_to(DAY)
    later = DAY + timedelta(hours=3)
    assert MILES.smoke_summary(12, 80, later) == "PM2.5 peaks at 80 µg/m³ today at 1 PM"
    assert MILES.smoke_summary(90, 80, later) == "PM2.5 is at its highest now, at 90 µg/m³"
    assert MILES.smoke_summary(12, 80, DAY) == "PM2.5 is at its highest now, at 80 µg/m³"
    assert MILES.smoke_summary(12, None, None) == "PM2.5 is 12 µg/m³ now"
    assert MILES.smoke_summary(None, None, None) is None
    assert FRENCH.smoke_summary(None, 81.4, later) == "Les PM2,5 atteindront un maximum de 81 µg/m³ aujourd'hui à 13 h"


def test_fire_alert_summaries():
    burning = {"national_fire_id": "2026_BC_2026_K71668", "stage_of_control_status": "OC", "fire_size": 12,
               "distance": 42.0, "bearing": 337}  # fmt: skip
    assert MILES.fire_alert("new_fire_nearby", "Cottage", burning) == (
        "New fire BC K71668, 26 mi NNW of Cottage: out of control, 12 ha (30 acres)"
    )
    assert (
        ENGLISH.fire_alert("fire_grew", "Home", burning, 4)
        == "Grown from 4 ha to 12 ha: fire BC K71668, 42 km NNW of Home"
    )
    assert (
        ENGLISH.fire_alert("stage_changed", "Home", burning) == "Now out of control: fire BC K71668, 42 km NNW of Home"
    )
    assert ENGLISH.fire_alert("fire_out", "Home", burning) == "Declared out: fire BC K71668, 42 km NNW of Home"
    assert ENGLISH.fire_alert("new_fire_nearby", "Home", {**burning, "fire_size": None}) == (
        "New fire BC K71668, 42 km NNW of Home: out of control"
    )
    assert FRENCH.fire_alert("fire_out", "Home", burning) == "Déclaré éteint : incendie BC K71668, à 42 km NNO (Maison)"


async def test_the_sensors_speak_the_users_units_and_language(hass, servers, freezer):
    hass.config.units = US_CUSTOMARY_SYSTEM
    freezer.move_to(DAY)
    servers.data = {
        "fires": [fire("2026_QC_1", "OC", 10, *near(0.09, 0))],
        "last_year": [],
        "meteo": forecast(DAY, [5] * 4 + [80] + [5] * 43),
    }
    entry = await set_up(hass, {"zones": []})
    threat = hass.states.get("sensor.cwfis_fire_threat").attributes
    assert threat["reason"] == "Out of control fire QC 1, 6.2 mi N"
    assert threat["advice"].startswith("A fire is very close.")
    smoke = hass.states.get("sensor.cwfis_smoke_impact").attributes
    assert smoke["summary"] == "PM2.5 peaks at 80 µg/m³ today at 2 PM"

    hass.config_entries.async_update_entry(entry, options={**entry.options, "language": "fr"})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    threat = hass.states.get("sensor.cwfis_fire_threat").attributes
    assert threat["reason"] == "Incendie QC 1 (hors contrôle), à 6,2 mi N"
    assert hass.states.get("sensor.cwfis_smoke_impact").attributes["summary"].endswith("aujourd'hui à 14 h")
    # The state values stay the same in every language: automations keep working.
    assert hass.states.get("sensor.cwfis_fire_threat").state == "danger"


@pytest.mark.parametrize(
    ("hotspots", "fires", "expected"),
    [(1, 0, "1 satellite hotspot in the alert radius"), (3, 0, "3 satellite hotspots in the alert radius"),
     (0, 1, r"1 active fire in the alert radius: QC 1, 34\d km N"),
     (0, 2, r"2 active fires in the alert radius, the nearest QC 1, 34\d km N")],
)  # fmt: skip
async def test_watch_reasons_count_properly(hass, servers, freezer, hotspots, fires, expected):
    freezer.move_to(DAY)
    far = near(3.07, 0)  # inside the 600 km alert radius, outside the warning distance
    servers.data = {
        "fires": [fire(f"2026_QC_{n}", "OC", 10, far[0] + n / 100, far[1]) for n in range(1, fires + 1)],
        "hotspots": [{"lat": far[0], "lon": far[1]}] * hotspots,
        "last_year": [],
    }
    await set_up(hass, {"zones": []})
    # Home is at a different spot each run, so the distance varies by a kilometre or so.
    assert re.fullmatch(expected, hass.states.get("sensor.cwfis_fire_threat").attributes["reason"])
