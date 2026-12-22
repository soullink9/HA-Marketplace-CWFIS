// The CWFIS dashboard strategy, without a browser: what buildDashboard() makes from the integration's layout.
// Run with: node --test tests/frontend/
import assert from "node:assert/strict";
import { test } from "node:test";

import { TEXTS, buildDashboard, pickLanguage } from "../../custom_components/cwfis/frontend/cwfis-dashboard.js";

const zone = (name, id, suffix = "") => ({
  name,
  zone: id,
  entities: {
    fire_threat: `sensor.cwfis_fire_threat${suffix}`,
    smoke_impact: `sensor.cwfis_smoke_impact${suffix}`,
    nearest: `sensor.cwfis_nearest_active_fire${suffix}`,
    nearby: `sensor.cwfis_active_fires_nearby${suffix}`,
  },
});

const LAYOUT = {
  language: "auto",
  miles: false,
  markers: true,
  zones: [zone("Home", "zone.home"), zone("Cottage", "zone.cottage", "_cottage")],
  national: {
    active: "sensor.cwfis_active_fires",
    area: "sensor.cwfis_area_burned",
    smoke_forecast: "sensor.cwfis_smoke_forecast_pm2_5_24h_max",
    fire_alert: "event.cwfis_fire_alert",
  },
  provinces: [],
  maps: [],
};

/** Every card in a view, including those inside sections. */
const cards = (view) => [...(view.cards ?? []), ...(view.sections ?? []).flatMap((section) => section.cards)];

test("three views: overview, map and Canada", () => {
  const { views } = buildDashboard(LAYOUT, "en");
  assert.deepEqual(
    views.map((view) => view.path),
    ["overview", "map", "canada"],
  );
});

test("one section per zone, with the status card, its tiles and the closest fires", () => {
  const [overview] = buildDashboard(LAYOUT, "en").views;
  const [home, cottage] = overview.sections;
  assert.equal(home.cards[0].heading, "Home");
  assert.equal(cottage.cards[0].heading, "Cottage");
  const tiles = home.cards.filter((card) => card.type === "tile").map((card) => card.entity);
  assert.deepEqual(tiles.slice(0, 2), ["sensor.cwfis_fire_threat", "sensor.cwfis_smoke_impact"]);
  // Home also shows the smoke forecast; the cottage doesn't.
  assert.ok(tiles.includes("sensor.cwfis_smoke_forecast_pm2_5_24h_max"));
  assert.ok(!cottage.cards.some((card) => card.entity === "sensor.cwfis_smoke_forecast_pm2_5_24h_max"));
  // Tiles show the entity's own name, without "CWFIS".
  assert.deepEqual(home.cards.find((card) => card.type === "tile").name, { type: "entity" });
  const status = home.cards[1];
  assert.match(status.content, /state_attr\('sensor.cwfis_fire_threat', 'reason'\)/);
  assert.match(status.content, /state_attr\('sensor.cwfis_smoke_impact', 'summary'\)/);
  assert.match(status.content, new RegExp(TEXTS.en.allClear));
  const closest = home.cards.at(-1);
  assert.equal(closest.title, TEXTS.en.closest);
  assert.deepEqual(closest.visibility, [{ condition: "numeric_state", entity: "sensor.cwfis_active_fires_nearby", above: 0 }]);
});

test("entities that don't exist leave no card behind", () => {
  const layout = { ...LAYOUT, zones: [{ name: "Home", zone: "zone.home", entities: {} }], national: {} };
  const [overview, , canada] = buildDashboard(layout, "en").views;
  assert.deepEqual(overview.sections[0].cards.map((card) => card.type), ["heading"]);
  assert.ok(cards(canada).every((card) => card.type !== "tile" || card.entity));
  // Sections left with only a heading aren't shown at all.
  assert.ok(canada.sections.every((section) => section.cards.length > 1));
});

test("the map shows the zones and the fires as icons, or only the zones", () => {
  const map = buildDashboard(LAYOUT, "en").views[1].cards[0];
  assert.deepEqual(map.entities, [{ entity: "zone.home" }, { entity: "zone.cottage" }]);
  assert.deepEqual(map.geo_location_sources, [{ source: "cwfis", label_mode: "icon" }]);
  const without = buildDashboard({ ...LAYOUT, markers: false }, "en").views[1].cards[0];
  assert.equal(without.geo_location_sources, undefined);
});

test("distances follow Home Assistant's units", () => {
  const km = buildDashboard(LAYOUT, "en").views[0].sections[0].cards.at(-1).content;
  const miles = buildDashboard({ ...LAYOUT, miles: true }, "en").views[0].sections[0].cards.at(-1).content;
  assert.match(km, /\* 1\) \| round\(0\) \| int }} km/);
  assert.match(miles, /\* 0\.621\d*\) \| round\(0\) \| int }} mi/);
});

test("the Canada view has the season, the trend, every province, maps and the alert log", () => {
  const layout = {
    ...LAYOUT,
    provinces: [{ name: "Quebec", entities: { active: "sensor.a", area: "sensor.b" } }],
    maps: ["image.cwfis_smoke_map"],
  };
  const canada = buildDashboard(layout, "en").views[2];
  const types = cards(canada).map((card) => card.type);
  for (const type of ["statistics-graph", "markdown", "picture-entity", "logbook"]) assert.ok(types.includes(type), type);
  assert.ok(cards(canada).some((card) => card.entity === "sensor.a"));
});

test("the language: the setting, else the user's, else English", () => {
  assert.equal(pickLanguage("auto", "fr"), "fr");
  assert.equal(pickLanguage("auto", "fr-CA"), "fr");
  assert.equal(pickLanguage("en", "fr"), "en");
  assert.equal(pickLanguage("fr", "en"), "fr");
  assert.equal(pickLanguage("auto", "de"), "en");
  assert.equal(pickLanguage(undefined, undefined), "en");
});

test("French says it's AI-generated, and both languages have the same words", () => {
  assert.deepEqual(Object.keys(TEXTS.fr).sort(), Object.keys(TEXTS.en).sort());
  const french = buildDashboard({ ...LAYOUT, language: "fr" }, "en").views[0];
  assert.equal(french.title, "Aperçu");
  assert.match(JSON.stringify(french.sections.at(-1)), /générée par IA/);
  assert.doesNotMatch(JSON.stringify(buildDashboard(LAYOUT, "en").views[0]), /IA/);
});

test("before CWFIS is set up, it says what to do", () => {
  const { views } = buildDashboard(null, "en");
  assert.equal(views.length, 1);
  assert.match(views[0].cards[0].content, /Devices & services/);
});
