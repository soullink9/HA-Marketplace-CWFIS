# Dashboards and Automations

The CWFIS dashboard comes ready-made. Everything after it uses Home Assistant's built-in cards and the automation editor; no custom cards or helpers are needed.

## The CWFIS dashboard

Go to **Settings → Dashboards → Add dashboard**, and pick **CWFIS** under **Community dashboards**. If it isn't listed, refresh the page (Ctrl+Shift+R) once after installing or updating CWFIS.

It has five views:

- **Overview**: a section for Home and each watch zone. On top, a coloured box for each level that needs attention: the reason, when smoke will be at its worst, and what to do. Below it, every number for that zone, the smoke forecast for the next 48 hours, the closest fires inside the alert radius, and how its levels changed over the last 7 days. When nothing needs attention it says so.
- **Map**: your zones and a fire icon for every active fire (as the **Fires on map** setting says).
- **Fires**: for each zone, the closest fires inside the alert radius (up to 20) and how many there were over the last 90 days; across Canada, the fires reported today and the largest active ones; and the Fire alert log. Each fire shows its stage of control, distance, size and the date of its last report. Select one to open its map marker.
- **Smoke**: for each zone, the PM2.5 forecast hour by hour for the next 48 hours, coloured by air quality level. Point at an hour (or tap it) for its number, or open **Show as a table**. With a PM2.5 or wind sensor set under [Settings](Settings.md), also your own readings and the fires upwind of Home. The smoke map is here if you picked it.
- **Canada**: active fires by stage of control, this season against the same date last year, the trend of active fires and area burned, the ten largest fires of the season, every province, your province sensors and the map pictures you picked.

![The Smoke view, with a made-up forecast](images/dashboard-smoke.png)

![The Canada view in the dark theme, with made-up numbers](images/dashboard-canada.png)

You don't need to edit it: it's built afresh each time it's opened, so new zones, provinces and maps appear by themselves, and disabled or hidden entities are left out. The lists, the smoke forecast and most of the Canada view don't come from entities, so they show whichever ones are enabled, and update every 30 minutes with the rest of CWFIS. To change it, open it, choose **⋮ → Edit dashboard → Take control**, which turns it into an ordinary dashboard you can change card by card (it then no longer follows your settings, or changes when CWFIS is updated).

Its words follow the **Language of advice and alerts** setting, or your own language in your profile when that's automatic. The French text is AI-generated and may contain errors.

The cards below are for adding CWFIS to a dashboard of your own.

## Summary and map

A summary row plus a map of every active fire:

```yaml
type: vertical-stack
cards:
  - type: glance
    title: Canadian Wildland Fires
    entities:
      - sensor.cwfis_reported_today
      - sensor.cwfis_active_fires
      - sensor.cwfis_out_fires
      - sensor.cwfis_total_fires
      - sensor.cwfis_area_burned
  - type: map
    geo_location_sources:
      - cwfis
    default_zoom: 3
```

`geo_location_sources: [cwfis]` makes the map show only this integration's fire markers.

## Near me

```yaml
type: entities
title: Fires near me
entities:
  - binary_sensor.cwfis_fire_within_alert_radius
  - sensor.cwfis_nearest_active_fire
  - sensor.cwfis_active_fires_nearby
  - sensor.cwfis_hotspots_nearby_24h
  - sensor.cwfis_smoke_forecast_pm2_5_24h_max
```

## Local impact

One card that answers "what does this mean for me?". It shows the smoke and fire levels, and the reason, timing and advice only for the ones that need attention:

```yaml
type: vertical-stack
cards:
  - type: tile
    entity: sensor.cwfis_smoke_impact
    name: Smoke
  - type: tile
    entity: sensor.cwfis_fire_threat
    name: Fire threat
  - type: markdown
    content: >-
      {% set smoke = 'sensor.cwfis_smoke_impact' %}
      {% set fire = 'sensor.cwfis_fire_threat' %}
      {% if state_attr(fire, 'severity') | int(0) > 0 %}
      **🔥 {{ state_translated(fire) }}:** {{ state_attr(fire, 'reason') }}.
      {{ state_attr(fire, 'advice') }}
      {% endif %}
      {% if state_attr(smoke, 'severity') | int(0) > 0 %}
      **🌫️ {{ state_translated(smoke) }}:** {{ state_attr(smoke, 'summary') }}.
      {{ state_attr(smoke, 'advice') }}
      {% endif %}
      {% if state_attr(fire, 'severity') | int(0) == 0 and state_attr(smoke, 'severity') | int(0) == 0 %}
      ✅ No wildfire smoke or fire threat expected in the next 24 hours.
      {% endif %}
```

For an extra zone, use its sensors instead, for example `sensor.cwfis_smoke_impact_cottage`.

## Notifications

Two blueprints notify your phone through the Home Assistant Companion app. Their messages are in your units (miles or kilometres) and in the language CWFIS uses, and tapping one opens the map: Home Assistant's own (`/map`) unless you give the address of another page, such as the CWFIS dashboard's map view (for example `/dashboard-cwfis/map`; the address is in your browser's address bar).

### Local impact alerts

The **CWFIS local impact alert** blueprint notifies you when **Smoke impact** or **Fire threat** gets worse, for example *"Out of control fire BC K71668, 9 mi NNW. A fire is very close. Follow local authorities' instructions..."* or *"PM2.5 peaks at 74 µg/m³ tomorrow at 5 AM. At-risk people should..."*. You choose which levels matter, whether to hear when it clears, and extra actions to run, such as turning on an air purifier when smoke arrives.

[![Open your Home Assistant instance and import the CWFIS local impact alert blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fsoullink9%2FHA-Marketplace-CWFIS%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fcwfis%2Flocal_impact_alert.yaml)

Create an automation from it once for each place you want to hear about.

### Fire alerts

The **CWFIS fire alert** blueprint notifies you about individual fires inside any zone's alert radius, for example *"New fire BC K71668, 26 mi NNW of Cottage: out of control, 12 ha (30 acres)"* or *"Grown from 40 ha to 310 ha: fire QC 512, 88 km N of Home"*. You choose which kinds: a new fire and a fire that grew by default, a change of stage and a fire declared out if you want them too. Several alerts from one update each get their own notification.

[![Open your Home Assistant instance and import the CWFIS fire alert blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fsoullink9%2FHA-Marketplace-CWFIS%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fcwfis%2Ffire_alert.yaml)

To import either one by hand, go to **Settings → Automations & scenes → Blueprints → Import blueprint** and paste its address: `https://github.com/soullink9/HA-Marketplace-CWFIS/blob/main/blueprints/automation/cwfis/local_impact_alert.yaml` or `https://github.com/soullink9/HA-Marketplace-CWFIS/blob/main/blueprints/automation/cwfis/fire_alert.yaml`.

## Map images and alert history

- **Map image:** add a **Picture entity** card and pick, for example, `image.cwfis_fire_danger_map`. Putting it in a grid next to the markers map works well.
- **Alert history:** add a **Logbook** card for `event.cwfis_fire_alert`.
- **Season trend:** add a **Statistics graph** card for **Active fires** or **Area burned**. These sensors keep long-term statistics, so the whole season's curve is available.

## Your own fire alert automation

To build your own instead of using the blueprint, trigger on the **CWFIS Fire alert** entity's **State** (leave "from" and "to" empty), optionally add a condition on its **Event type** attribute, and send `{{ trigger.to_state.attributes.summary }}`: the same ready-made line the blueprint sends. Every other detail (`zone`, `fire`, `stage_of_control`, `size_ha`, `distance_km`, `direction`) is there too.

## Other useful automations

- **Smoke tomorrow:** use a **Numeric state** trigger on **Smoke forecast PM2.5 (24h max)** going above 35, to get a reminder to close the windows or change the furnace filter.
- **Smoke now:** use a **State** trigger on **Wildfire smoke** turning **on**, to turn on an air purifier or close the windows.
- **Daily growth:** use a **Derivative** helper (created in the UI) on **Area burned** to see hectares burned per day.