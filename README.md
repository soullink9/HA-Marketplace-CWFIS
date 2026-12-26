# Disclosure

This project was primarily created for personal use and for my family. While I may provide updates, they are not guaranteed. However, if you've stumbled upon this and find it interesting, feel free to download and use it. I had a great time building this and hope you enjoy it.

Note: Built with the assistance of Claude.ai. I'm putting it here now so you don't have to hunt for it below.

<p align="center">
  <img src="docs/images/logo.png" alt="soullink9 logo" width="200">
</p>

# Canadian Wildland Fire Information System (CWFIS)

Canada's national wildfire data in Home Assistant. See the national fire summary, every active fire on a map, how close fires are to you, and whether their smoke is likely to reach you. You don't need to live in Canada: smoke from Canadian fires regularly reaches the northern United States, which is why this was built.

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=soullink9&repository=HA-Marketplace-CWFIS&category=integration)

[![Open your Home Assistant instance and start setting up CWFIS.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=cwfis)

- The **national summary**, matching the CWFIS homepage: fires reported today, active, out, total and area burned this season.
- **This season against last year**, at exactly the same point in the season.
- A **per-province breakdown**, with optional sensors for the provinces you care about.
- **How close fires are** to Home and to any other zones you pick (a cottage, family, a trip): the nearest fire, fires inside your alert radius, satellite hotspots and fire perimeters, prescribed burns and the local fire danger.
- **What it means for you**: a **Smoke impact** level (US AQI or Canada's AQHI) and a **Fire threat** level (None, Watch, Warning or Danger) for each zone, each with plain-language advice, the reason and when smoke will be at its worst, in miles or kilometres to match your Home Assistant.
- **A ready-made dashboard**: pick **CWFIS** when you add a dashboard and get every zone's threat and smoke, a 48-hour smoke forecast, a map and lists of active fires, and Canada's season by province and against last year. It follows your zones, provinces and maps by itself.
- **Fire alerts**: a new fire near you, a change in its stage of control, a big jump in size, or a fire declared out, with two [notification blueprints](docs/Dashboards-and-Automations.md#notifications) whose messages say which fire, how big and how far, and open the map when tapped.
- **Smoke at home**: [two blueprints](docs/Dashboards-and-Automations.md#smoke-at-home) that run purifiers and the HVAC fan and shut out outside air while it's smoky, and remind you which windows are open.
- **Smoke**: a 24- and 48-hour PM2.5 forecast for every zone, a **fire upwind** check using your own wind sensor, and a **wildfire smoke** check using your own air-quality sensor.
- **Maps**: a marker for every active fire on Home Assistant's built-in Map card, plus optional Canada-wide maps of fire danger, smoke and hotspots.
- **English and French.** CWFIS follows Home Assistant's language, or the one you pick. The French translation is AI-generated and may contain errors.
- Setup and settings are done entirely in the UI, with no YAML, API keys or extra packages.

![The CWFIS dashboard, with made-up fires: a Danger and a High risk alert for Home, a Warning for the cottage, the 48-hour smoke forecast, and the closest fires](docs/images/dashboard-overview.png)

Everything appears on a single **CWFIS** device, ready for dashboards, automations and notifications. This is a hobby project, not an emergency alert system. For evacuations and safety decisions, always follow your local authorities.

## Install

**Needs:** Home Assistant 2026.11 or newer.

1. **Download.** Install **Canadian Wildland Fire Information System** from the Marketplace (**Settings → Marketplace**), or copy the [`custom_components/cwfis`](custom_components/cwfis) folder into `/config/custom_components/` and restart Home Assistant.
2. **Add the integration.** Settings → Devices & services → Add integration → **Canadian Wildland Fire Information System**. It takes one click and uses your Home location.
3. **Configure.** Open the integration and choose **Configure** to set your alert and smoke radius, extra zones, your wind and PM2.5 sensors, provinces, maps and language. The [Settings](docs/Settings.md) page helps you pick sensible distances.
4. **Add the dashboard** (optional). **Settings → Dashboards → Add dashboard → CWFIS**, under Community dashboards. See [Dashboards and Automations](docs/Dashboards-and-Automations.md).

## Documentation

The other pages here cover everything else:

| Page | What's in it |
|---|---|
| [Installation](docs/Installation.md) | Installing, updating and removing |
| [Settings](docs/Settings.md) | Every option on the Configure form, and how to choose your radii |
| [Entities](docs/Entities.md) | Every sensor, binary sensor, event, map marker and map image |
| [Dashboards and Automations](docs/Dashboards-and-Automations.md) | The CWFIS dashboard, ready-made cards and alert notifications |
| [How the Numbers Work](docs/How-the-Numbers-Work.md) | Where each number comes from, season rules, smoke and wind |
| [Troubleshooting](docs/Troubleshooting.md) | Debug logging, "Unknown" sensors and known issues |
| [Privacy](docs/Privacy.md) | Exactly what is sent over the internet, and to whom |
| [Development](docs/Development.md) | How the code is laid out and how it works inside |

## Privacy and Security

There are no accounts, API keys or tracking. The integration only contacts Natural Resources Canada's fire data servers and Open-Meteo's air-quality forecast, and to search around Home and your watch zones it sends their location rounded to about 1 km. It has no credentials to store, and its log lines, error messages and diagnostics download never show your location. There is no telemetry anywhere in the project: not in the integration, and not in its CI, where the GitHub CLI's opt-out telemetry is switched off. The [Privacy](docs/Privacy.md) page lists every request, and [SECURITY.md](SECURITY.md) says how to report a vulnerability.

## Contributing

Bug reports and pull requests are welcome: [open an issue](https://github.com/soullink9/HA-Marketplace-CWFIS/issues/new/choose). The [Development](docs/Development.md) page explains where things live and how it works inside.

## Credits

Data this project uses:

- **Canadian Wildland Fire Information System (CWFIS)** and the **Canadian Wildland Fire Information Framework (CWFIF)**, from Natural Resources Canada, Canadian Forest Service. It provides reported and prescribed fires, hotspots, fire perimeters, fire danger and map images. *Contains information licensed under the [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada).*
- **[Open-Meteo](https://open-meteo.com/)**, which provides the air-quality forecast, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its forecast comes from the **Copernicus Atmosphere Monitoring Service (CAMS)** and was generated using Copernicus Atmosphere Monitoring Service information.

This project is not affiliated with or endorsed by the Government of Canada, Natural Resources Canada, Open-Meteo or ECMWF. The icons are original artwork made for this project.

Everything else was written for this project, with help from Claude, Anthropic's AI model.

## License

[MIT License](custom_components/cwfis/LICENSE). You may use, copy, change and share this integration freely, as long as you keep the copyright notice. The data it retrieves stays under its providers' licences, listed above.
