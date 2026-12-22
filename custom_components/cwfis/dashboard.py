"""The ready-made CWFIS dashboard: what the browser needs to build it, and how the browser gets it.

Settings → Dashboards → Add dashboard lists CWFIS under Community dashboards. Picking it saves a dashboard whose only
content is `strategy: custom:cwfis`: frontend/cwfis-dashboard.js then builds the cards each time it's opened, so new
zones, provinces and maps show up without editing anything.

The script asks for its layout with the `cwfis/dashboard` websocket command. It's worked out here rather than in the
browser because entity IDs can't be guessed: they follow the language Home Assistant had when they were created, and
people rename them. Nothing in it changes anything, and every user who can see the entities may read it.
"""

from pathlib import Path
from typing import Any

from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration

from .const import (
    CONF_LANGUAGE,
    CONF_MAP_FIRES,
    CONF_MAP_IMAGES,
    CONF_PROVINCES,
    DEFAULT_LANGUAGE,
    DEFAULT_MAP_FIRES,
    DOMAIN,
    MAPS,
)
from .coordinator import CwfisConfigEntry
from .entity import province_name

FRONTEND_URL = f"/{DOMAIN}_frontend"
SCRIPT = "cwfis-dashboard.js"

# The entities the dashboard shows, as {key: platform}; the key is also the unique ID after the entry (and zone) ID.
ZONE_ENTITIES = {
    "fire_threat": "sensor",
    "smoke_impact": "sensor",
    "nearest": "sensor",
    "nearby": "sensor",
    "perimeter": "sensor",
    "hotspots": "sensor",
    "danger": "sensor",
    "prescribed": "sensor",
}
NATIONAL_ENTITIES = {
    "reported_today": "sensor",
    "active": "sensor",
    "out": "sensor",
    "total": "sensor",
    "area": "sensor",
    "fires_vs_last_year": "sensor",
    "area_vs_last_year": "sensor",
    "smoke_forecast": "sensor",
    "fire_upwind": "binary_sensor",
    "wildfire_smoke": "binary_sensor",
    "fire_alert": "event",
}
PROVINCE_ENTITIES = {"active": "sensor", "area": "sensor"}


async def async_setup_dashboard(hass: HomeAssistant) -> None:
    """Serve the dashboard's script, have every Home Assistant page load it, and answer its question.

    Every Home Assistant with a user interface runs the frontend, which is set up before CWFIS ("after_dependencies"
    in manifest.json). It isn't a hard dependency, so the integration still works, without the dashboard, where
    there's no frontend.
    """
    websocket_api.async_register_command(hass, websocket_dashboard)
    if "frontend" not in hass.config.components:
        return
    version = (await async_get_integration(hass, DOMAIN)).version
    folder = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths([StaticPathConfig(FRONTEND_URL, str(folder), cache_headers=True)])
    # The version in the address makes browsers fetch the new script after an update.
    frontend.add_extra_js_url(hass, f"{FRONTEND_URL}/{SCRIPT}?v={version}")


@websocket_api.websocket_command({"type": f"{DOMAIN}/dashboard"})
@callback
def websocket_dashboard(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Answer with the dashboard's layout, or null while CWFIS isn't set up or its servers can't be reached."""
    entries: list[CwfisConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    connection.send_result(msg["id"], dashboard_layout(hass, entries[0]) if entries else None)


def dashboard_layout(hass: HomeAssistant, entry: CwfisConfigEntry) -> dict[str, Any]:
    """The zones, provinces and maps to show, each with the entity IDs of whatever is enabled."""
    registry = er.async_get(hass)
    options = entry.options

    def entities(keys: dict[str, str], prefix: str = "") -> dict[str, str]:
        """{key: entity ID} for those of `keys` that exist and are neither disabled nor hidden."""
        found = {}
        for key, platform in keys.items():
            entity_id = registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{prefix}{key}")
            registered = registry.async_get(entity_id) if entity_id else None
            if registered and not registered.disabled and not registered.hidden:
                found[key] = registered.entity_id
        return found

    zones = [
        {
            "name": hass.config.location_name if zone_id == "home" else zone["name"],
            "zone": "zone.home" if zone_id == "home" else zone_id,
            "entities": entities(ZONE_ENTITIES, "" if zone_id == "home" else f"{zone_id}_"),
        }
        for zone_id, zone in entry.runtime_data.data["zones"].items()
    ]
    provinces = [
        {"name": province_name(hass, code), "entities": entities(PROVINCE_ENTITIES, f"{code.lower()}_")}
        for code in options.get(CONF_PROVINCES, [])
    ]
    maps = entities({f"map_{key}": "image" for key in MAPS if key in options.get(CONF_MAP_IMAGES, [])})
    return {
        "language": options.get(CONF_LANGUAGE, DEFAULT_LANGUAGE),
        "miles": entry.runtime_data.wording.miles,
        "markers": options.get(CONF_MAP_FIRES, DEFAULT_MAP_FIRES) != "none",
        "zones": zones,
        "national": entities(NATIONAL_ENTITIES),
        "provinces": provinces,
        "maps": list(maps.values()),
    }
