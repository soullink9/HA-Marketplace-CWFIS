"""The diagnostics download: useful for a bug report, and nothing in it can reveal where Home is."""

from datetime import UTC, datetime
import json

from custom_components.cwfis.diagnostics import TO_REDACT, async_get_config_entry_diagnostics
from fakes import HOME, fire, set_up

DAY = datetime(2026, 10, 12, 15, tzinfo=UTC)


def keys_in(value):
    """Every dict key anywhere inside `value`."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield key
            yield from keys_in(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from keys_in(inner)


def redacted_values(value):
    """Every value stored under a key in TO_REDACT, anywhere inside `value`."""
    if isinstance(value, dict):
        for key, inner in value.items():
            if key in TO_REDACT:
                yield inner
            else:
                yield from redacted_values(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from redacted_values(inner)


async def test_diagnostics_hold_the_settings_data_and_requests_without_any_location(hass, servers, freezer):
    freezer.move_to(DAY)
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": [], "down": {"meteo"}}
    entry = await set_up(hass)
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["options"]["radius"] == 600.0
    assert diagnostics["last_update_success"] is True
    assert diagnostics["data"]["active"] == 1
    assert diagnostics["requests"]["public:cwfif_national_reportedfires"]["status"] == 200
    assert diagnostics["requests"]["open_meteo"]["error"] == "ClientError"

    assert set(keys_in(diagnostics)) & TO_REDACT, "the test data should hold location keys to redact"
    # None (nothing known) is left as it is; every real value is hidden.
    assert all(value in ("**REDACTED**", None) for value in redacted_values(diagnostics))
    text = json.dumps(diagnostics, default=str)
    for coordinate in HOME:
        assert str(coordinate) not in text
        assert str(round(coordinate, 2)) not in text
