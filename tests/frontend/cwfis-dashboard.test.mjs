// The CWFIS dashboard strategy, without a browser: what buildDashboard() makes from the integration's layout.
// Run with: node --test tests/frontend/*.test.mjs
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
  maps: {},
  pm25: null,
};

/** Every card in a view, including those inside sections. */
const cards = (view) => [...(view.cards ?? []), ...(view.sections ?? []).flatMap((section) => section.cards)];

test("five views: overview, map, fires, smoke and Canada", () => {
  const { views } = buildDashboard(LAYOUT, "en");
  assert.deepEqual(
    views.map((view) => view.path),
    ["overview", "map", "fires", "smoke", "canada"],
  );
});

test("one section per zone, with the status card, its tiles, the forecast, the closest fires and the last week", () => {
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
  const own = cottage.cards.filter((card) => card.type === "custom:cwfis-card");
  assert.deepEqual(own.map((card) => [card.show, card.zone]), [["smoke", "zone.cottage"], ["fires", "zone.cottage"]]);
  assert.deepEqual(cottage.cards.at(-1).entities, ["sensor.cwfis_fire_threat_cottage", "sensor.cwfis_smoke_impact_cottage"]);
});

test("entities that don't exist leave no card behind", () => {
  const layout = { ...LAYOUT, zones: [{ name: "Home", zone: "zone.home", entities: {} }], national: {} };
  for (const view of buildDashboard(layout, "en").views) {
    assert.ok(cards(view).every((card) => card && card.type !== "tile"), view.path);
    // Sections left with only a heading aren't shown at all (the overview's note has no heading).
    assert.ok((view.sections ?? []).every((section) => section.cards.length > 1 || section.cards[0].type === "markdown"));
  }
});

test("the Canada view is never blank, even with every sensor disabled or hidden", () => {
  const canada = buildDashboard({ ...LAYOUT, national: {} }, "en").views.at(-1);
  const shown = cards(canada).filter((card) => card.type === "custom:cwfis-card").map((card) => card.list ?? card.show);
  assert.deepEqual(shown, ["stages", "compare", "largest", "provinces"]);
});

test("the map shows the zones and the fires as icons, or only the zones", () => {
  const map = buildDashboard(LAYOUT, "en").views[1].cards[0];
  assert.deepEqual(map.entities, [{ entity: "zone.home" }, { entity: "zone.cottage" }]);
  assert.deepEqual(map.geo_location_sources, [{ source: "cwfis", label_mode: "icon" }]);
  const without = buildDashboard({ ...LAYOUT, markers: false }, "en").views[1].cards[0];
  assert.equal(without.geo_location_sources, undefined);
});

test("distances follow Home Assistant's units", () => {
  const own = (layout) => buildDashboard(layout, "en").views.flatMap(cards).filter((card) => card.show);
  assert.ok(own(LAYOUT).every((card) => card.miles === false));
  assert.ok(own({ ...LAYOUT, miles: true }).every((card) => card.miles === true));
});

test("the Canada view has the season, the trend, every province and the maps; the smoke map is with the smoke", () => {
  const layout = {
    ...LAYOUT,
    provinces: [{ name: "Quebec", entities: { active: "sensor.a", area: "sensor.b" } }],
    maps: { smoke: "image.cwfis_smoke_map", fire_danger: "image.cwfis_fire_danger_map" },
  };
  const [, , , smoke, canada] = buildDashboard(layout, "en").views;
  const pictures = (view) => cards(view).filter((card) => card.type === "picture-entity").map((card) => card.entity);
  assert.deepEqual(pictures(smoke), ["image.cwfis_smoke_map"]);
  assert.deepEqual(pictures(canada), ["image.cwfis_fire_danger_map"]);
  assert.equal(cards(canada).filter((card) => card.type === "statistics-graph").length, 2);
  assert.ok(cards(canada).some((card) => card.entity === "sensor.a"));
  // Without any maps picked, it says where to pick them.
  assert.ok(cards(buildDashboard(LAYOUT, "en").views[4]).some((card) => card.content === TEXTS.en.noMaps));
});

test("the fires view lists each zone's fires, Canada's new and largest ones, and the alert log", () => {
  const fires = cards(buildDashboard(LAYOUT, "en").views[2]);
  const lists = fires.filter((card) => card.show === "fires").map((card) => card.zone ?? card.list);
  assert.deepEqual(lists, ["zone.home", "zone.cottage", "new_today", "largest_active"]);
  assert.deepEqual(fires.find((card) => card.type === "logbook").target, { entity_id: ["event.cwfis_fire_alert"] });
});

test("the smoke view adds your own sensor and the fires upwind when they're set", () => {
  const upwind = "binary_sensor.cwfis_fire_upwind";
  const layout = { ...LAYOUT, pm25: "sensor.outdoor", national: { ...LAYOUT.national, fire_upwind: upwind } };
  const smoke = cards(buildDashboard(layout, "en").views[3]);
  assert.ok(smoke.some((card) => card.type === "tile" && card.entity === "sensor.outdoor"));
  assert.ok(smoke.some((card) => card.show === "fires" && card.entity === upwind));
  assert.ok(!cards(buildDashboard(LAYOUT, "en").views[3]).some((card) => card.show === "fires"));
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

test("while CWFIS isn't ready it has the same tabs, each saying so", () => {
  // With fewer tabs, Home Assistant shows a blank page to anyone who had a later one open.
  const paths = (layout) => buildDashboard(layout, "en").views.map((view) => [view.path, view.title, view.icon]);
  assert.deepEqual(paths(null), paths(LAYOUT));
  for (const view of buildDashboard(null, "en").views) assert.equal(view.cards[0].show, "waiting");
});
