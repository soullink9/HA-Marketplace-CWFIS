# Troubleshooting

## Turning on debug logging

Go to **Settings → Devices & services → Canadian Wildland Fire Information System → ⋮ → Enable debug logging**. Wait for an update or two (they happen every 30 minutes, or sooner if you reload the integration), then check **Settings → System → Logs**. Turning debug logging off downloads the full log.

## Downloading diagnostics

Go to **Settings → Devices & services → Canadian Wildland Fire Information System → ⋮ → Download diagnostics**. The file holds your settings, what the last update found and how each request to the servers went (its HTTP status, size or error). Every coordinate, distance and direction in it is hidden, so it's safe to attach to a bug report.

## Common questions

**A sensor shows "Unknown".**
That optional data source didn't answer during the last update. Everything else keeps working, and it tries again every 30 minutes. Debug logging shows which request failed.

A map picture that stays blank means the map server didn't send a usable PNG; the log says why, once per outage.

**Adding the integration says "Couldn't reach CWFIS".**
Setup checks that CWFIS answers before it adds anything. Check that Home Assistant is online and can reach `geoserver.cwfif.nrcan.gc.ca`, then select **Submit** to try again.

**A repair says a watch zone or sensor no longer exists.**
A zone, wind sensor or PM2.5 sensor picked on the Configure form has been deleted or renamed. Open **Settings → Devices & services → Canadian Wildland Fire Information System → Configure** and pick another or clear it. The repair goes away by itself once that's done.

**Every sensor is unavailable.**
The main CWFIS fire server couldn't be reached. Home Assistant keeps retrying automatically. Check that Home Assistant can reach `geoserver.cwfif.nrcan.gc.ca`.

**Fire danger is always unknown.**
CWFIS only rates locations inside Canada. Add a Canadian watch zone to use it.

**Fire alert shows "Unknown".**
That's normal. An event entity's state is the time of its last event, so it stays Unknown until the first alert fires.

**Prescribed burns nearby is missing.**
It starts disabled on new installs. Turn it on under **Settings → Entities** (search for "prescribed").

**Fire within alert radius is on, but the fire is far away.**
It means a fire is inside *your* alert radius. Check the `alert_radius_km` and `nearest_distance_km` attributes, and lower the radius under [Settings](Settings.md) if needed.

**Fire upwind is on a lot.**
A large smoke radius almost always contains a fire somewhere to the west or northwest. Reduce the smoke radius, or rely on **Wildfire smoke**, which also needs your PM2.5 sensor to read high.

**CWFIS isn't listed under Add dashboard, or the dashboard says CWFIS isn't ready.**
Refresh the page (Ctrl+Shift+R) once after installing or updating, so the browser loads the dashboard's scripts. "Isn't ready" means the integration isn't set up yet or can't reach CWFIS right now; the page fills in by itself once it can.

**A dashboard tab is blank, or the Fires and Smoke tabs are missing.**
Update CWFIS to 2026.12.22 or later, then refresh the page (Ctrl+Shift+R). If you took control of the dashboard it no longer changes with updates; add CWFIS again under **Settings → Dashboards**.

**The French looks wrong.**
The French translation is AI-generated and may contain errors. Corrections are welcome as an issue or pull request on GitHub.

**The icon doesn't show.**
After updating, hard-refresh the browser (Ctrl+Shift+R), because browsers cache integration icons.

## Known issues

- **The smoke map image is blank.** As of October 2026 the CWFIS server returns "Internal error" for its smoke layer. The integration logs one warning and recovers automatically when CWFIS fixes it. The PM2.5 forecast and **Wildfire smoke** sensors are unaffected.
- **The legacy CWFIS server will be retired.** Hotspots, perimeters, fire danger and map images come from CWFIS's older server, which Natural Resources Canada plans to migrate. If those start failing for good, only the URLs and layer names in `const.py` should need updating. See [Development](Development.md).