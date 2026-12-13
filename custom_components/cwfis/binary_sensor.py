"""Binary sensors: fire within alert radius, fire upwind, wildfire smoke."""

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    CONF_PM25,
    CONF_PM25_THRESHOLD,
    CONF_RADIUS,
    CONF_WIND,
    DEFAULT_PM25,
    DEFAULT_RADIUS,
    MAX_LISTED_FIRES,
    UPWIND_SPREAD,
)
from .coordinator import CwfisConfigEntry, CwfisCoordinator
from .entity import CwfisEntity, WatchingEntity
from .helpers import Fire, fire_info, state_as_float

# Every entity reads the coordinator's data, so Home Assistant needn't limit how many update at once.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: CwfisConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """One "Fire within alert radius" per zone; upwind/smoke only when their source sensors are set."""
    opts = entry.options
    entities: list[BinarySensorEntity] = [FireNearby(entry, zone) for zone in entry.runtime_data.data["zones"]]
    if wind := opts.get(CONF_WIND):
        entities.append(FireUpwind(entry, wind))
    if pm25 := opts.get(CONF_PM25):
        entities.append(WildfireSmoke(entry, pm25, wind, opts.get(CONF_PM25_THRESHOLD, DEFAULT_PM25)))
    async_add_entities(entities)


def upwind_fires(hass: HomeAssistant, coordinator: CwfisCoordinator, wind_entity: str) -> list[Fire] | None:
    """Fires within the smoke radius that lie in the direction the wind is blowing FROM.

    Returns None when the wind sensor has no usable value.
    """
    wind = state_as_float(hass, wind_entity)
    if wind is None:
        return None
    # Smallest angle between the fire's bearing and the wind direction, in 0-180°.
    pool: list[Fire] = coordinator.data["smoke_pool"]
    return [f for f in pool if abs((f["bearing"] - wind + 180) % 360 - 180) <= UPWIND_SPREAD]


class FireNearby(CwfisEntity, BinarySensorEntity):
    """On when an agency-reported active fire is inside a zone's alert radius.

    Deliberately has no device class: it's a plain On/Off, not a "Safe/Unsafe" safety state.
    """

    def __init__(self, entry: CwfisConfigEntry, zone: str) -> None:
        """Remember the alert radius so it can be shown as an attribute."""
        super().__init__(entry, "fire_nearby", zone)
        self._radius = entry.options.get(CONF_RADIUS, DEFAULT_RADIUS)

    @property
    def is_on(self) -> bool:
        """On while at least one active fire is inside the alert radius."""
        return bool(self.zone_data["nearby"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Why it's on: radius, how many fires are inside it, and the nearest one."""
        nearby = self.zone_data["nearby"]
        return {
            "alert_radius_km": self._radius,
            "fires_in_radius": len(nearby),
            "nearest_fire": nearby[0]["national_fire_id"] if nearby else None,
            "nearest_distance_km": nearby[0]["distance"] if nearby else None,
        }


class FireUpwind(WatchingEntity, BinarySensorEntity):
    """On when a fire within the smoke radius is upwind of Home (smoke likely drifting your way)."""

    _attr_device_class = BinarySensorDeviceClass.SMOKE

    def __init__(self, entry: CwfisConfigEntry, wind: str) -> None:
        """Watch the wind sensor so the state updates as soon as the wind changes."""
        super().__init__(entry, "fire_upwind")
        self._wind = wind
        self._watch = [wind]

    @property
    def is_on(self) -> bool | None:
        """True if any fire in the smoke radius is upwind."""
        fires = upwind_fires(self.hass, self.coordinator, self._wind)
        return None if fires is None else bool(fires)  # None -> "unknown" while wind is unavailable

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The upwind fires (nearest first)."""
        fires = upwind_fires(self.hass, self.coordinator, self._wind) or []
        return {"fires": [fire_info(f) for f in fires[:MAX_LISTED_FIRES]]}


class WildfireSmoke(WatchingEntity, BinarySensorEntity):
    """On when measured PM2.5 is high AND a likely fire source exists.

    The source is an upwind fire if a wind sensor is configured, otherwise any fire in the smoke radius.
    """

    _attr_device_class = BinarySensorDeviceClass.SMOKE

    def __init__(self, entry: CwfisConfigEntry, pm25: str, wind: str | None, threshold: float) -> None:
        """Watch the PM2.5 sensor (and wind sensor, if any)."""
        super().__init__(entry, "wildfire_smoke")
        self._pm25, self._wind, self._threshold = pm25, wind, threshold
        self._watch = [e for e in (pm25, wind) if e]

    def _sources(self) -> list[Fire] | None:
        """Fires that could be causing the smoke (None while the wind is unknown)."""
        if self._wind:
            return upwind_fires(self.hass, self.coordinator, self._wind)
        pool: list[Fire] = self.coordinator.data["smoke_pool"]
        return pool

    @property
    def is_on(self) -> bool | None:
        """True when PM2.5 is at/above the threshold and a likely source exists."""
        pm25, sources = state_as_float(self.hass, self._pm25), self._sources()
        if pm25 is None or sources is None:
            return None  # "unknown" while a source sensor is unavailable
        return pm25 >= self._threshold and bool(sources)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The PM2.5 reading and threshold, and the nearest fires that could be causing the smoke."""
        return {
            "pm25": state_as_float(self.hass, self._pm25),
            "threshold": self._threshold,
            "likely_sources": [fire_info(f) for f in (self._sources() or [])[:5]],
        }
