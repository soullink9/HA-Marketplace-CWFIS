"""Fixtures every test shares: custom integrations enabled, Home and its sensors, and the fake servers."""

import pytest

from fakes import FIRE_LAT, FIRE_LON, HOME, SEED, FakeServers


def pytest_report_header():
    """Say where Home is this run, so a failure can be replayed with CWFIS_TEST_SEED."""
    return f"CWFIS tests: Home at {HOME}, CWFIS_TEST_SEED={SEED}"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load custom_components/cwfis in every test."""


@pytest.fixture(autouse=True)
async def home(hass):
    """Home at this run's random spot in the US, a fixed UTC-5 local time, and the other entities CWFIS reads.

    A fixed offset (no daylight saving) keeps the "today" and New Year maths simple.
    """
    hass.config.latitude, hass.config.longitude = HOME
    hass.config.country = "US"
    await hass.config.async_set_time_zone("Etc/GMT+5")
    hass.states.async_set(
        "zone.cottage", "0", {"latitude": FIRE_LAT, "longitude": FIRE_LON, "friendly_name": "Cottage"}
    )
    hass.states.async_set("sensor.wind", "315")
    hass.states.async_set("sensor.pm25", "unavailable")


@pytest.fixture
def servers(aioclient_mock):
    """The fake CWFIS and Open-Meteo servers; set `servers.data` to what they should answer."""
    return FakeServers(aioclient_mock)
