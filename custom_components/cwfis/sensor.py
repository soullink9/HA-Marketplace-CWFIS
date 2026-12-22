"""Sensors: national summary, season comparison, smoke forecast, provinces, per-zone proximity and local impact."""

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfArea, UnitOfDensity, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import (
    CA_AQHI,
    CONF_AQ_SCALE,
    CONF_DANGER_DISTANCE,
    CONF_PM25,
    CONF_PROVINCES,
    CONF_WARNING_DISTANCE,
    DANGER_LEVELS,
    DEFAULT_AQ_SCALE,
    DEFAULT_DANGER_DISTANCE,
    DEFAULT_WARNING_DISTANCE,
    FIRE_THREAT,
    MAX_LISTED_FIRES,
    US_AQI,
)
from .coordinator import CwfisConfigEntry
from .entity import CwfisEntity, WatchingEntity
from .helpers import air_quality, fire_info, fire_threat, state_as_float

# Every entity reads the coordinator's data, so Home Assistant needn't limit how many update at once.
PARALLEL_UPDATES = 0

MEASUREMENT = SensorStateClass.MEASUREMENT
KM, DISTANCE = UnitOfLength.KILOMETERS, SensorDeviceClass.DISTANCE
HA, AREA = UnitOfArea.HECTARES, SensorDeviceClass.AREA

# One row of the tables below: unit, device class, state class.
type Spec = tuple[str | None, SensorDeviceClass | None, SensorStateClass | None]

# Sensor tables: key -> (unit, device class, state class). Names and icons are in translations/en.json and
# icons.json under the same key (with "_province" or "_zone" added for those sensors).
# National sensors read coordinator.data[key]; attributes come from coordinator.data[f"{key}_attrs"].
NATIONAL: dict[str, Spec] = {
    "reported_today": ("fires", None, MEASUREMENT),
    "active": ("fires", None, MEASUREMENT),
    "out": ("fires", None, MEASUREMENT),
    "total": ("fires", None, MEASUREMENT),
    "area": (HA, AREA, MEASUREMENT),
    "fires_vs_last_year": (PERCENTAGE, None, MEASUREMENT),
    "area_vs_last_year": (PERCENTAGE, None, MEASUREMENT),
    "smoke_forecast": (UnitOfDensity.MICROGRAMS_PER_CUBIC_METER, SensorDeviceClass.PM25, MEASUREMENT),
}
# One pair per province picked under Configure -> Province sensors.
PROVINCE: dict[str, Spec] = {
    "active": ("fires", None, MEASUREMENT),
    "area": (HA, AREA, MEASUREMENT),
}
# Per-zone sensors that start disabled on a new install (Settings → Entities turns them on).
DISABLED_BY_DEFAULT = {"prescribed"}
# One set for Home and for every extra watch zone.
PER_ZONE: dict[str, Spec] = {
    "nearest": (KM, DISTANCE, MEASUREMENT),
    "nearby": ("fires", None, MEASUREMENT),
    "perimeter": (KM, DISTANCE, MEASUREMENT),
    "hotspots": ("hotspots", None, MEASUREMENT),
    "prescribed": ("burns", None, MEASUREMENT),
    "danger": (None, SensorDeviceClass.ENUM, None),  # one of DANGER_LEVELS: Low ... Extreme
}


async def async_setup_entry(
    hass: HomeAssistant, entry: CwfisConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Create national, province and per-zone sensors, and each zone's Smoke impact and Fire threat."""
    entities: list[SensorEntity] = [NationalSensor(entry, key) for key in NATIONAL]
    for code in entry.options.get(CONF_PROVINCES, []):
        entities += [ProvinceSensor(entry, key, code) for key in PROVINCE]
    scale = entry.options.get(CONF_AQ_SCALE, DEFAULT_AQ_SCALE)
    if scale == "auto":  # Canada's AQHI for a Home in Canada, the US AQI anywhere else
        scale = "ca_aqhi" if hass.config.country == "CA" else "us_aqi"
    for zone in entry.runtime_data.data["zones"]:
        entities += [ZoneSensor(entry, key, zone) for key in PER_ZONE]
        entities += [SmokeImpact(entry, zone, scale), FireThreat(entry, zone)]
    async_add_entities(entities)


class CwfisSensor(CwfisEntity, SensorEntity):
    """Common setup: unpack one row of the tables above."""

    def __init__(self, entry: CwfisConfigEntry, key: str, spec: Spec, **where: str) -> None:
        """Apply the unit, device class and state class from the table row."""
        unit, self._attr_device_class, self._attr_state_class = spec
        super().__init__(entry, key, **where)
        self._attr_native_unit_of_measurement = unit
        if self._attr_device_class is DISTANCE:
            # Fire positions are reported to about 100 m; whole kilometres or miles are easier to read. Anyone can
            # pick more decimals in the entity's settings.
            self._attr_suggested_display_precision = 0
        if self._attr_device_class is AREA:
            # Fire agencies report hectares. Without this, Home Assistant would switch US-unit installs to acres,
            # changing the numbers people already use; anyone can still pick acres in the entity's settings.
            self._attr_suggested_unit_of_measurement = unit
            self._attr_suggested_display_precision = 0  # whole hectares, as the season totals are counted
        elif self._attr_device_class is SensorDeviceClass.ENUM:
            # Fire danger's state values stay the ones earlier versions used ("Very high", not "very_high").
            self._attr_options = list(DANGER_LEVELS)


class NationalSensor(CwfisSensor):
    """Canada-wide numbers (not tied to a zone)."""

    def __init__(self, entry: CwfisConfigEntry, key: str) -> None:
        """Create the national sensor for `key`, from its row in NATIONAL."""
        super().__init__(entry, key, NATIONAL[key])

    @property
    def available(self) -> bool:
        """Available whenever the last update worked (a national number isn't tied to a zone)."""
        return self.coordinator.last_update_success  # no zone involved

    @property
    def native_value(self) -> float | None:
        """The national number, as calculated by the coordinator."""
        value: float | None = self.coordinator.data[self._key]
        return value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Its details from the coordinator (the "<key>_attrs" entry), if it has any."""
        attributes: dict[str, Any] | None = self.coordinator.data.get(f"{self._key}_attrs")
        return attributes


class ProvinceSensor(CwfisSensor):
    """Active fires or area burned for one reporting agency."""

    def __init__(self, entry: CwfisConfigEntry, key: str, code: str) -> None:
        """Create the sensor for `key` (from PROVINCE) for one reporting agency's code."""
        super().__init__(entry, key, PROVINCE[key], province=code)

    @property
    def available(self) -> bool:
        """Available whenever the last update worked (a province number isn't tied to a zone)."""
        return self.coordinator.last_update_success  # no zone involved

    @property
    def native_value(self) -> int:
        """This agency's number. An agency with no fires this season isn't in the data at all, so that's 0."""
        count: int = self.coordinator.data["provinces"].get(self._province, {}).get(self._key, 0)
        return count


class ZoneSensor(CwfisSensor):
    """Proximity numbers for Home or one extra watch zone."""

    def __init__(self, entry: CwfisConfigEntry, key: str, zone: str) -> None:
        """Create the sensor for `key` (from PER_ZONE) for Home or one watch zone."""
        super().__init__(entry, key, PER_ZONE[key], zone=zone)
        # Less used: prescribed burns never feed alerts or Fire threat. Users who want them turn them on.
        self._attr_entity_registry_enabled_default = key not in DISABLED_BY_DEFAULT

    @property
    def native_value(self) -> str | float | None:
        """Distance, count or rating for this zone."""
        value = self.zone_data[self._key]
        if self._key == "nearest":
            return value["distance"] if value else None  # None when there are no fires at all
        if self._key == "nearby":
            return len(value)
        result: str | float | None = value
        return result

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Details of the nearest fire, or the list of fires inside the radius."""
        if self._key == "nearest" and self.zone_data["nearest"]:
            return fire_info(self.zone_data["nearest"])
        if self._key == "nearby":
            return {"fires": [fire_info(f) for f in self.zone_data["nearby"][:MAX_LISTED_FIRES]]}
        return None


class SmokeImpact(WatchingEntity, SensorEntity):
    """How smoky the air is or will be at a zone, as a US AQI or Canadian AQHI level with advice.

    The state is the worse of "now" and the forecast peak over the next 24 hours, so it gives warning before smoke
    arrives. "Now" is your own PM2.5 sensor for Home when one is set, otherwise the forecast for the current hour.
    """

    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, entry: CwfisConfigEntry, zone: str, scale: str) -> None:
        """Use the given scale's levels; watch the PM2.5 sensor for Home so the level follows it straight away."""
        super().__init__(entry, "smoke_impact", zone)
        self._scale = scale
        self._attr_options = [level[0] for level in (CA_AQHI if scale == "ca_aqhi" else US_AQI)]
        self._pm25 = entry.options.get(CONF_PM25) if zone == "home" else None
        self._watch = [self._pm25] if self._pm25 else []

    def _assess(self) -> dict[str, Any] | None:
        """The level details for now and the next 24 hours, or None when there's nothing to go on."""
        forecast = self.zone_data["smoke"] or {}
        measured = state_as_float(self.hass, self._pm25) if self._pm25 else None
        now = measured if measured is not None else forecast.get("now")
        readings = [pm for pm in (now, forecast.get("max_24h")) if pm is not None]
        if not readings:
            return None
        worst = air_quality(max(readings), self._scale)
        return {
            **worst,
            "now": air_quality(now, self._scale) if now is not None else None,
            "pm25_now": now,
            "pm25_now_source": "sensor" if measured is not None else "forecast",
            "pm25_max_24h": forecast.get("max_24h"),
            "peak_time_24h": forecast.get("peak_time_24h"),
        }

    @property
    def native_value(self) -> str | None:
        """The worse level of now and the next 24 hours."""
        assessment = self._assess()
        return str(assessment["level"]) if assessment else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The index, what to do, when it's worst, and the PM2.5 readings behind it."""
        a = self._assess()
        if a is None:
            return {"scale": self._scale}
        wording = self.coordinator.wording
        peak_time = dt_util.parse_datetime(a["peak_time_24h"]) if a["peak_time_24h"] else None
        return {
            "scale": self._scale,
            "index": a["index"],
            "severity": a["severity"],
            "advice": wording.text(f"advice_{a['level']}"),
            "summary": wording.smoke_summary(a["pm25_now"], a["pm25_max_24h"], peak_time),
            "level_now": a["now"] and a["now"]["level"],
            "pm25_now": a["pm25_now"],
            "pm25_now_source": a["pm25_now_source"],
            "pm25_max_24h": a["pm25_max_24h"],
            "peak_time_24h": a["peak_time_24h"],
        }


class FireThreat(CwfisEntity, SensorEntity):
    """How directly fire threatens a zone: none, watch, warning or danger, with the reason and advice."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = FIRE_THREAT

    def __init__(self, entry: CwfisConfigEntry, zone: str) -> None:
        """Read the danger and warning distances from the options."""
        super().__init__(entry, "fire_threat", zone)
        self._danger_km = entry.options.get(CONF_DANGER_DISTANCE, DEFAULT_DANGER_DISTANCE)
        self._warning_km = entry.options.get(CONF_WARNING_DISTANCE, DEFAULT_WARNING_DISTANCE)

    def _assess(self) -> tuple[str, str]:
        """The threat level and the reason for it."""
        return fire_threat(self.zone_data, self._danger_km, self._warning_km, self.coordinator.wording)

    @property
    def native_value(self) -> str:
        """The threat level."""
        return self._assess()[0]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Why, what to do, and the nearest fire."""
        level, reason = self._assess()
        nearest = self.zone_data["nearest"]
        return {
            "severity": FIRE_THREAT.index(level),
            "reason": reason,
            "advice": self.coordinator.wording.text(f"advice_{level}"),
            "danger_distance_km": self._danger_km,
            "warning_distance_km": self._warning_km,
            "nearest_fire": fire_info(nearest) if nearest else None,
            "nearest_perimeter_km": self.zone_data["perimeter"],
            "nearest_hotspot_km": self.zone_data["hotspot_distance"],
            "fire_danger": self.zone_data["danger"],
        }
