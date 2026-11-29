"""Setup (one click, one entry only) and the Configure form."""

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.cwfis.const import DOMAIN
from fakes import OPTIONS, fire, set_up


async def test_setup_asks_nothing_and_creates_the_entry(hass, servers):
    servers.data = {"fires": [], "last_year": []}
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "CWFIS"
    assert result["data"] == {}
    await hass.async_block_till_done()


async def test_only_one_entry_is_allowed(hass, servers):
    servers.data = {"fires": [], "last_year": []}
    await set_up(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_configure_form_saves_and_reloads(hass, servers):
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    entry = await set_up(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    new = {**OPTIONS, "radius": 100.0, "provinces": ["BC"], "map_images": []}
    result = await hass.config_entries.options.async_configure(result["flow_id"], new)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["radius"] == 100.0
    # The reload picked the new settings up: British Columbia's sensors exist, Quebec's and the maps are gone.
    assert hass.states.get("sensor.cwfis_active_fires_british_columbia") is not None
    assert (
        hass.states.get("image.cwfis_fire_danger_map") is None
        or hass.states.get("image.cwfis_fire_danger_map").state == "unavailable"
    )


async def test_warning_distance_must_not_be_inside_the_danger_distance(hass, servers):
    servers.data = {"fires": [], "last_year": []}
    entry = await set_up(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**OPTIONS, "danger_distance": 60, "warning_distance": 40}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"warning_distance": "warning_inside_danger"}
