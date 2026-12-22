"""Diagnostics download: the settings, what the last update found, and how each request to the servers went.

Settings → Devices & services → CWFIS → ⋮ → Download diagnostics. Attach the file to a bug report.

Nothing here may reveal where the user lives. Coordinates are redacted, and so are distances and bearings: fire
positions are public, so a few distances to known fires would pin down Home. Watch zones show only as their entity
IDs and names, which the user chose. The servers' responses themselves aren't kept (the fire layers run to
megabytes); `requests` records each one's HTTP status, size and error instead, which is what a bug report needs.
"""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .coordinator import CwfisConfigEntry

# Every key that holds, or could be used to work out, a location: anywhere in the data, at any depth.
TO_REDACT = {
    "latitude",
    "longitude",
    "lat",
    "lon",
    "distance",
    "distance_km",
    "bearing",
    "direction",
    "nearest_hotspot_km",
    "perimeter",
    "perimeter_km",
    "hours",  # an hourly forecast can be matched to its place on Open-Meteo's grid
}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: CwfisConfigEntry) -> dict[str, Any]:
    """Return the entry's settings and the coordinator's latest data, with every location detail redacted."""
    coordinator = entry.runtime_data
    return {
        "entry": {"title": entry.title, "version": entry.version, "minor_version": entry.minor_version},
        "options": async_redact_data(dict(entry.options), TO_REDACT),
        "last_update_success": coordinator.last_update_success,
        "requests": coordinator.last_requests,
        "data": async_redact_data(coordinator.data or {}, TO_REDACT),
    }
