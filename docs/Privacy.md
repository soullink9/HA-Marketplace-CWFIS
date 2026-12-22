# Privacy

There are no accounts, API keys, analytics or tracking. Nothing is stored anywhere except your own Home Assistant. The integration makes these requests and no others:

| Sent to | What is sent | Why | How often |
|---|---|---|---|
| `geoserver.cwfif.nrcan.gc.ca` (Natural Resources Canada) | Search filters only (fire year and date), no location | Reported fires, prescribed burns and last year's numbers | Every 30 minutes. Last year's numbers are fetched once a day. |
| `geoserver.cwfif.nrcan.gc.ca` (Natural Resources Canada) | A request for one fire ID, no location | Checking CWFIS can be reached | Once, when you add the integration |
| `cwfis.cfs.nrcan.gc.ca` (Natural Resources Canada) | A search box around Home and each watch zone: your radius around the location rounded to about 1 km | Hotspots, perimeters and the fire danger at each zone | Every 30 minutes |
| `cwfis.cfs.nrcan.gc.ca` (Natural Resources Canada) | A fixed Canada-wide map request, no location | Map images, only if you've turned them on | When an image is viewed, at most once per update |
| `air-quality-api.open-meteo.com` (Open-Meteo) | The latitude and longitude of Home and each watch zone, rounded to about 1 km | The PM2.5 smoke forecast for each zone | Every 30 minutes |

Locations are rounded to two decimal places (about 1 km) before they leave Home Assistant. Distances and directions are worked out on your own Home Assistant from the exact location, and the search boxes are widened by the rounding, so nothing near the edge of your radius is missed.

The CWFIS dashboard and its scripts are served by your own Home Assistant and fetch nothing from anywhere else. Like any web request, these servers also see your public IP address. Your wind and PM2.5 sensors are read locally and never sent anywhere.

For how those services handle requests, see their own sites: [Open-Meteo](https://open-meteo.com/en/licence) and [Natural Resources Canada](https://natural-resources.canada.ca/).

## Telemetry

None. The integration contacts only the servers above, and nothing in the project's code, tests or CI sends analytics or usage data. Every tool CI uses was checked:

| Tool | What was found | What's done about it |
|---|---|---|
| GitHub CLI (`gh`), used by GitHub's release workflow | Sends usage telemetry unless told not to | Every workflow sets `GH_TELEMETRY=false` and `DO_NOT_TRACK=1`; a test fails if one doesn't |
| `actions/checkout`, on pull requests | Sends GitHub a report with no way to turn it off | Workflows that run on pull requests fetch the code with plain `git` instead |
| hassfest, the HACS action, `setup-python`, ruff, `pytest-homeassistant-custom-component`, mypy | Nothing | Nothing needed |
| `pip`, installing from PyPI | Its User-Agent (operating system, Python version) feeds PyPI's public download statistics | That's PyPI's own server log, not code in the project, and can't be switched off |

## Security

- **No credentials.** The integration has no accounts, passwords or API keys to store.
- **Nothing private in logs or diagnostics.** Log lines and error messages name only the HTTP status or the kind of error, never a request's address (the zone searches carry a location). The diagnostics download hides every coordinate, distance and direction.
- **Encrypted, checked requests.** Every server is reached over HTTPS with its certificate verified, and every request has a timeout. A server that redirects elsewhere counts as a failed request rather than being followed, a response must be JSON (or a PNG, for map images), and anything larger than a set limit is cut off. Everything the servers send is checked before it's used: a malformed record or impossible value is skipped, never fatal.
- **Reporting a vulnerability.** Use the **Report a vulnerability** button on the repository's Security tab, not a public issue; [SECURITY.md](../SECURITY.md) has the details.
