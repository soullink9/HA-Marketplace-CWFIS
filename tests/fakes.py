"""The fake CWFIS and Open-Meteo servers, the test data builders, and setting the integration up.

The servers are faked at the HTTP layer (aioclient_mock), so the integration runs exactly as it does in Home
Assistant, only without the network. FakeServers.data says what they answer; a test changes it between updates.

Home is a different random point on every run, and every fire, zone, hotspot and perimeter is placed relative to
it, so the results never depend on one real place. The seed is printed in pytest's header; set CWFIS_TEST_SEED to
replay a run.
"""

from datetime import timedelta
import json
import os
import random
import re

import aiohttp
from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE, EVENT_STATE_CHANGED
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse
from yarl import URL

from custom_components.cwfis.const import CWFIF_WFS, DOMAIN, LEGACY_WFS, LEGACY_WMS, OPEN_METEO_URL

SEED = int(os.environ.get("CWFIS_TEST_SEED", random.randrange(1_000_000)))
_place = random.Random(SEED)
# Five decimals (about a metre), so the tests can see that only a rounded location leaves Home Assistant.
HOME = (round(_place.uniform(42, 52), 5), round(_place.uniform(-120, -62), 5))
ENTRY_ID = "E"
FIRE_ALERT = "event.cwfis_fire_alert"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 100  # enough of a PNG for the integration's checks


def near(dlat, dlon):
    """The point `dlat` degrees north and `dlon` degrees east of Home, as (lat, lon)."""
    return round(HOME[0] + dlat, 4), round(HOME[1] + dlon, 4)


# The usual spot for a test fire: about 555 km north of Home, inside the 600 km alert radius set in OPTIONS.
FIRE_LAT, FIRE_LON = near(4.98, 0.21)

OPTIONS = {
    "radius": 600.0,
    "smoke_radius": 1500.0,
    "zones": ["zone.cottage"],
    "wind_entity": "sensor.wind",
    "pm25_entity": "sensor.pm25",
    "pm25_threshold": 35.0,
    "map_fires": "all",
    "provinces": ["QC", "ON"],
    "map_images": ["fire_danger", "fire_danger_tomorrow"],
}


def perimeter(*corners):
    """GeoJSON (lon, lat) corners of a fire perimeter, from (dlat, dlon) offsets from Home."""
    return [[near(dlat, dlon)[1], near(dlat, dlon)[0]] for dlat, dlon in corners]


def fire(fire_id, stage="OC", size=10, lat=FIRE_LAT, lon=FIRE_LON, agency="QC", year=2026, **extra):
    """One reported-fire record as CWFIS returns it (`extra` adds or replaces fields)."""
    record = dict(
        national_fire_id=fire_id,
        agency_code=agency,
        stage_of_control_status=stage,
        fire_size=size,
        latitude=lat,
        longitude=lon,
        status_date="2026-10-12T10:00:00Z",
        fire_year=year,
    )
    return record | extra


def forecast(start, values):
    """Open-Meteo style hourly PM2.5 forecast starting at `start`."""
    times = [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(len(values))]
    return {"hourly": {"time": times, "pm2_5": values}}


class Response(AiohttpClientMockResponse):
    """A server's answer. A dict or list is sent as JSON (NaN and Infinity included, as a misbehaving server
    might send them), bytes and text as they are."""

    def __init__(self, body, content_type="application/json", status=200, content_length=None):
        """Build the response; content_length stands in for the Content-Length header when given."""
        if isinstance(body, bytes):
            raw = body
        elif isinstance(body, str):
            raw = body.encode()
        else:
            raw = json.dumps(body).encode()
        super().__init__("get", URL("https://fake.invalid"), status=status, response=raw)
        self._headers["content-type"] = content_type
        self.content_length = content_length


def features(rows):
    """A WFS feature collection with one feature per row of properties."""
    return Response({"features": [{"properties": row} for row in rows]})


def server_filter(fires, cql):
    """Mimic GeoServer's fire_year / stage filter closely enough for the integration's queries."""
    years = [int(y) for y in re.findall(r"fire_year=(\d+)", cql)]
    holdovers = "<>'EX'" in cql
    return [
        f
        for f in fires
        if not years or f.get("fire_year") in years or (holdovers and f.get("stage_of_control_status") != "EX")
    ]


class FakeServers:
    """CWFIS's two GeoServers and Open-Meteo, answering from `data`:

    fires, last_year, burns, hotspots, perimeters, danger: what each layer holds (last_year None: that query fails)
    meteo: the forecast; meteo_raw: a forecast response exactly as given, however malformed
    raw: {layer: response body exactly as given}; map: (body, content type[, status[, content length]])
    down: servers or queries that fail: "main" (reported fires), "known" (fires known at midnight), "meteo", or a
    layer name. A fire with "_new": True wasn't known at midnight.
    """

    def __init__(self, aioclient_mock):
        """Answer every request to the four addresses the integration uses."""
        self.data: dict = {}
        self.mock = aioclient_mock
        for url in (CWFIF_WFS, LEGACY_WFS, LEGACY_WMS, OPEN_METEO_URL):
            aioclient_mock.get(url, side_effect=self._answer)

    def requests_to(self, url):
        """The query parameters of every request made to `url` so far."""
        return [dict(called.query) for _, called, _, _ in self.mock.mock_calls if str(called).startswith(url)]

    async def _answer(self, method, url, data):
        """The response to one request."""
        params, scenario = url.query, self.data
        down = scenario.get("down", set())
        if str(url).startswith(OPEN_METEO_URL):
            if "meteo" in down:
                raise aiohttp.ClientError("forecast server down")
            if "meteo_raw" in scenario:
                return Response(scenario["meteo_raw"])
            return Response(scenario.get("meteo", {"hourly": {"time": [], "pm2_5": []}}))
        if str(url).startswith(LEGACY_WMS):
            return Response(*scenario.get("map", (PNG, "image/png")))

        layer, cql = params.get("TYPENAMES") or params.get("TYPENAME"), params.get("CQL_FILTER", "")
        if layer in down or ("main" in down and layer.endswith("reportedfires")):
            raise aiohttp.ClientError(f"{layer} down")
        if layer in scenario.get("raw", {}):  # a response exactly as given, however malformed
            raw = scenario["raw"][layer]
            return raw if isinstance(raw, Response) else Response(raw)
        if layer.endswith("reportedfires"):
            if "BEFORE" in cql:
                if "known" in down and params.get("PROPERTYNAME") == "national_fire_id":
                    raise aiohttp.ClientError("known-at-midnight query down")
                if f"fire_year={dt_util.now().year - 1} " in cql:  # last-year comparison
                    if scenario.get("last_year") is None:
                        raise aiohttp.ClientError("last-year query down")
                    return features(scenario["last_year"])
                # "Known at midnight": every fire except the ones flagged as new today.
                return features(server_filter([f for f in scenario["fires"] if not f.get("_new")], cql))
            return features(server_filter(scenario["fires"], cql))
        if layer.endswith("prescribedfires"):
            return features(scenario.get("burns", []))
        if layer == "public:hotspots_last24hrs":
            return features(scenario.get("hotspots", []))
        if layer == "public:m3_polygons_current":
            return Response({"features": scenario.get("perimeters", [])})
        if layer == "public:fdr_current_shp":
            return features([{"GRIDCODE": code} for code in scenario.get("danger", [])])
        raise AssertionError(f"unexpected layer {layer}")


async def set_up(hass: HomeAssistant, options=None, enable_all=True) -> MockConfigEntry:
    """Add the integration with OPTIONS (changed by `options`) and set it up, as Home Assistant does.

    The Prescribed burns sensors start disabled on a new install. Unless `enable_all` is False, they're registered
    enabled first (as if the user had turned them on), so tests can read them.
    """
    entry = MockConfigEntry(domain=DOMAIN, title="CWFIS", entry_id=ENTRY_ID, options={**OPTIONS, **(options or {})})
    entry.add_to_hass(hass)
    if enable_all:
        registry = er.async_get(hass)
        zones = [("", "")] + [
            (f"{zone_id}_", f"_{hass.states.get(zone_id).name.lower()}")
            for zone_id in entry.options.get("zones", [])
            if hass.states.get(zone_id)
        ]
        for prefix, suffix in zones:
            registry.async_get_or_create(
                "sensor",
                DOMAIN,
                f"{ENTRY_ID}_{prefix}prescribed",
                config_entry=entry,
                suggested_object_id=f"cwfis_prescribed_burns_nearby{suffix}",
            )
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def update(hass: HomeAssistant, entry, servers, freezer, when, data):
    """Move the clock to `when`, have the servers answer `data`, and run one update."""
    freezer.move_to(when)
    servers.data = data
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def restart(hass: HomeAssistant, entry, servers, freezer, when, data):
    """Stop and start the integration as a Home Assistant restart would: saved data is written, then read back."""
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)  # Home Assistant writes pending saves on shutdown
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(entry.entry_id)
    freezer.move_to(when)
    servers.data = data
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def entity_ids(hass: HomeAssistant, entry) -> dict[str, str]:
    """{unique ID without the entry ID: entity ID} for every entity the entry registered."""
    registry = er.async_get(hass)
    return {
        entity.unique_id.removeprefix(f"{entry.entry_id}_"): entity.entity_id
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
    }


def states(hass: HomeAssistant, entry, *keys) -> dict[str, str]:
    """{key: state} for the entities with these unique IDs (without the entry ID)."""
    ids = entity_ids(hass, entry)
    return {key: hass.states.get(ids[key]).state for key in keys}


def attribute(hass: HomeAssistant, entry, key, name):
    """One attribute of the entity with unique ID `key` (without the entry ID)."""
    return hass.states.get(entity_ids(hass, entry)[key]).attributes.get(name)


def record_alerts(hass: HomeAssistant) -> list:
    """A list that collects (event type, fire ID) for every Fire alert event from now on."""
    alerts = []

    def collect(event):
        new = event.data["new_state"]
        if event.data["entity_id"] == FIRE_ALERT and new is not None and new.attributes.get("event_type"):
            alerts.append((new.attributes["event_type"], new.attributes["fire"]))

    hass.bus.async_listen(EVENT_STATE_CHANGED, collect)
    return alerts
