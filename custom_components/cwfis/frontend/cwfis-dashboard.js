/* The ready-made CWFIS dashboard: a Home Assistant dashboard strategy.
 *
 * Settings → Dashboards → Add dashboard lists it under Community dashboards. Each time the dashboard is opened, this
 * asks the integration which zones, entities and maps there are (dashboard.py) and builds the views from Home
 * Assistant's own cards and one of ours (cwfis-card.js). Plain JavaScript: no framework, no build step, nothing
 * downloaded.
 *
 * buildDashboard() is a pure function, tested by tests/frontend/cwfis-dashboard.test.mjs; the element at the end only
 * connects it to Home Assistant.
 */

const STRATEGY = "cwfis";
const LISTED_FIRES = 5; // rows in each zone's "closest fires" table on the overview
const LARGEST_FIRES = 10; // rows in the "largest" tables
const WEEK = 168; // hours

// The dashboard's own words. Entity names and states come from Home Assistant. The French is AI-generated.
export const TEXTS = {
  en: {
    overview: "Overview",
    map: "Map",
    fires: "Fires",
    smoke: "Smoke",
    season: "Canada",
    allClear: "No wildfire smoke or fire threat expected in the next 24 hours.",
    closest: "Closest fires",
    inRadius: "In the alert radius",
    week: "Last 7 days",
    today: "This season",
    stages: "Active fires by stage",
    compare: "Compared with last year",
    trend: "Trend",
    activeTrend: "Active fires",
    areaTrend: "Area burned",
    nearbyTrend: "Last 90 days",
    acrossCanada: "Across Canada",
    newToday: "Reported today",
    largestActive: "Largest active fires",
    largest: "Largest fires this season",
    byProvince: "By province",
    myProvinces: "My provinces",
    forecast: "PM2.5 forecast, next 48 hours",
    airNow: "Your air",
    upwind: "Fires upwind of Home",
    maps: "Map pictures",
    noMaps:
      "To see the fire danger, smoke and hotspot maps here, pick them under **Settings → Devices & services → CWFIS → Configure → Maps and provinces**.",
    history: "Fire alerts",
    note: "A guide, not an official warning. Always follow your local authorities.",
    aiNote: "",
  },
  fr: {
    overview: "Aperçu",
    map: "Carte",
    fires: "Incendies",
    smoke: "Fumée",
    season: "Canada",
    allClear: "Aucune fumée ni menace d'incendie prévue au cours des 24 prochaines heures.",
    closest: "Incendies les plus proches",
    inRadius: "Dans le rayon d'alerte",
    week: "7 derniers jours",
    today: "Cette saison",
    stages: "Incendies actifs par état",
    compare: "Par rapport à l'an dernier",
    trend: "Tendance",
    activeTrend: "Incendies actifs",
    areaTrend: "Superficie brûlée",
    nearbyTrend: "90 derniers jours",
    acrossCanada: "Partout au Canada",
    newToday: "Signalés aujourd'hui",
    largestActive: "Plus grands incendies actifs",
    largest: "Plus grands incendies de la saison",
    byProvince: "Par province",
    myProvinces: "Mes provinces",
    forecast: "Prévisions de PM2,5, 48 prochaines heures",
    airNow: "Votre air",
    upwind: "Incendies au vent de la maison",
    maps: "Images cartographiques",
    noMaps:
      "Pour voir ici les cartes du danger d'incendie, de la fumée et des points chauds, choisissez-les sous **Paramètres → Appareils et services → CWFIS → Configurer → Cartes et provinces**.",
    history: "Alertes d'incendie",
    note: "Un guide, pas un avertissement officiel. Suivez toujours les consignes de vos autorités locales.",
    aiNote: "Traduction générée par IA : elle peut contenir des erreurs.",
  },
};

/** The dashboard's language: the one picked under Configure, or this user's own when that's automatic. */
export function pickLanguage(setting, userLanguage) {
  const language = (setting && setting !== "auto" ? setting : userLanguage || "en").split("-")[0];
  return language in TEXTS ? language : "en";
}

/** A tile for an entity, or nothing when it doesn't exist (tiles() leaves those out). */
function tile(entity, options = {}) {
  // The entity's own name, without "CWFIS" (the device's name) in front.
  return entity && { type: "tile", entity, name: { type: "entity" }, ...options };
}

const tiles = (...cards) => cards.filter(Boolean);

const heading = (text, icon) => ({ type: "heading", heading: text, icon });

const FULL = { columns: "full" };

/** A section, or nothing when only its heading is left. */
function section(cards, options = {}) {
  const found = tiles(...cards);
  return found.length > 1 ? { type: "grid", cards: found, ...options } : undefined;
}

const sections = (title, path, icon, list) => ({
  title,
  path,
  icon,
  type: "sections",
  max_columns: 3,
  sections: tiles(...list),
});

const history = (title, entities) =>
  entities.length > 0 && { type: "history-graph", title, entities, hours_to_show: WEEK, grid_options: FULL };

const picture = (entity) =>
  entity && { type: "picture-entity", entity, show_state: false, grid_options: FULL };

/** The alert boxes on top of a zone: why and what to do for each level that needs attention, or "all clear". */
function statusCard(entities, text) {
  const { fire_threat: fire, smoke_impact: smoke } = entities;
  if (!fire && !smoke) return undefined;
  // One box: red from severity 3 (Danger, Unhealthy), amber at 2, blue at 1; nothing at 0.
  const box = (entity, why) => `{% set level = state_attr('${entity}', 'severity') | int(0) %}
{% if level > 0 %}<ha-alert alert-type="{{ 'error' if level > 2 else 'warning' if level > 1 else 'info' }}" title="{{ state_translated('${entity}') }}">{{ state_attr('${entity}', '${why}') }}. {{ state_attr('${entity}', 'advice') }}</ha-alert>{% endif %}`;
  const parts = [fire && box(fire, "reason"), smoke && box(smoke, "summary")].filter(Boolean);
  const calm = [fire, smoke]
    .filter(Boolean)
    .map((entity) => `state_attr('${entity}', 'severity') == 0`)
    .join(" and ");
  parts.push(`{% if ${calm} %}<ha-alert alert-type="success">${text.allClear}</ha-alert>{% endif %}`);
  return { type: "markdown", text_only: true, content: parts.join("\n"), grid_options: FULL };
}

/** Our own card (cwfis-card.js), in this dashboard's language and units. */
const ownCards = (layout, language) => (show, options) => ({
  type: "custom:cwfis-card",
  show,
  language,
  miles: layout.miles,
  grid_options: FULL,
  ...options,
});

const zoneIcon = (zone) => (zone.zone === "zone.home" ? "mdi:home" : "mdi:map-marker");

/** The overview's section for one zone. */
function zoneSection(zone, national, text, card) {
  const e = zone.entities;
  const isHome = zone.zone === "zone.home";
  return section([
    heading(zone.name, zoneIcon(zone)),
    statusCard(e, text),
    tile(e.fire_threat, { color: "deep-orange" }),
    tile(e.smoke_impact, { color: "blue-grey" }),
    tile(e.nearest, { color: "red" }),
    tile(e.nearby, { color: "red" }),
    tile(e.hotspots, { color: "orange" }),
    tile(e.perimeter, { color: "orange" }),
    tile(e.danger, { color: "amber" }),
    tile(e.prescribed, { color: "brown" }),
    // These follow your own sensors, or the forecast, at Home only.
    isHome && tile(national.smoke_forecast, { color: "blue-grey" }),
    isHome && tile(national.fire_upwind),
    isHome && tile(national.wildfire_smoke),
    card("smoke", { zone: zone.zone, title: text.forecast }),
    card("fires", { zone: zone.zone, title: text.closest, limit: LISTED_FIRES }),
    history(text.week, tiles(e.fire_threat, e.smoke_impact)),
  ]);
}

function trend(entity, title) {
  return (
    entity && {
      type: "statistics-graph",
      title,
      entities: [entity],
      stat_types: ["mean"],
      period: "day",
      days_to_show: 90,
      chart_type: "line",
      hide_legend: true,
      grid_options: FULL,
    }
  );
}

/** Every fire near each zone, then Canada's new and largest ones. */
function firesView(layout, text, card) {
  return sections(text.fires, "fires", "mdi:fire", [
    ...layout.zones.map((zone) =>
      section([
        heading(zone.name, zoneIcon(zone)),
        tile(zone.entities.nearby, { color: "red" }),
        tile(zone.entities.nearest, { color: "red" }),
        card("fires", { zone: zone.zone, title: text.inRadius }),
        trend(zone.entities.nearby, text.nearbyTrend),
      ]),
    ),
    section([
      heading(text.acrossCanada, "mdi:leaf-maple"),
      card("fires", { list: "new_today", title: text.newToday }),
      card("fires", { list: "largest_active", title: text.largestActive, limit: LARGEST_FIRES }),
    ]),
    section([
      heading(text.history, "mdi:bell-alert"),
      layout.national.fire_alert && {
        type: "logbook",
        target: { entity_id: [layout.national.fire_alert] },
        hours_to_show: WEEK,
        grid_options: { ...FULL, rows: 6 },
      },
    ]),
  ]);
}

/** The forecast for each zone, then what your own sensors and the wind say. */
function smokeView(layout, text, card) {
  const n = layout.national;
  return sections(text.smoke, "smoke", "mdi:smoke", [
    ...layout.zones.map((zone) =>
      section([
        heading(zone.name, zoneIcon(zone)),
        tile(zone.entities.smoke_impact, { color: "blue-grey", grid_options: FULL }),
        card("smoke", { zone: zone.zone, title: text.forecast }),
        history(text.week, tiles(zone.entities.smoke_impact)),
      ]),
    ),
    section([
      heading(text.airNow, "mdi:air-filter"),
      tile(layout.pm25, { color: "blue-grey" }),
      tile(n.smoke_forecast, { color: "blue-grey" }),
      tile(n.wildfire_smoke),
      tile(n.fire_upwind),
      n.fire_upwind && card("fires", { entity: n.fire_upwind, title: text.upwind, limit: LARGEST_FIRES }),
      history(text.week, tiles(layout.pm25)),
    ]),
    section([heading(text.maps, "mdi:map"), picture(layout.maps.smoke)]),
  ]);
}

/** Canada's season. Most of it comes with our own card's data, so it's never empty, whichever sensors are enabled. */
function seasonView(layout, text, card) {
  const n = layout.national;
  const pictures = Object.entries(layout.maps).filter(([key]) => key !== "smoke");
  return sections(text.season, "canada", "mdi:leaf-maple", [
    section([
      heading(text.today, "mdi:fire"),
      card("stages", { title: text.stages }),
      tile(n.reported_today, { color: "orange" }),
      tile(n.out, { color: "green" }),
      tile(n.total, { color: "deep-orange" }),
      tile(n.area, { color: "brown" }),
      card("compare", { title: text.compare }),
    ]),
    section([heading(text.trend, "mdi:chart-line"), trend(n.active, text.activeTrend), trend(n.area, text.areaTrend)]),
    section([
      heading(text.largest, "mdi:podium"),
      card("fires", { list: "largest", limit: LARGEST_FIRES }),
    ]),
    section([
      heading(text.maps, "mdi:map"),
      ...pictures.map(([, entity]) => picture(entity)),
      Object.keys(layout.maps).length === 0 && { type: "markdown", text_only: true, content: text.noMaps, grid_options: FULL },
    ]),
    // After the narrow ones, so it leaves no gap whether the page has two columns or three.
    section([heading(text.byProvince, "mdi:map-outline"), card("provinces")], { column_span: 2 }),
    section([
      heading(text.myProvinces, "mdi:star-outline"),
      ...layout.provinces.flatMap((province) => [
        tile(province.entities.active, { color: "red" }),
        tile(province.entities.area, { color: "brown" }),
      ]),
    ]),
  ]);
}

/** The whole dashboard, from the integration's layout (null while it isn't ready) and the user's language. */
export function buildDashboard(layout, userLanguage) {
  const language = pickLanguage(layout?.language, userLanguage);
  const text = TEXTS[language];
  if (!layout) {
    // The same tabs as always: with fewer, Home Assistant shows a blank page to anyone who had a later one open. The
    // card reloads the page once CWFIS is ready.
    const tabs = [
      [text.overview, "overview", "mdi:shield-home"],
      [text.map, "map", "mdi:map"],
      [text.fires, "fires", "mdi:fire"],
      [text.smoke, "smoke", "mdi:smoke"],
      [text.season, "canada", "mdi:leaf-maple"],
    ];
    const cards = [{ type: "custom:cwfis-card", show: "waiting", language }];
    return { views: tabs.map(([title, path, icon]) => ({ title, path, icon, cards })) };
  }
  const card = ownCards(layout, language);
  const note = [text.note, text.aiNote].filter(Boolean).join(" ");
  const map = {
    type: "map",
    entities: layout.zones.map((zone) => ({ entity: zone.zone })),
    // Each fire shows as a fire icon (by default the map would show its name's initials, "CBK").
    ...(layout.markers ? { geo_location_sources: [{ source: "cwfis", label_mode: "icon" }] } : {}),
  };
  return {
    views: [
      sections(text.overview, "overview", "mdi:shield-home", [
        ...layout.zones.map((zone) => zoneSection(zone, layout.national, text, card)),
        { type: "grid", column_span: 3, cards: [{ type: "markdown", text_only: true, content: `<small>${note}</small>` }] },
      ]),
      { title: text.map, path: "map", icon: "mdi:map", type: "panel", cards: [map] },
      firesView(layout, text, card),
      smokeView(layout, text, card),
      seasonView(layout, text, card),
    ],
  };
}

// Only in a browser: the tests import this file without one.
if (typeof window !== "undefined" && !customElements.get(`ll-strategy-dashboard-${STRATEGY}`)) {
  customElements.define(
    `ll-strategy-dashboard-${STRATEGY}`,
    class extends HTMLElement {
      /** Called by Home Assistant to turn `strategy: custom:cwfis` into a dashboard. */
      static async generate(_config, hass) {
        // An error here means the integration isn't loaded (or is still starting): say so instead of a blank page.
        const layout = await hass.callWS({ type: "cwfis/dashboard" }).catch(() => null);
        return buildDashboard(layout, hass.language);
      }
    },
  );
  window.customStrategies = window.customStrategies || [];
  window.customStrategies.push({
    type: STRATEGY,
    strategyType: "dashboard",
    name: "CWFIS",
    description: "Wildfires and smoke near you, a map and lists of active fires, the smoke forecast, and Canada's season.",
    documentationURL:
      "https://github.com/soullink9/HA-Marketplace-CWFIS/blob/main/docs/Dashboards-and-Automations.md",
  });
}
