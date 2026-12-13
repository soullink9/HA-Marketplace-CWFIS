"""The sensors: national numbers, provinces, each zone's surroundings, Smoke impact and Fire threat.

Each test sets the integration up against the fake servers (fakes.py) and reads the states Home Assistant shows.
Add a test whenever a real-world data problem turns up, so it can never come back unnoticed.
"""

from datetime import UTC, datetime, timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
import pytest

from fakes import FIRE_LAT, FIRE_LON, attribute, fire, forecast, near, perimeter, set_up, states, update

DAY = datetime(2026, 10, 12, 15, tzinfo=UTC)


async def test_normal_day(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {
        "fires": [
            fire("2026_QC_1"),
            fire("2026_QC_2", "EX", 500),
            fire("2026_ON_3", agency="ON", lat=near(6.68, -9.89)[0], lon=near(6.68, -9.89)[1], _new=True),
        ],
        "last_year": [fire("2025_QC_9", "EX", 300, year=2025)],
        "hotspots": [{"lat": FIRE_LAT, "lon": FIRE_LON}],
        "perimeters": [
            {
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [perimeter((4.88, 0.11), (4.88, 0.31), (5.08, 0.31), (4.88, 0.11))],
                }
            }
        ],
        "meteo": forecast(DAY - timedelta(hours=2), [8.0] * 72),
    }
    entry = await set_up(hass)
    assert states(hass, entry, "total", "active", "out", "reported_today", "fires_vs_last_year", "qc_active") == {
        "total": "3",
        "active": "2",
        "out": "1",
        "reported_today": "1",
        "fires_vs_last_year": "200",
        "qc_active": "1",
    }


async def test_new_year_with_a_fire_still_burning(hass, servers, freezer):
    dec31, jan1 = datetime(2027, 1, 1, 4, 30, tzinfo=UTC), datetime(2027, 1, 1, 5, 30, tzinfo=UTC)  # 23:30 / 00:30
    holdover = [fire("2026_QC_77", "BH", 4000, lat=near(3.78, -2.19)[0], lon=near(3.78, -2.19)[1])]
    freezer.move_to(dec31)
    servers.data = {"fires": holdover, "last_year": [], "meteo": forecast(dec31, [5.0] * 72)}
    entry = await set_up(hass)
    await update(hass, entry, servers, freezer, jan1, {**servers.data, "meteo": forecast(jan1, [5.0] * 72)})
    # Still active, but not part of the new season's numbers.
    assert states(hass, entry, "active", "total", "reported_today") == {
        "active": "1",
        "total": "0",
        "reported_today": "0",
    }


async def test_empty_off_season_with_no_forecast(hass, servers, freezer):
    feb = datetime(2027, 2, 10, 15, tzinfo=UTC)
    freezer.move_to(feb)
    servers.data = {"fires": [], "last_year": [], "meteo": forecast(feb - timedelta(hours=2), [None] * 72)}
    entry = await set_up(hass)
    assert states(hass, entry, "total", "active", "area", "smoke_forecast", "fires_vs_last_year") == {
        "total": "0",
        "active": "0",
        "area": "0",
        "smoke_forecast": "unknown",
        "fires_vs_last_year": "unknown",
    }


async def test_dirty_data_nulls_duplicates_and_odd_ids(hass, servers, freezer):
    dirty = [
        fire("2026_QC_1"),
        fire("2026_QC_1", size=12),  # duplicate record for the same fire
        fire("2026_XX_2", agency=None),
        fire("2026_QC_3", lon=None),
        fire("2026_QC_4", lat=None, lon=None),
        fire("2026_QC_5", size=None),
        fire("2026_QC_6", size=-1),
        fire("2026_QC_7", stage=None),
        fire(None),
        fire("NOUNDERSCORE"),
    ]
    freezer.move_to(DAY)
    servers.data = {
        "fires": dirty,
        "last_year": [fire("2025_A", size=None, year=2025)],
        "burns": [{"national_fire_id": "RX", "stage_of_control_status": "OC", "latitude": FIRE_LAT, "longitude": None}],
        "hotspots": [{"lat": None, "lon": FIRE_LON}, {"lat": FIRE_LAT, "lon": FIRE_LON}],
        "perimeters": [
            {"geometry": None},
            {"geometry": {"type": "Polygon", "coordinates": []}},
            {
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [[perimeter((4.98, 0.21), (4.98, 0.31), (5.08, 0.21))]],
                }
            },
        ],
        "danger": [None, -1, 7],
        "meteo": forecast(DAY, [3.0, None, 9.5] + [None] * 69),
    }
    entry = await set_up(hass)
    await update(
        hass,
        entry,
        servers,
        freezer,
        DAY + timedelta(minutes=30),
        {"fires": dirty, "last_year": [], "meteo": forecast(DAY, [3.0] * 72)},
    )
    assert entry.state is ConfigEntryState.LOADED
    assert states(hass, entry, "total") == {"total": "9"}


async def test_optional_sources_down(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {
        "fires": [fire("2026_QC_1")],
        "last_year": None,
        "down": {
            "public:hotspots_last24hrs",
            "public:m3_polygons_current",
            "public:fdr_current_shp",
            "public:cwfif_national_prescribedfires",
            "meteo",
        },
    }
    entry = await set_up(hass)
    assert states(hass, entry, "total", "smoke_forecast", "hotspots", "fires_vs_last_year") == {
        "total": "1",
        "smoke_forecast": "unknown",
        "hotspots": "unknown",
        "fires_vs_last_year": "unknown",
    }


async def test_only_reported_today_goes_unknown_when_its_query_fails(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": [], "down": {"known"}}
    entry = await set_up(hass)
    assert states(hass, entry, "reported_today", "total", "active") == {
        "reported_today": "unknown",
        "total": "1",
        "active": "1",
    }


async def test_leap_day_compares_with_february_28(hass, servers, freezer):
    leap = datetime(2028, 2, 29, 15, tzinfo=UTC)
    freezer.move_to(leap)
    servers.data = {
        "fires": [],
        "last_year": [fire("2027_A", "EX", 50, year=2027)],
        "meteo": forecast(leap - timedelta(hours=1), [4.0] * 72),
    }
    entry = await set_up(hass)
    assert states(hass, entry, "area_vs_last_year") == {"area_vs_last_year": "-100"}


# Local impact: Home is ~555 km from the fire (inside the 600 km alert radius), the Cottage sits right on it.
SMOKY = forecast(DAY - timedelta(hours=2), [8.0] * 2 + [12.0] + [60.0] * 30 + [8.0] * 39)


async def test_smoke_on_its_way_us_aqi_and_a_fire_at_the_cottage(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": [], "meteo": SMOKY}
    entry = await set_up(hass)
    assert states(
        hass, entry, "smoke_impact", "zone.cottage_smoke_impact", "fire_threat", "zone.cottage_fire_threat"
    ) == {
        "smoke_impact": "unhealthy",
        "zone.cottage_smoke_impact": "unhealthy",
        "fire_threat": "watch",
        "zone.cottage_fire_threat": "danger",
    }
    assert attribute(hass, entry, "smoke_impact", "level_now") == "moderate"
    assert attribute(hass, entry, "smoke_impact", "pm25_now") == 12.0
    assert attribute(hass, entry, "smoke_impact", "pm25_now_source") == "forecast"
    assert attribute(hass, entry, "smoke_impact", "index") == 154
    assert attribute(hass, entry, "smoke_impact", "severity") == 3
    assert attribute(hass, entry, "fire_threat", "severity") == 1
    assert attribute(hass, entry, "zone.cottage_fire_threat", "severity") == 3


async def test_canadas_aqhi_and_a_controlled_fire_is_only_a_warning(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1", "UC")], "last_year": [], "meteo": SMOKY}
    entry = await set_up(hass, {"air_quality_scale": "ca_aqhi"})
    assert states(hass, entry, "smoke_impact", "zone.cottage_fire_threat") == {
        "smoke_impact": "moderate_risk",
        "zone.cottage_fire_threat": "warning",
    }
    assert attribute(hass, entry, "smoke_impact", "index") == 6
    assert attribute(hass, entry, "smoke_impact", "level_now") == "low_risk"


async def test_a_hotspot_inside_the_warning_distance_with_the_automatic_scale(hass, servers, freezer):
    hotspot = near(0.2, 0)  # ~22 km north of Home
    freezer.move_to(DAY)
    servers.data = {"fires": [], "last_year": [], "hotspots": [{"lat": hotspot[0], "lon": hotspot[1]}], "danger": [4]}
    entry = await set_up(hass, {"air_quality_scale": "auto", "danger_distance": 10, "warning_distance": 40})
    assert states(hass, entry, "fire_threat", "smoke_impact", "zone.cottage_fire_threat") == {
        "fire_threat": "warning",
        "smoke_impact": "unknown",
        "zone.cottage_fire_threat": "watch",
    }
    assert attribute(hass, entry, "smoke_impact", "scale") == "us_aqi"  # Home Assistant's country is the US
    # 0.2° of latitude is 22.2 km; the points are rounded to 4 decimals, so allow for that.
    assert attribute(hass, entry, "fire_threat", "nearest_hotspot_km") == pytest.approx(22.2, abs=0.15)


async def test_hostile_data_is_skipped_never_fatal(hass, servers, freezer):
    """Non-objects, NaN, infinity, huge numbers, wrong types and absurdly deep geometry."""
    nan, inf = float("nan"), float("inf")
    deep = [[FIRE_LON, FIRE_LAT]]
    for _ in range(200):  # far deeper than any real geometry
        deep = [deep]
    hostile_fires = {
        "features": [
            "not a feature",
            None,
            {"properties": None},
            {"properties": ["a", "list"]},
            {"properties": fire("2026_QC_1", size=40)},
            {"properties": fire("2026_QC_2", size=nan)},
            {"properties": fire("2026_QC_3", size=inf)},
            {"properties": fire("2026_QC_4", size=10**400)},  # too big for a float
            {"properties": fire("2026_QC_5", size=True, lat=True, lon=False)},
            {"properties": fire("2026_QC_6", size="12", lat=nan, lon=inf)},
            {"properties": fire(["unhashable"], stage={"a": 1}, agency=7, status_date=20261012)},
            {"properties": fire(12345, year=1e300)},  # a numeric ID is kept as text; an impossible year is missing
            {"properties": fire("2026_QC_7", status_date=None, year="2026")},
        ]
    }
    hostile = {
        "fires": [],
        "raw": {
            "public:cwfif_national_reportedfires": hostile_fires,
            "public:hotspots_last24hrs": {
                "features": [{"properties": ["x"]}, {"properties": {"lat": nan, "lon": 0}}, 5, {"properties": None}]
            },
            "public:m3_polygons_current": {
                "features": [
                    {"geometry": "a string"},
                    {"geometry": {"coordinates": deep}},
                    {"geometry": {"coordinates": [[[nan, inf], [True, False], "x", None]]}},
                ]
            },
            "public:fdr_current_shp": {
                "features": [{"properties": {"GRIDCODE": g}} for g in (True, nan, inf, 2.5, -1, 99, "4")]
            },
            "public:cwfif_national_prescribedfires": {"features": [{"properties": "x"}]},
        },
        "last_year": [fire("2025_A", size=inf, year=2025)],
        "meteo_raw": {
            "hourly": {
                "time": [(DAY + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(6)] + [5, "garbage"],
                "pm2_5": [nan, inf, -3.0, 1e9, "12", 22.5, 50.0, 60.0],
            }
        },
    }
    freezer.move_to(DAY)
    servers.data = hostile
    entry = await set_up(hass)
    await update(hass, entry, servers, freezer, DAY + timedelta(minutes=30), hostile)
    assert states(
        hass, entry, "active", "total", "area", "hotspots", "perimeter", "danger", "prescribed", "smoke_forecast"
    ) == {
        "active": "9",  # every record with properties that are an object
        "total": "7",  # ...of which 7 have this year as a believable fire_year
        "area": "50",  # 40 ha + 10 ha; NaN, infinity, huge, true and text sizes count as nothing
        "hotspots": "0",
        "perimeter": "unknown",
        "danger": "unknown",
        "prescribed": "0",
        "smoke_forecast": "22.5",  # NaN, infinity, negative, absurd and non-numeric hours skipped
    }
    assert states(hass, entry, "smoke_impact", "fire_threat") == {"smoke_impact": "moderate", "fire_threat": "watch"}


async def test_malformed_optional_responses_each_go_unknown_on_their_own(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {
        "fires": [fire("2026_QC_1")],
        "last_year": [],
        "raw": {
            "public:hotspots_last24hrs": [],
            "public:m3_polygons_current": {"features": None},
            "public:fdr_current_shp": "not JSON",
            "public:cwfif_national_prescribedfires": {"no": "features"},
        },
        "meteo_raw": {"hourly": "nope"},
    }
    entry = await set_up(hass)
    assert states(
        hass,
        entry,
        "total",
        "hotspots",
        "perimeter",
        "danger",
        "prescribed",
        "smoke_forecast",
        "fire_nearby",
        "fire_threat",
    ) == {
        "total": "1",
        "hotspots": "unknown",
        "perimeter": "unknown",
        "danger": "unknown",
        "prescribed": "unknown",
        "smoke_forecast": "unknown",
        "fire_nearby": "on",
        "fire_threat": "watch",
    }


async def test_device_classes_and_units(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1", size=120)], "last_year": [], "danger": [3]}
    entry = await set_up(hass)
    # Fire danger lists its levels, with the state values earlier versions used.
    assert states(hass, entry, "danger") == {"danger": "Very high"}
    assert attribute(hass, entry, "danger", "device_class") == "enum"
    assert attribute(hass, entry, "danger", "options") == ["Low", "Moderate", "High", "Very high", "Extreme"]
    # Areas are areas, reported in hectares as the agencies give them.
    for key in ("area", "qc_area"):
        assert attribute(hass, entry, key, "device_class") == "area"
        assert attribute(hass, entry, key, "unit_of_measurement") == "ha"
    assert states(hass, entry, "area") == {"area": "120"}


async def test_areas_stay_in_hectares_with_us_units(hass, servers, freezer):
    hass.config.units = US_CUSTOMARY_SYSTEM
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1", size=120)], "last_year": []}
    entry = await set_up(hass)
    assert attribute(hass, entry, "area", "unit_of_measurement") == "ha"
    assert states(hass, entry, "area") == {"area": "120"}
