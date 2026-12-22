"""Canadian Wildland Fire Information System (CWFIS) integration for Home Assistant.

File layout:
  const.py          URLs, layer names, option keys, defaults, lookup tables
  helpers.py        small pure functions (distance, bearing, data clean-up)
  coordinator.py    fetches all data once per update and does the calculations
  entity.py         base entity: shared device, naming and availability
  sensor.py / binary_sensor.py / event.py / geo_location.py / image.py   the entity platforms
  texts.py          the sentences CWFIS writes itself (advice, reasons, summaries), in English and French
  dashboard.py, frontend/   the ready-made CWFIS dashboard
  config_flow.py    one-click setup and the Configure (options) form
  diagnostics.py    the diagnostics download, with every location detail redacted
"""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import ALERT_STORAGE_KEY, ALERT_STORAGE_VERSION, DOMAIN
from .coordinator import CwfisConfigEntry, CwfisCoordinator, repair_issue_ids
from .dashboard import async_setup_dashboard, follow_updates

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.EVENT, Platform.GEO_LOCATION, Platform.IMAGE, Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Offer the CWFIS dashboard, once per Home Assistant start (before the first entry is set up)."""
    await async_setup_dashboard(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: CwfisConfigEntry) -> bool:
    """Fetch the first batch of data, then create all entities."""
    coordinator = CwfisCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()  # raises ConfigEntryNotReady -> HA retries later
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    follow_updates(hass, entry)  # after the platforms, so the dashboard finds their entities
    # Look for watch zones and sensors that have gone missing once everything else has started (and after every
    # update from then on): before that, other integrations' entities may simply not exist yet.

    @callback
    def check_settings(_hass: HomeAssistant) -> None:
        """Home Assistant has started: look for missing watch zones and sensors."""
        coordinator.check_settings()

    entry.async_on_unload(async_at_started(hass, check_settings))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CwfisConfigEntry) -> bool:
    """Remove all entities (also called before a reload when options change)."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: CwfisConfigEntry) -> None:
    """Delete the Fire alert entity's saved baseline and any repair issues when the integration is removed."""
    for issue_id in repair_issue_ids(hass):
        ir.async_delete_issue(hass, DOMAIN, issue_id)
    await Store(hass, ALERT_STORAGE_VERSION, ALERT_STORAGE_KEY.format(entry_id=entry.entry_id)).async_remove()
