"""The ready-made CWFIS dashboard: what the browser needs to build it, and how the browser gets it.

Settings → Dashboards → Add dashboard lists CWFIS under Community dashboards. Picking it saves a dashboard whose only
content is `strategy: custom:cwfis`: frontend/cwfis-dashboard.js then builds the cards each time it's opened, so new
zones, provinces and maps show up without editing anything.

Two read-only websocket commands answer the browser; every user who can see the entities may use them:

  cwfis/dashboard        the layout: which zones, provinces, maps and entities there are. It's worked out here rather
                         than in the browser because entity IDs can't be guessed: they follow the language Home
                         Assistant had when they were created, and people rename them.
  cwfis/dashboard/data   a subscription to what the dashboard's own card (frontend/cwfis-card.js) draws: the hourly
                         smoke forecast, lists of fires, and Canada's numbers. It's sent at once and after every
                         update. Most of it is too long for entity attributes, which Home Assistant would save to its
                         database, and it doesn't depend on which sensors are enabled or visible.
"""

from pathlib import Path
from typing import Any

from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.loader import async_get_integration

from .const import (
    CONF_LANGUAGE,
    CONF_MAP_FIRES,
    CONF_MAP_IMAGES,
    CONF_PM25,
    CONF_PROVINCES,
    CONF_WIND,
    DEFAULT_LANGUAGE,
    DEFAULT_MAP_FIRES,
    DOMAIN,
    MAPS,
    MAX_LISTED_FIRES,
)
from .coordinator import CwfisConfigEntry, CwfisData
from .entity import province_name
from .geo_location import marker_unique_id
from .helpers import Fire, air_quality, air_quality_scale, bearing, compass, fire_size, has_xy, km
from .texts import fire_label

FRONTEND_URL = f"/{DOMAIN}_frontend"
SCRIPTS = ["cwfis-dashboard.js", "cwfis-card.js"]  # the dashboard strategy, and the card it uses
SIGNAL_UPDATED = f"{DOMAIN}_dashboard_updated"  # there's new data for the dashboards that are open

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
    """Serve the dashboard's scripts, have every Home Assistant page load them, and answer their questions.

    Every Home Assistant with a user interface runs the frontend, which is set up before CWFIS ("after_dependencies"
    in manifest.json). It isn't a hard dependency, so the integration still works, without the dashboard, where
    there's no frontend.
    """
    websocket_api.async_register_command(hass, websocket_dashboard)
    websocket_api.async_register_command(hass, websocket_dashboard_data)
    if "frontend" not in hass.config.components:
        return
    version = (await async_get_integration(hass, DOMAIN)).version
    folder = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths([StaticPathConfig(FRONTEND_URL, str(folder), cache_headers=True)])
    # The version in the address makes browsers fetch the new scripts after an update. (So neither script imports the
    # other: that address would have no version.)
    for script in SCRIPTS:
        frontend.add_extra_js_url(hass, f"{FRONTEND_URL}/{script}?v={version}")


@callback
def follow_updates(hass: HomeAssistant, entry: CwfisConfigEntry) -> None:
    """Tell the open dashboards about this entry's data: now that it's set up, after every update, and when
    it's unloaded.

    The dashboards listen for the signal rather than to the coordinator itself, which is replaced whenever the entry
    reloads.
    """

    @callback
    def updated() -> None:
        async_dispatcher_send(hass, SIGNAL_UPDATED, entry)

    @callback
    def unloaded() -> None:
        async_dispatcher_send(hass, SIGNAL_UPDATED, None)

    entry.async_on_unload(entry.runtime_data.async_add_listener(updated))
    entry.async_on_unload(unloaded)
    updated()


@websocket_api.websocket_command({"type": f"{DOMAIN}/dashboard"})
@callback
def websocket_dashboard(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Answer with the dashboard's layout, or null while CWFIS isn't set up or its servers can't be reached."""
    entries: list[CwfisConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    connection.send_result(msg["id"], dashboard_layout(hass, entries[0]) if entries else None)


@websocket_api.websocket_command({"type": f"{DOMAIN}/dashboard/data"})
@callback
def websocket_dashboard_data(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the dashboard's data now (null while CWFIS isn't ready), and again after every update."""

    @callback
    def send(entry: CwfisConfigEntry | None) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], entry and dashboard_data(hass, entry)))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_UPDATED, send)
    connection.send_result(msg["id"])
    entries: list[CwfisConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    send(entries[0] if entries else None)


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
    # These two exist only with a sensor picked under Configure; the registry remembers them after it's cleared.
    needs = {"fire_upwind": CONF_WIND, "wildfire_smoke": CONF_PM25}
    national = entities({k: v for k, v in NATIONAL_ENTITIES.items() if k not in needs or options.get(needs[k])})
    maps = {
        key: found[f"map_{key}"]
        for key in options.get(CONF_MAP_IMAGES, [])
        if key in MAPS and (found := entities({f"map_{key}": "image"}))
    }
    return {
        "language": options.get(CONF_LANGUAGE, DEFAULT_LANGUAGE),
        "miles": entry.runtime_data.wording.miles,
        "markers": options.get(CONF_MAP_FIRES, DEFAULT_MAP_FIRES) != "none",
        "zones": zones,
        "national": national,
        "provinces": provinces,
        "maps": maps,
        "pm25": options.get(CONF_PM25),
    }


def dashboard_data(hass: HomeAssistant, entry: CwfisConfigEntry) -> dict[str, Any]:
    """What the dashboard's own card draws, from the last update. Sizes are in hectares and distances in km."""
    coordinator = entry.runtime_data
    data: CwfisData = coordinator.data
    registry = er.async_get(hass)
    scale = air_quality_scale(hass, entry.options)
    home = (hass.config.latitude, hass.config.longitude)

    def row(fire: Fire) -> dict[str, Any]:
        """One fire in a list. It's measured from Home unless it was already measured from a watch zone."""
        fire_id, distance, direction = fire["national_fire_id"], fire.get("distance"), fire.get("bearing")
        if distance is None and has_xy(fire["latitude"], fire["longitude"]):
            where = (*home, fire["latitude"], fire["longitude"])
            distance, direction = round(km(*where), 1), bearing(*where)
        marker = registry.async_get_entity_id("geo_location", DOMAIN, marker_unique_id(entry, fire_id))
        return {
            "fire": fire_label(fire_id) if fire_id else None,
            "stage": fire["stage_of_control_status"],
            "size": fire["fire_size"],
            "distance": distance,
            "direction": None if direction is None else compass(direction),
            "updated": fire["status_date"],
            "entity": marker,  # its map marker, if it has one
        }

    def smoke_hours(zone: dict[str, Any]) -> list[dict[str, Any]]:
        """A zone's forecast, hour by hour, with each hour's air quality level."""
        hours = []
        for time, pm25 in (zone["smoke"] or {}).get("hours", []):
            quality = air_quality(pm25, scale)
            hours.append({"time": time, "pm25": pm25, "level": quality["level"], "severity": quality["severity"]})
        return hours

    return {
        "season": {key: data[key] for key in ("active", "reported_today", "out", "total", "area")},
        "stages": {key: value for key, value in data["active_attrs"].items() if key != "by_province"},
        "last_year": data["last_year"],
        "provinces": [{"name": province_name(hass, code), **numbers} for code, numbers in data["provinces"].items()],
        "zones": {
            "zone.home" if zone_id == "home" else zone_id: {
                "count": len(zone["nearby"]),
                "area": round(sum(fire_size(fire) for fire in zone["nearby"])),
                "fires": [row(fire) for fire in zone["nearby"][:MAX_LISTED_FIRES]],
                "nearest": row(zone["nearest"]) if zone["nearest"] else None,
                "smoke": smoke_hours(zone),
            }
            for zone_id, zone in data["zones"].items()
        },
        # Canada-wide lists, largest first: this season's fires (out ones too), those still burning, and today's.
        "largest": [row(fire) for fire in data["largest"]],
        "largest_active": [
            row(fire) for fire in sorted(data["fires"].values(), key=fire_size, reverse=True)[:MAX_LISTED_FIRES]
        ],
        "new_today": None
        if data["new_today"] is None
        else [row(fire) for fire in sorted(data["new_today"], key=fire_size, reverse=True)[:MAX_LISTED_FIRES]],
    }
