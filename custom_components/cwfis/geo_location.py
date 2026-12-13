"""Map markers: one geo_location entity per active fire (shown by the built-in Map card).

Markers are created and removed as fires start and go out. Each has a unique ID, so it keeps its entity ID across
restarts and can be customised like any other entity; when its fire goes out it's removed from the entity registry
too, and at setup any marker left over from a fire that went out while Home Assistant was stopped is cleared, so no
orphaned entities pile up.
"""

from typing import Any

from homeassistant.components.geo_location import GeolocationEvent
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_MAP_FIRES, DEFAULT_MAP_FIRES, DOMAIN
from .coordinator import CwfisConfigEntry, CwfisCoordinator
from .helpers import Fire, fire_info

# Every marker reads the coordinator's data, so Home Assistant needn't limit how many update at once.
PARALLEL_UPDATES = 0


def marker_label(fire_id: str) -> str:
    """'2026_BC_2026_K71668' -> 'BC K71668'.

    The marker's name is "CWFIS <label>" (translations/en.json), which gives entity_id geo_location.cwfis_bc_k71668.
    """
    year, _, rest = fire_id.partition("_")
    return (rest.replace(f"_{year}_", "_") if rest else year).replace("_", " ")


async def async_setup_entry(
    hass: HomeAssistant, entry: CwfisConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Keep the set of marker entities in sync with the fires after every update."""
    coordinator = entry.runtime_data
    mode = entry.options.get(CONF_MAP_FIRES, DEFAULT_MAP_FIRES)  # "all", "nearby" or "none"
    registry = er.async_get(hass)
    markers: dict[str, FireMarker] = {}

    def wanted_fires() -> dict[str, Fire]:
        """The fires that should have a marker, by fire ID, as the Fires on map setting says."""
        data = coordinator.data
        if mode == "none":
            return {}
        fires: dict[str, Fire] = data["fires"]
        if mode == "all":
            return fires
        # "nearby": fires inside any zone's alert radius. The marker shows the fire as measured from Home
        # (data["fires"]), even when it's near another zone.
        return {
            fire["national_fire_id"]: fires[fire["national_fire_id"]]
            for zone in data["zones"].values()
            for fire in zone["nearby"]
        }

    def remove(marker: FireMarker) -> None:
        """Remove a marker, and its entity registry entry, which also takes the entity away."""
        if marker.entity_id and registry.async_get(marker.entity_id):
            registry.async_remove(marker.entity_id)
        else:  # not registered yet
            hass.async_create_task(marker.async_remove(force_remove=True))

    @callback
    def sync() -> None:
        """Add markers for new fires and remove markers for fires that are gone."""
        wanted = wanted_fires()
        for fire_id in markers.keys() - wanted.keys():
            remove(markers.pop(fire_id))
        new = [FireMarker(entry, fire_id) for fire_id in wanted.keys() - markers.keys()]
        markers.update((marker.fire_id, marker) for marker in new)
        async_add_entities(new)

    # Markers kept in the registry from before a restart whose fire has since gone out (or no longer qualifies).
    wanted_ids = {marker_unique_id(entry, fire_id) for fire_id in wanted_fires()}
    for registered in er.async_entries_for_config_entry(registry, entry.entry_id):
        if registered.domain == "geo_location" and registered.unique_id not in wanted_ids:
            registry.async_remove(registered.entity_id)

    sync()
    entry.async_on_unload(coordinator.async_add_listener(sync))


def marker_unique_id(entry: CwfisConfigEntry, fire_id: str) -> str:
    """A marker's unique ID: the config entry and the fire's national ID, which never changes."""
    return f"{entry.entry_id}_fire_{fire_id}"


class FireMarker(CoordinatorEntity[CwfisCoordinator], GeolocationEvent):
    """One active fire. Distance is measured from Home.

    Markers belong to no device: there can be hundreds, and they would crowd the CWFIS device page. The name comes
    from translations ("CWFIS {fire}"), and the icon from icons.json.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "fire_marker"
    _attr_source = DOMAIN  # lets a Map card show only these markers: geo_location_sources: [cwfis]
    _attr_unit_of_measurement = UnitOfLength.KILOMETERS

    def __init__(self, entry: CwfisConfigEntry, fire_id: str) -> None:
        """Keep a copy of this fire's data; it's refreshed on every update."""
        super().__init__(entry.runtime_data)
        self.fire_id = fire_id
        self._attr_unique_id = marker_unique_id(entry, fire_id)
        self._attr_translation_placeholders = {"fire": marker_label(fire_id)}
        self._fire: Fire = self.coordinator.data["fires"][fire_id]

    @callback
    def _handle_coordinator_update(self) -> None:
        """Pick up this fire's latest data."""
        # If the fire is gone, sync() above removes this marker; until then keep the last data.
        if fire := self.coordinator.data["fires"].get(self.fire_id):
            self._fire = fire
            super()._handle_coordinator_update()

    @property
    def latitude(self) -> float:
        """The fire's latitude."""
        return float(self._fire["latitude"])

    @property
    def longitude(self) -> float:
        """The fire's longitude."""
        return float(self._fire["longitude"])

    @property
    def distance(self) -> float:
        """Distance from Home in km (the marker's state)."""
        return float(self._fire["distance"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The fire's details, without the distance: it's already the entity's state."""
        return {k: v for k, v in fire_info(self._fire).items() if k != "distance_km"}
