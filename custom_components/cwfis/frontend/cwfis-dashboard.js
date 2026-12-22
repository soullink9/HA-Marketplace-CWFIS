/* The ready-made CWFIS dashboard: a Home Assistant dashboard strategy.
 *
 * Settings → Dashboards → Add dashboard lists it under Community dashboards. Each time the dashboard is opened, this
 * asks the integration which zones, entities and maps there are (dashboard.py) and builds the views from Home
 * Assistant's own cards. Plain JavaScript: no framework, no build step, nothing downloaded.
 *
 * buildDashboard() is a pure function, tested by tests/frontend/cwfis-dashboard.test.mjs; the element at the end only
 * connects it to Home Assistant.
 */

const STRATEGY = "cwfis";
const LISTED_FIRES = 5; // rows in each zone's "closest fires" table
const KM_PER_MILE = 1.609344;

// The dashboard's own words. Entity names and states come from Home Assistant. The French is AI-generated.
export const TEXTS = {
  en: {
    overview: "Overview",
    map: "Map",
    season: "Canada",
    allClear: "No wildfire smoke or fire threat expected in the next 24 hours.",
    closest: "Closest fires in the alert radius",
    fire: "Fire",
    distance: "Distance",
    stage: "Stage",
    size: "Size",
    stages: {},
    today: "This season",
    trend: "Trend",
    activeTrend: "Active fires",
    areaTrend: "Area burned",
    byProvince: "By province",
    province: "Province",
    active: "Active",
    burned: "Burned (ha)",
    myProvinces: "My provinces",
    maps: "Map pictures",
    history: "Fire alerts",
    notReady: "CWFIS isn't ready. Check that it's set up under **Settings → Devices & services**, then reload this page.",
    note: "A guide, not an official warning. Always follow your local authorities.",
    aiNote: "",
  },
  fr: {
    overview: "Aperçu",
    map: "Carte",
    season: "Canada",
    allClear: "Aucune fumée ni menace d'incendie prévue au cours des 24 prochaines heures.",
    closest: "Incendies les plus proches dans le rayon d'alerte",
    fire: "Incendie",
    distance: "Distance",
    stage: "État",
    size: "Superficie",
    stages: { "Out of control": "Hors contrôle", "Being held": "Contenu", "Under control": "Maîtrisé" },
    today: "Cette saison",
    trend: "Tendance",
    activeTrend: "Incendies actifs",
    areaTrend: "Superficie brûlée",
    byProvince: "Par province",
    province: "Province",
    active: "Actifs",
    burned: "Brûlé (ha)",
    myProvinces: "Mes provinces",
    maps: "Images cartographiques",
    history: "Alertes d'incendie",
    notReady:
      "Le SCIFV n'est pas prêt. Vérifiez qu'il est configuré sous **Paramètres → Appareils et services**, puis rechargez cette page.",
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

const section = (...cards) => ({ type: "grid", cards });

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
  return { type: "markdown", text_only: true, content: parts.join("\n"), grid_options: { columns: "full" } };
}

/** A table of the closest fires, which hides itself while there are none. */
function closestFires(nearby, text, miles) {
  const factor = miles ? 1 / KM_PER_MILE : 1;
  const content = `{% set stages = ${JSON.stringify(text.stages)} %}
| ${text.fire} | ${text.distance} | ${text.stage} | ${text.size} |
|:--|--:|:--|--:|
{% for f in (state_attr('${nearby}', 'fires') or [])[:${LISTED_FIRES}] -%}
| {{ f.fire.split('_', 1) | last | replace('_', ' ') }} | {{ (f.distance_km * ${factor}) | round(0) | int }} ${miles ? "mi" : "km"} {{ f.direction${text === TEXTS.fr ? " | replace('W', 'O')" : ""} }} | {{ stages.get(f.stage_of_control, f.stage_of_control) or '–' }} | {{ ('{:,.0f}' if f.size_ha >= 10 else '{:.1f}').format(f.size_ha)${text === TEXTS.fr ? " | replace(',', ' ') | replace('.', ',')" : ""} ~ ' ha' if f.size_ha is not none else '–' }} |
{% endfor %}`;
  return {
    type: "markdown",
    title: text.closest,
    content,
    grid_options: { columns: "full" },
    visibility: [{ condition: "numeric_state", entity: nearby, above: 0 }],
  };
}

function zoneSection(zone, national, text, miles) {
  const e = zone.entities;
  const isHome = zone.zone === "zone.home";
  return section(
    heading(zone.name, isHome ? "mdi:home" : "mdi:map-marker"),
    ...tiles(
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
      e.nearby && closestFires(e.nearby, text, miles),
    ),
  );
}

/** A table of every province's active fires and area burned, from the national sensors' attributes. */
function provinceTable(active, area, text) {
  return {
    type: "markdown",
    content: `{% set active = state_attr('${active}', 'by_province') or {} %}
{% set area = state_attr('${area}', 'by_province_ha') or {} %}
| ${text.province} | ${text.active} | ${text.burned} |
|:--|--:|--:|
{% for name in area | sort -%}
| {{ name }} | {{ active.get(name, 0) }} | {{ '{:,}'.format(area[name])${text === TEXTS.fr ? " | replace(',', ' ')" : ""} }} |
{% endfor %}`,
    grid_options: { columns: "full" },
  };
}

function trend(entity, title) {
  return {
    type: "statistics-graph",
    title,
    entities: [entity],
    stat_types: ["mean"],
    period: "day",
    days_to_show: 90,
    chart_type: "line",
    hide_legend: true,
    grid_options: { columns: "full" },
  };
}

function seasonView(layout, text) {
  const n = layout.national;
  const provinces = layout.provinces.flatMap((province) => [
    tile(province.entities.active, { color: "red" }),
    tile(province.entities.area, { color: "brown" }),
  ]);
  const sections = [
    [
      heading(text.today, "mdi:fire"),
      tile(n.active, { color: "red" }),
      tile(n.reported_today, { color: "orange" }),
      tile(n.total, { color: "deep-orange" }),
      tile(n.out, { color: "green" }),
      tile(n.area, { color: "brown" }),
      tile(n.fires_vs_last_year),
      tile(n.area_vs_last_year),
    ],
    [heading(text.trend, "mdi:chart-line"), n.active && trend(n.active, text.activeTrend), n.area && trend(n.area, text.areaTrend)],
    [heading(text.byProvince, "mdi:map-outline"), n.active && n.area && provinceTable(n.active, n.area, text)],
    [heading(text.myProvinces, "mdi:star-outline"), ...provinces],
    [
      heading(text.maps, "mdi:map"),
      ...layout.maps.map((entity) => ({
        type: "picture-entity",
        entity,
        show_state: false,
        grid_options: { columns: "full" },
      })),
    ],
    [
      heading(text.history, "mdi:bell-alert"),
      n.fire_alert && {
        type: "logbook",
        target: { entity_id: [n.fire_alert] },
        hours_to_show: 168,
        grid_options: { columns: "full", rows: 6 },
      },
    ],
  ];
  return {
    title: text.season,
    path: "canada",
    icon: "mdi:leaf-maple",
    type: "sections",
    max_columns: 3,
    // A section that ended up with only its heading isn't shown.
    sections: sections.map((cards) => tiles(...cards)).filter((cards) => cards.length > 1).map((cards) => section(...cards)),
  };
}

/** The whole dashboard, from the integration's layout (null while it isn't ready) and the user's language. */
export function buildDashboard(layout, userLanguage) {
  const text = TEXTS[pickLanguage(layout?.language, userLanguage)];
  if (!layout) {
    return { views: [{ title: "CWFIS", cards: [{ type: "markdown", content: text.notReady }] }] };
  }
  const note = [text.note, text.aiNote].filter(Boolean).join(" ");
  const map = {
    type: "map",
    entities: layout.zones.map((zone) => ({ entity: zone.zone })),
    // Each fire shows as a fire icon (by default the map would show its name's initials, "CBK").
    ...(layout.markers ? { geo_location_sources: [{ source: "cwfis", label_mode: "icon" }] } : {}),
  };
  return {
    views: [
      {
        title: text.overview,
        path: "overview",
        icon: "mdi:shield-home",
        type: "sections",
        max_columns: 3,
        sections: [
          ...layout.zones.map((zone) => zoneSection(zone, layout.national, text, layout.miles)),
          { type: "grid", column_span: 3, cards: [{ type: "markdown", text_only: true, content: `<small>${note}</small>` }] },
        ],
      },
      { title: text.map, path: "map", icon: "mdi:map", type: "panel", cards: [map] },
      seasonView(layout, text),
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
    description: "Wildfires and smoke near you, a map of every active fire, and Canada's season.",
    documentationURL:
      "https://github.com/soullink9/HA-Marketplace-CWFIS/blob/main/docs/Dashboards-and-Automations.md",
  });
}
