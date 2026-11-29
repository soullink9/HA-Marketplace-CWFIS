"""Map images: only a real PNG within the size limit is shown, and only GeoServer's own message is logged."""

from datetime import UTC, datetime

from homeassistant.components.image import async_get_image
from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.cwfis import image
from custom_components.cwfis.const import MAX_MAP_BYTES
from fakes import PNG, set_up

DAY = datetime(2026, 10, 12, 15, tzinfo=UTC)
BIG = MAX_MAP_BYTES + 1


async def test_a_png_is_shown(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [], "last_year": [], "map": (PNG, "image/png")}
    await set_up(hass)
    for entity_id in ("image.cwfis_fire_danger_map", "image.cwfis_fire_danger_forecast_map_tomorrow"):
        picture = await async_get_image(hass, entity_id)
        assert (picture.content_type, picture.content) == ("image/png", PNG)
    # Tomorrow's forecast layer is named by date.
    layers = [
        request["LAYERS"] for request in servers.requests_to("https://cwfis.cfs.nrcan.gc.ca/geoserver/public/wms")
    ]
    assert any("public:fdr20261013xf" in layer for layer in layers)


@pytest.mark.parametrize(
    "response",
    [
        (b"<html>hi</html>", "image/png"),  # HTML labelled image/png
        (PNG, "image/svg+xml"),  # another image type
        (PNG, "image/png", 200, BIG),  # too large, by its Content-Length
        (PNG + b"\0" * BIG, "image/png"),  # too large, without a Content-Length
        (b"<ServiceException>Bad layer</ServiceException>", "text/xml", 500),  # a server error
        (PNG, "image/png", 302),  # a redirect isn't followed
    ],
    ids=["html", "svg", "too-large-by-header", "too-large", "server-error", "redirect"],
)
async def test_anything_else_is_no_picture(hass, servers, freezer, response):
    freezer.move_to(DAY)
    servers.data = {"fires": [], "last_year": [], "map": response}
    await set_up(hass)
    with pytest.raises(HomeAssistantError):
        await async_get_image(hass, "image.cwfis_fire_danger_map")


def test_only_geoservers_message_is_logged_short_and_plain():
    message = image.server_errors(
        b"<ServiceException code='x'>Layer <b>bad</b>\x1b[31m\n  gone</ServiceException>" + b"A" * 1000
    )
    assert message == "Layer bbad/b[31m gone"
    long = image.server_errors(b"<ServiceException>" + b"x" * 5000 + b"</ServiceException>")
    assert len(long) == image.MAX_ERROR_TEXT
