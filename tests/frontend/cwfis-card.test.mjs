// The CWFIS card's own calculations, without a browser. Run with: node --test tests/frontend/*.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  TEXTS,
  attributeRows,
  fill,
  formatDistance,
  formatNumber,
  niceMax,
  severityColour,
  sortProvinces,
} from "../../custom_components/cwfis/frontend/cwfis-card.js";

test("numbers: one decimal below 10, whole above, in each language's style", () => {
  assert.equal(formatNumber(8.44, "en"), "8.4");
  assert.equal(formatNumber(1240.4, "en"), "1,240");
  assert.equal(formatNumber(8.44, "fr"), "8,4");
  assert.match(formatNumber(1240, "fr"), /^1\s240$/);
});

test("distances follow Home Assistant's units, and French writes west as O", () => {
  const row = { distance: 42, direction: "NNW" };
  assert.equal(formatDistance(row, false, "en"), "42 km NNW");
  assert.equal(formatDistance(row, true, "en"), "26 mi NNW");
  assert.equal(formatDistance(row, false, "fr"), "42 km NNO");
  assert.equal(formatDistance({ distance: null, direction: null }, false, "en"), "–");
});

test("an entity's fires are read like the subscription's", () => {
  const fires = [
    { fire: "2026_BC_2026_K71668", stage_of_control: "Being held", size_ha: 12, distance_km: 30, direction: "N", status_date: "2026-10-12" },
    { fire: "17", stage_of_control: "Mystery", size_ha: null, distance_km: 31, direction: "S", status_date: null },
  ];
  const [known, odd] = attributeRows(fires);
  assert.deepEqual([known.fire, known.stage, known.size, known.distance], ["BC K71668", "BH", 12, 30]);
  assert.deepEqual([odd.fire, odd.stage, odd.size], ["17", "Mystery", null]);
  assert.deepEqual(attributeRows(undefined), []);
});

test("the chart's axis ends on a round number that fits the highest bar", () => {
  assert.equal(niceMax(3, 20), 20);
  assert.equal(niceMax(74, 20), 100);
  assert.equal(niceMax(100, 20), 100);
  assert.equal(niceMax(101, 20), 200);
  assert.equal(niceMax(0), 1);
});

test("every severity has a colour, on both air quality scales", () => {
  assert.deepEqual([0, 1, 2, 3, 4, 5].map(severityColour), ["good", "warning", "serious", "critical", "critical", "critical"]);
});

test("provinces are sorted busiest first, without changing the data", () => {
  const provinces = [
    { name: "A", active: 0, area: 5 },
    { name: "B", active: 2, area: 1 },
    { name: "C", active: 0, area: 9 },
  ];
  assert.deepEqual(sortProvinces(provinces).map((province) => province.name), ["B", "C", "A"]);
  assert.equal(provinces[0].name, "A");
});

test("both languages have the same words with the same placeholders", () => {
  const flat = (words, prefix = "") =>
    Object.entries(words).flatMap(([key, value]) =>
      typeof value === "object" ? flat(value, `${prefix}${key}.`) : [[prefix + key, (value.match(/{\w+}/g) ?? []).sort().join()]],
    );
  assert.deepEqual(flat(TEXTS.fr).sort(), flat(TEXTS.en).sort());
  assert.equal(fill(TEXTS.en.more, { shown: 5, count: "1,200" }), "The closest 5 of 1,200 fires.");
});
