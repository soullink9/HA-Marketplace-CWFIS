"""Setup (one click, one entry only) and the Configure form."""

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.cwfis.config_flow import grouped
from custom_components.cwfis.const import CWFIF_WFS, DOMAIN
from fakes import OPTIONS, fire, set_up

# What a filled-in form sends: each section's fields inside it.
FORM = grouped({**OPTIONS, "danger_distance": 25, "warning_distance": 50, "air_quality_scale": "auto"})
FORM = {key: FORM[key] for key in ("alerts", "smoke", "maps")} | {"language": "auto"}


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

    new = {
        **FORM,
        "alerts": {**FORM["alerts"], "radius": 100.0},
        "maps": {**FORM["maps"], "provinces": ["BC"], "map_images": []},
    }
    result = await hass.config_entries.options.async_configure(result["flow_id"], new)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    # Stored flat, by each field's own key, as before the form had sections.
    assert entry.options["radius"] == 100.0
    assert entry.options["provinces"] == ["BC"]
    assert entry.options["language"] == "auto"
    assert "alerts" not in entry.options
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
    alerts = {**FORM["alerts"], "danger_distance": 60, "warning_distance": 40}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {**FORM, "alerts": alerts})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "warning_inside_danger"}


async def test_setup_checks_cwfis_can_be_reached_and_sends_no_location(hass, servers):
    servers.data = {"fires": [fire("2026_QC_1")], "last_year": []}
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    check = servers.requests_to(CWFIF_WFS)[0]
    assert check["COUNT"] == "1"
    assert check["PROPERTYNAME"] == "national_fire_id"
    assert "BBOX" not in check and "CQL_FILTER" not in check


async def test_setup_shows_an_error_while_cwfis_cant_be_reached_and_tries_again(hass, servers):
    servers.data = {"fires": [], "last_year": [], "down": {"main"}}
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "cannot_connect"}
    assert hass.config_entries.async_entries(DOMAIN) == []

    servers.data = {"fires": [], "last_year": []}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_setup_treats_an_answer_that_isnt_fires_as_unreachable(hass, servers):
    servers.data = {"fires": [], "raw": {"public:cwfif_national_reportedfires": "<html>maintenance</html>"}}
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_the_form_shows_the_saved_settings_in_their_sections(hass, servers):
    servers.data = {"fires": [], "last_year": []}
    entry = await set_up(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    suggested = {}
    for marker, value in result["data_schema"].schema.items():
        if hasattr(value, "schema"):  # a section
            for field in value.schema.schema:
                suggested[(str(marker), str(field))] = (field.description or {}).get("suggested_value")
    assert suggested[("alerts", "radius")] == 600.0
    assert suggested[("alerts", "zones")] == ["zone.cottage"]
    assert suggested[("smoke", "wind_entity")] == "sensor.wind"
    assert suggested[("maps", "provinces")] == ["QC", "ON"]
    # Only the first section starts open.
    sections = {
        str(marker): value.options["collapsed"]
        for marker, value in result["data_schema"].schema.items()
        if hasattr(value, "options")
    }
    assert sections == {"alerts": False, "smoke": True, "maps": True}
