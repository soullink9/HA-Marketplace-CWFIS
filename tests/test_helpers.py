"""The small helper functions: value checks, air quality levels, safe error text and location rounding."""

from types import SimpleNamespace

import aiohttp
import pytest

from custom_components.cwfis import const, helpers


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (5, 5.0),
        (2.5, 2.5),
        (True, None),
        (float("nan"), None),
        (float("inf"), None),
        (10**400, None),
        (-1, None),
        (101, None),
        ("5", None),
        (None, None),
    ],
)
def test_number_turns_anything_unbelievable_into_none(value, expected):
    assert helpers.number(value, 0, 100) == expected


def test_clean_fire():
    assert helpers.clean_fire("x") is None
    assert helpers.clean_fire(None) is None
    cleaned = helpers.clean_fire({"national_fire_id": " " + "x" * 500, "fire_size": -1, "fire_year": 2026.5})
    assert (len(cleaned["national_fire_id"]), cleaned["fire_size"], cleaned["fire_year"]) == (
        const.MAX_TEXT,
        None,
        None,
    )


def test_points_stops_at_the_depth_limit():
    deep = [[1.0, 2.0]]
    for _ in range(const.MAX_GEOMETRY_DEPTH + 5):
        deep = [deep]
    assert list(helpers.points(deep)) == []
    assert list(helpers.points({"not": "a list"})) == []
    assert list(helpers.points([[[1.0, 2.0], [3.0, 4.0]]])) == [[1.0, 2.0], [3.0, 4.0]]


@pytest.mark.parametrize("state", ["nan", "inf", "-inf", "abc"])
def test_state_as_float_refuses_what_isnt_a_number(state):
    hass = SimpleNamespace(states=SimpleNamespace(get=lambda entity_id: SimpleNamespace(state=state)))
    assert helpers.state_as_float(hass, "sensor.x") is None


@pytest.mark.parametrize(
    ("pm25", "scale", "level", "index"),
    [
        (0, "us_aqi", "good", 0),
        (9.0, "us_aqi", "good", 50),
        (9.1, "us_aqi", "moderate", 51),
        (35.4, "us_aqi", "moderate", 100),
        (35.49, "us_aqi", "moderate", 100),
        (35.5, "us_aqi", "unhealthy_sensitive", 101),
        (55.5, "us_aqi", "unhealthy", 151),
        (125.5, "us_aqi", "very_unhealthy", 201),
        (225.5, "us_aqi", "hazardous", 301),
        (900, "us_aqi", "hazardous", 500),
        (0, "ca_aqhi", "low_risk", 1),
        (30, "ca_aqhi", "low_risk", 3),
        (30.1, "ca_aqhi", "moderate_risk", 4),
        (60.1, "ca_aqhi", "high_risk", 7),
        (100, "ca_aqhi", "high_risk", 10),
        (100.1, "ca_aqhi", "very_high_risk", "10+"),
    ],
)
def test_air_quality_levels_at_and_either_side_of_each_breakpoint(pm25, scale, level, index):
    got = helpers.air_quality(pm25, scale)
    assert (got["level"], got["index"]) == (level, index)


def test_rounded_is_about_a_kilometre():
    assert helpers.rounded(45.123456, -75.987654) == (45.12, -75.99)


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (aiohttp.ClientResponseError(None, (), status=503, message="x"), "HTTP 503"),
        (TimeoutError(), "timed out"),
        (aiohttp.ClientError("Cannot connect to https://example.invalid/?BBOX=45.12,-75.99"), "ClientError"),
        (ValueError("response isn't JSON (text/html)"), "response isn't JSON (text/html)"),
        (aiohttp.InvalidURL("https://example.invalid/?BBOX=45.12,-75.99"), "InvalidURL"),
    ],
)
def test_error_reason_never_includes_an_address(error, reason):
    assert helpers.error_reason(error) == reason
