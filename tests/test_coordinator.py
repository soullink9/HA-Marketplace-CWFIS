"""How the integration talks to the servers: rounded locations, no redirects, JSON only, size limits."""

from datetime import UTC, datetime

from homeassistant.config_entries import ConfigEntryState

from custom_components.cwfis.const import LEGACY_WFS, MAX_FORECAST_BYTES, OPEN_METEO_URL
from fakes import HOME, Response, fire, forecast, set_up, states

DAY = datetime(2026, 10, 12, 15, tzinfo=UTC)


async def test_only_a_rounded_location_leaves_home_assistant(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": [], "meteo": forecast(DAY, [5.0] * 72)}
    await set_up(hass)
    lat, lon = round(HOME[0], 2), round(HOME[1], 2)

    meteo = servers.requests_to(OPEN_METEO_URL)
    assert {"latitude": str(lat), "longitude": str(lon)}.items() <= meteo[0].items()
    assert servers.requests_to(LEGACY_WFS), "the zone searches were made"
    for request in (*meteo, *servers.requests_to(LEGACY_WFS)):
        text = str(request)
        for exact in HOME:
            assert str(exact) not in text, f"the exact location was sent: {text}"


async def test_the_search_box_still_covers_the_whole_radius(hass, servers, freezer):
    """The box is widened by the rounding, so a fire at the edge of the radius around the exact spot is inside."""
    freezer.move_to(DAY)
    servers.data = {"fires": [], "last_year": []}
    await set_up(hass, {"radius": 100.0})
    home_box = next(r["BBOX"] for r in servers.requests_to(LEGACY_WFS) if r["TYPENAME"] == "public:hotspots_last24hrs")
    west, south, east, north = (float(part) for part in home_box.split(",")[:4])
    reach = 100 / 111  # degrees of latitude in 100 km
    assert south <= HOME[0] - reach and north >= HOME[0] + reach


async def test_a_redirect_is_not_followed(hass, servers, freezer):
    freezer.move_to(DAY)
    redirect = Response(b"", status=301)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": [], "raw": {"public:hotspots_last24hrs": redirect}}
    entry = await set_up(hass)
    assert states(hass, entry, "hotspots") == {"hotspots": "unknown"}
    assert entry.runtime_data.last_requests["public:hotspots_last24hrs"]["status"] == 301


async def test_a_redirect_of_the_main_request_retries_later(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [], "raw": {"public:cwfif_national_reportedfires": Response(b"", status=302)}}
    entry = await set_up(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_a_response_that_isnt_json_is_refused(hass, servers, freezer):
    freezer.move_to(DAY)
    page = Response(b'{"features": []}', content_type="text/html")  # JSON-looking, but labelled as a web page
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": [], "raw": {"public:hotspots_last24hrs": page}}
    entry = await set_up(hass)
    assert states(hass, entry, "hotspots") == {"hotspots": "unknown"}
    assert "isn't JSON" in entry.runtime_data.last_requests["public:hotspots_last24hrs"]["error"]


async def test_an_oversized_forecast_is_refused(hass, servers, freezer):
    freezer.move_to(DAY)
    huge = forecast(DAY, [5.0] * 72)
    huge["padding"] = "x" * MAX_FORECAST_BYTES
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": [], "meteo_raw": huge}
    entry = await set_up(hass)
    assert states(hass, entry, "smoke_forecast") == {"smoke_forecast": "unknown"}
    assert "larger than" in entry.runtime_data.last_requests["open_meteo"]["error"]


async def test_a_server_error_is_logged_without_the_address(hass, servers, freezer, caplog):
    freezer.move_to(DAY)
    servers.data = {
        "fires": [fire("2026_QC_1")],
        "last_year": [],
        "raw": {"public:hotspots_last24hrs": Response(b"oops", status=500)},
    }
    caplog.set_level("DEBUG", logger="custom_components.cwfis")
    await set_up(hass)
    assert "Optional CWFIS request failed: HTTP 500" in caplog.text
    assert "BBOX" not in caplog.text
