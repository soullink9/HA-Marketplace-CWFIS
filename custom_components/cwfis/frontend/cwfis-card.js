/* The CWFIS dashboard's own card: the lists, bars and charts Home Assistant's cards can't make.
 *
 * `custom:cwfis-card` draws one thing, picked by `show`:
 *   smoke      a zone's PM2.5 forecast, hour by hour for 48 hours
 *   fires      a table of fires: `list` is a zone's ("zone"), "largest", "largest_active" or "new_today", or `entity`
 *              names an entity with a `fires` attribute
 *   stages     Canada's active fires by stage of control
 *   compare    this season against the same date last year
 *   provinces  every province's numbers
 *   waiting    says CWFIS isn't ready, and reloads the page once it is
 *
 * Its data comes from the integration's `cwfis/dashboard/data` subscription (dashboard.py), shared by every card on
 * the page. Plain JavaScript: no framework, no build step, nothing downloaded. Text from the servers only ever goes in
 * as text (textContent), never as HTML.
 *
 * The functions before the element are pure and tested by tests/frontend/cwfis-card.test.mjs.
 */

const KM_PER_MILE = 1.609344;

// The card's own words. Air quality levels come from Home Assistant's translations. The French is AI-generated.
export const TEXTS = {
  en: {
    fire: "Fire",
    distance: "Distance",
    size: "Size",
    updated: "as of {date}",
    stages: { OC: "Out of control", BH: "Being held", UC: "Under control", EX: "Out" },
    unknown: "Unknown",
    none: {
      zone: "No active fires in the alert radius.",
      largest: "No fires reported yet this season.",
      largest_active: "No active fires in Canada right now.",
      new_today: "No new fires reported today.",
      entity: "No fires upwind.",
    },
    noToday: "Today's new fires aren't known right now.",
    noWind: "The wind direction isn't known right now.",
    more: "The closest {shown} of {count} fires.",
    activeFires: "active fires",
    noActive: "No active fires in Canada right now.",
    noForecast: "The smoke forecast isn't available right now.",
    peak: "Peak {pm25} µg/m³, {when}",
    clean: "At most {pm25} µg/m³ over the next 48 hours",
    table: "Show as a table",
    time: "Time",
    level: "Level",
    fires: "Fires",
    area: "Area burned",
    thisYear: "This year",
    lastYear: "Same date last year",
    noLastYear: "Last year's numbers aren't available right now.",
    province: "Province",
    active: "Active",
    uncontrolled: "Out of control",
    today: "Today",
    season: "Season",
    burned: "Burned (ha)",
    loading: "Waiting for data from CWFIS…",
    notReady: "CWFIS isn't ready. Check that it's set up under Settings → Devices & services. This page fills in by itself once it is.",
  },
  fr: {
    fire: "Incendie",
    distance: "Distance",
    size: "Superficie",
    updated: "au {date}",
    stages: { OC: "Hors contrôle", BH: "Contenu", UC: "Maîtrisé", EX: "Éteint" },
    unknown: "Inconnu",
    none: {
      zone: "Aucun incendie actif dans le rayon d'alerte.",
      largest: "Aucun incendie signalé cette saison.",
      largest_active: "Aucun incendie actif au Canada en ce moment.",
      new_today: "Aucun nouvel incendie signalé aujourd'hui.",
      entity: "Aucun incendie au vent.",
    },
    noToday: "Les nouveaux incendies du jour ne sont pas connus en ce moment.",
    noWind: "La direction du vent n'est pas connue en ce moment.",
    more: "Les {shown} plus proches de {count} incendies.",
    activeFires: "incendies actifs",
    noActive: "Aucun incendie actif au Canada en ce moment.",
    noForecast: "Les prévisions de fumée ne sont pas disponibles en ce moment.",
    peak: "Maximum de {pm25} µg/m³, {when}",
    clean: "Au plus {pm25} µg/m³ au cours des 48 prochaines heures",
    table: "Afficher en tableau",
    time: "Heure",
    level: "Niveau",
    fires: "Incendies",
    area: "Superficie brûlée",
    thisYear: "Cette année",
    lastYear: "Même date l'an dernier",
    noLastYear: "Les chiffres de l'an dernier ne sont pas disponibles en ce moment.",
    province: "Province",
    active: "Actifs",
    uncontrolled: "Hors contrôle",
    today: "Aujourd'hui",
    season: "Saison",
    burned: "Brûlé (ha)",
    loading: "En attente des données du SCIFV…",
    notReady:
      "Le SCIFV n'est pas prêt. Vérifiez qu'il est configuré sous Paramètres → Appareils et services. Cette page se remplira d'elle-même ensuite.",
  },
};

/** `text` with its {placeholders} filled in. */
export const fill = (text, values) => text.replace(/{(\w+)}/g, (_, key) => values[key]);

/** A number for this language: one decimal below 10, whole above ("8.4", "1,240", "1 240"). */
export function formatNumber(value, language) {
  return new Intl.NumberFormat(language === "fr" ? "fr-CA" : "en-CA", {
    maximumFractionDigits: Math.abs(value) < 9.95 ? 1 : 0,
  }).format(value);
}

/** "26 mi NNW" or "42 km NNO"; a dash when it isn't known. */
export function formatDistance(row, miles, language) {
  if (row.distance == null) return "–";
  const shown = formatNumber(Math.round(miles ? row.distance / KM_PER_MILE : row.distance), language);
  const direction = language === "fr" ? row.direction?.replaceAll("W", "O") : row.direction;
  return `${shown} ${miles ? "mi" : "km"} ${direction ?? ""}`.trim();
}

/** The rows of an entity's `fires` attribute, in the shape the subscription's lists have. */
export function attributeRows(fires) {
  const stages = { "Out of control": "OC", "Being held": "BH", "Under control": "UC" };
  return (fires ?? []).map((fire) => {
    const [year, ...rest] = String(fire.fire).split("_"); // "2026_BC_2026_K71668" is BC K71668
    return {
      fire: rest.length ? rest.filter((part) => part !== year).join(" ") : year,
      stage: stages[fire.stage_of_control] ?? fire.stage_of_control,
      size: fire.size_ha,
      distance: fire.distance_km,
      direction: fire.direction,
      updated: fire.status_date,
      entity: null,
    };
  });
}

/** A clean top for an axis that has to reach `value`, never under `least`: 1, 2 or 5 times a power of ten, or 10. */
export function niceMax(value, least = 0) {
  const target = Math.max(value, least);
  const power = 10 ** Math.floor(Math.log10(target || 1));
  return [1, 2, 4, 5, 10].map((step) => step * power).find((step) => step >= target);
}

/** The status colour (see STYLE) of an air quality severity; the US scale has six levels, Canada's four. */
export const severityColour = (severity) => ["good", "warning", "serious", "critical"][Math.min(severity, 3)];

/** The provinces with anything to show, busiest first: by active fires, then by area burned. */
export const sortProvinces = (provinces) => [...provinces].sort((a, b) => b.active - a.active || b.area - a.area);

const STYLE = `
  :host { display: block; container-type: inline-size; --good: #0aac23; --warning: #fbb315; --serious: #f18a59; --critical: #dc3c3d;
    --accent: #257de0; --muted: var(--disabled-text-color, #bdbdbd); }
  ha-card { padding: 16px; height: 100%; box-sizing: border-box; overflow: hidden; }
  h2 { margin: 0 0 4px; font-size: 16px; font-weight: 500; line-height: 24px; }
  p { margin: 0; line-height: 20px; }
  .second { color: var(--secondary-text-color); font-size: 14px; }
  td .second { font-size: 12px; line-height: 18px; }
  .scroll { overflow-x: auto; margin-top: 8px; }
  table { border-collapse: collapse; width: 100%; font-size: 14px; }
  th { color: var(--secondary-text-color); font-weight: 500; text-align: start; }
  th, td { padding: 6px 8px; border-bottom: 1px solid var(--divider-color); white-space: nowrap; }
  tr:last-child td { border-bottom: 0; }
  th:first-child, td:first-child { padding-inline-start: 0; }
  th:last-child, td:last-child { padding-inline-end: 0; }
  .wrap { white-space: normal; }
  .number { text-align: end; font-variant-numeric: tabular-nums; }
  button { all: unset; cursor: pointer; text-decoration: underline; text-decoration-color: var(--divider-color);
    text-underline-offset: 3px; }
  button:focus-visible, .plot:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-inline-end: 6px;
    background: var(--muted); }
  .good { background: var(--good); } .warning { background: var(--warning); }
  .serious { background: var(--serious); } .critical { background: var(--critical); }
  .accent { background: var(--accent); } .muted { background: var(--muted); }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; margin-top: 8px; font-size: 14px; }
  .big { font-size: 32px; line-height: 40px; }
  .parts { display: flex; gap: 2px; height: 12px; margin-top: 8px; }
  .parts > * { border-radius: 4px; min-width: 4px; }
  .chart { position: relative; margin: 24px 0 0; padding-inline-start: 32px; }
  .plot { position: relative; display: flex; align-items: flex-end; height: 128px; touch-action: pan-y; }
  .line { position: absolute; inset-inline: 0; border-top: 1px solid var(--divider-color); }
  .line span { position: absolute; inset-inline-end: 100%; padding-inline-end: 8px; transform: translateY(-50%);
    font-size: 12px; color: var(--secondary-text-color); }
  .hour { position: relative; flex: 1; height: 100%; display: flex; align-items: flex-end; }
  .hour > div { width: calc(100% - 2px); max-width: 24px; min-height: 2px; border-radius: 3px 3px 0 0; }
  .hour.picked > div { filter: brightness(0.8); }
  .times { position: relative; height: 20px; font-size: 12px; color: var(--secondary-text-color); }
  .times span { position: absolute; top: 4px; white-space: nowrap; }
  .tip { position: absolute; bottom: calc(100% + 4px); z-index: 1; padding: 4px 8px; border-radius: 6px;
    background: var(--card-background-color); color: var(--primary-text-color); border: 1px solid var(--divider-color);
    font-size: 12px; white-space: nowrap; pointer-events: none; transform: translateX(-50%); }
  details { margin-top: 12px; font-size: 14px; }
  summary { cursor: pointer; color: var(--secondary-text-color); }
  details .scroll { max-height: 240px; overflow-y: auto; }
  .bars { display: grid; grid-template-columns: auto 1fr auto; gap: 4px 12px; align-items: center; margin-top: 8px;
    font-size: 14px; }
  .bars .bar { height: 12px; border-radius: 0 4px 4px 0; min-width: 2px; }
  .share { width: 25%; min-width: 48px; }
  .share div { height: 8px; border-radius: 0 4px 4px 0; }
  @container (max-width: 560px) { .wide { display: none; } } /* a phone: the columns that matter most */
`;

// ---------------------------------------------------------------------------------------------------------------------
// The data, shared by every card on the page. Home Assistant's connection subscribes again by itself after it drops.
// ---------------------------------------------------------------------------------------------------------------------
// `ready` is whether CWFIS is running right now; `data` is the last there was, so a reload doesn't empty the cards.
const store = { data: undefined, ready: false, cards: new Set(), subscribed: false };

function subscribe(hass) {
  if (store.subscribed) return;
  store.subscribed = true;
  hass.connection
    .subscribeMessage(
      (data) => {
        store.ready = Boolean(data); // null: CWFIS is reloading or can't be reached
        if (data || !store.data) store.data = data;
        for (const card of store.cards) card.render();
      },
      { type: "cwfis/dashboard/data" },
    )
    .catch(() => {
      store.subscribed = false; // the integration isn't there (yet)
      store.data = null;
      for (const card of store.cards) card.render();
    });
}

/** Make an element: its attributes (`onclick` and the like are listeners), then its children; text stays text. */
function el(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else if (value !== undefined) element.setAttribute(name, value);
  }
  element.append(...children.flat().filter((child) => child !== undefined && child !== null));
  return element;
}

const dot = (colour) => el("span", { class: `dot ${colour ?? ""}` });

const STAGE_COLOURS = { OC: "critical", BH: "warning", UC: "good" };

function define() {
  class CwfisCard extends HTMLElement {
    setConfig(config) {
      this._config = config;
      this._text = TEXTS[config.language] ?? TEXTS.en;
      if (this._hass) this.render();
    }

    set hass(hass) {
      const first = !this._hass;
      const entity = this._config?.entity;
      const changed = entity && this._hass?.states[entity] !== hass.states[entity];
      this._hass = hass;
      if (first) subscribe(hass);
      if (first || changed) this.render();
    }

    connectedCallback() {
      store.cards.add(this);
      if (this._hass) {
        subscribe(this._hass);
        this.render();
      }
    }

    disconnectedCallback() {
      store.cards.delete(this);
    }

    getCardSize() {
      return 4;
    }

    getGridOptions() {
      return { columns: "full", rows: "auto" };
    }

    render() {
      if (!this._config || !this._hass) return;
      if (!this.shadowRoot) {
        this.attachShadow({ mode: "open" }).append(el("style"), el("ha-card"));
        this.shadowRoot.firstChild.textContent = STYLE;
      }
      const open = this.shadowRoot.querySelector("details")?.open; // an update keeps the table open
      const { show, title } = this._config;
      const content = show === "waiting" || store.data || this._config.entity ? this[`_${show}`]() : this._message(store.data === null ? "notReady" : "loading");
      this.shadowRoot.lastChild.replaceChildren(...[title && el("h2", {}, title), ...[content].flat()].filter(Boolean));
      const details = this.shadowRoot.querySelector("details");
      if (details && open) details.open = true;
    }

    // --- helpers -----------------------------------------------------------------------------------------------------
    _message(key) {
      return el("p", { class: "second" }, this._text[key] ?? key);
    }

    _number(value) {
      return value == null ? "–" : formatNumber(value, this._config.language);
    }

    /** A moment in words, on the user's clock and in Home Assistant's time zone, like the sentences CWFIS writes. */
    _date(value, options) {
      const date = new Date(value);
      if (value == null || Number.isNaN(date.getTime())) return "–";
      const clock = this._hass.locale?.time_format;
      const language = this._config.language === "fr" ? "fr-CA" : "en-US";
      const twelve = options.hour && (clock === "12" || clock === "24") ? { hour12: clock === "12" } : {};
      return new Intl.DateTimeFormat(language, { timeZone: this._hass.config.time_zone, ...options, ...twelve }).format(date);
    }

    /** The name Home Assistant gives an air quality level, as on the Smoke impact tile. */
    _level(level) {
      const name = this._hass.localize?.(`component.cwfis.entity.sensor.smoke_impact.state.${level}`);
      return name || level.replaceAll("_", " ");
    }

    _table(columns, rows) {
      const cell = (tag, column, content) => el(tag, { class: [column.number && "number", column.wide && "wide", column.wrap && "wrap"].filter(Boolean).join(" ") }, content);
      return el(
        "div",
        { class: "scroll" },
        el(
          "table",
          {},
          el("thead", {}, el("tr", {}, columns.map((column) => cell("th", column, column.name)))),
          el("tbody", {}, rows.map((row) => el("tr", {}, columns.map((column) => cell("td", column, column.cell(row)))))),
        ),
      );
    }

    // --- what `show` can be --------------------------------------------------------------------------------------------
    _waiting() {
      // The dashboard was built while CWFIS wasn't ready; build it again now that it is. At most once a minute, so a
      // dashboard that can't be built never reloads in a loop.
      const key = "cwfis-reloaded";
      if (store.ready && Date.now() - Number(sessionStorage.getItem(key) ?? 0) > 60_000) {
        sessionStorage.setItem(key, String(Date.now()));
        location.reload();
      }
      return this._message("notReady");
    }

    _fires() {
      const { zone, list, entity, limit = 20, miles, language } = this._config;
      const text = this._text;
      const source = zone ? store.data.zones[zone] : undefined;
      const all = entity ? attributeRows(this._hass.states[entity]?.attributes.fires) : zone ? source?.fires : store.data[list];
      if (entity && ["unavailable", "unknown", undefined].includes(this._hass.states[entity]?.state)) return this._message("noWind");
      if (!all && list === "new_today") return this._message("noToday");
      if (!all?.length) return el("p", { class: "second" }, text.none[entity ? "entity" : zone ? "zone" : list]);
      const rows = all.slice(0, limit);
      const name = (row) => {
        const shown = row.fire ?? text.unknown;
        if (!row.entity || !this._hass.states[row.entity]) return shown;
        const more = () =>
          this.dispatchEvent(
            new CustomEvent("hass-more-info", { detail: { entityId: row.entity }, bubbles: true, composed: true }),
          );
        return el("button", { onclick: more }, shown);
      };
      const table = this._table(
        [
          // Two lines a row, so everything fits a phone without scrolling sideways.
          {
            name: text.fire,
            cell: (row) => [
              el("div", {}, name(row)),
              el("div", { class: "second" }, dot(STAGE_COLOURS[row.stage]), text.stages[row.stage] ?? row.stage ?? text.unknown),
            ],
          },
          { name: text.distance, number: true, cell: (row) => formatDistance(row, miles, language) },
          {
            name: text.size,
            number: true,
            cell: (row) => [
              el("div", {}, row.size == null ? "–" : `${this._number(row.size)} ha`),
              el("div", { class: "second" }, fill(text.updated, { date: this._date(row.updated, { month: "short", day: "numeric" }) })),
            ],
          },
        ],
        rows,
      );
      const count = source?.count ?? 0;
      return [table, count > rows.length && el("p", { class: "second" }, fill(text.more, { shown: rows.length, count: this._number(count) }))];
    }

    _stages() {
      const text = this._text;
      const { stages, season } = store.data;
      const parts = [
        ["OC", stages.out_of_control],
        ["BH", stages.being_held],
        ["UC", stages.under_control],
      ];
      const other = season.active - parts.reduce((sum, [, count]) => sum + count, 0); // a stage CWFIS doesn't know
      if (other > 0) parts.push(["other", other]);
      if (!season.active) return this._message("noActive");
      return [
        el("p", {}, el("span", { class: "big" }, this._number(season.active)), " ", el("span", { class: "second" }, text.activeFires)),
        el(
          "div",
          { class: "parts", "aria-hidden": "true" },
          parts.filter(([, count]) => count).map(([stage, count]) => el("div", { class: STAGE_COLOURS[stage] ?? "muted", style: `flex:${count}` })),
        ),
        el(
          "div",
          { class: "legend" },
          parts.map(([stage, count]) => el("span", {}, dot(STAGE_COLOURS[stage]), `${text.stages[stage] ?? text.unknown} `, el("b", {}, this._number(count)))),
        ),
      ];
    }

    _compare() {
      const text = this._text;
      const { season, last_year: before } = store.data;
      const measure = (name, now, then, unit) => {
        const most = Math.max(now, then ?? 0, 1);
        const bar = (label, value, colour) => [
          el("span", { class: "second" }, label),
          el("div", {}, el("div", { class: `bar ${colour}`, style: `width:${(100 * value) / most}%` })),
          el("span", { class: "number" }, `${this._number(value)}${unit}`),
        ];
        const change = then ? Math.round((100 * (now - then)) / then) : undefined;
        const signed = change === undefined ? "" : ` ${change > 0 ? "+" : change < 0 ? "−" : ""}${Math.abs(change)}%`;
        return el(
          "div",
          { style: "margin-top:12px" },
          el("div", {}, name, el("b", {}, signed)),
          el("div", { class: "bars" }, bar(text.thisYear, now, "accent"), then == null ? [] : bar(text.lastYear, then, "muted")),
        );
      };
      return [
        measure(text.fires, season.total, before?.total, ""),
        measure(text.area, season.area, before?.area, " ha"),
        before ? undefined : el("p", { class: "second", style: "margin-top:8px" }, text.noLastYear),
      ];
    }

    _provinces() {
      const text = this._text;
      const rows = sortProvinces(store.data.provinces);
      if (!rows.length) return el("p", { class: "second" }, text.none.largest);
      const most = Math.max(...rows.map((row) => row.area), 1);
      const numbers = [
        ["active", "active"],
        ["uncontrolled", "out_of_control"],
        ["today", "reported_today"],
        ["season", "total"],
        ["burned", "area"],
      ].map(([word, key]) => ({
        name: text[word],
        number: true,
        wide: word === "uncontrolled" || word === "today",
        cell: (row) => this._number(row[key]),
      }));
      const table = this._table(
        [
          { name: text.province, wrap: true, cell: (row) => row.name },
          ...numbers,
          { name: "", wide: true, cell: (row) => el("div", { class: "accent", style: `width:${(100 * row.area) / most}%` }) },
        ],
        rows,
      );
      for (const row of table.querySelectorAll("tr")) row.lastChild.classList.add("share");
      return table;
    }

    _smoke() {
      const text = this._text;
      const hours = store.data.zones[this._config.zone]?.smoke ?? [];
      if (!hours.length) return this._message("noForecast");
      const worst = hours.reduce((most, hour) => (hour.pm25 > most.pm25 ? hour : most));
      const when = (hour) => this._date(hour.time, { weekday: "long", hour: "numeric" });
      const top = niceMax(worst.pm25, 20);
      const level = (hour) => el("span", {}, dot(severityColour(hour.severity)), this._level(hour.level));

      // One tooltip for the whole chart: it follows the pointer, a finger or the arrow keys to the nearest hour.
      const tip = el("div", { class: "tip", hidden: "" });
      const bars = hours.map((hour) =>
        el("div", { class: "hour" }, el("div", { class: severityColour(hour.severity), style: `height:${(100 * hour.pm25) / top}%` })),
      );
      let picked = -1;
      const pick = (index) => {
        bars[picked]?.classList.remove("picked");
        picked = index;
        tip.hidden = index < 0;
        if (index < 0) return;
        bars[index].classList.add("picked");
        const hour = hours[index];
        tip.replaceChildren(el("b", {}, `${this._number(hour.pm25)} µg/m³`), ` ${when(hour)} · `, level(hour));
        // Kept inside the card at both ends.
        tip.style.left = `${Math.min(Math.max((100 * (index + 0.5)) / hours.length, 25), 72)}%`;
      };
      const plot = el(
        "div",
        {
          class: "plot",
          tabindex: "0",
          role: "img",
          "aria-label": fill(text.peak, { pm25: this._number(worst.pm25), when: when(worst) }),
          onpointermove: (event) => {
            const box = plot.getBoundingClientRect();
            pick(Math.min(Math.max(Math.floor(((event.clientX - box.left) / box.width) * hours.length), 0), hours.length - 1));
          },
          onpointerleave: () => pick(-1),
          onfocus: () => plot.matches(":focus-visible") && pick(Math.max(picked, 0)),
          onblur: () => pick(-1),
          onkeydown: (event) => {
            const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
            if (!step) return;
            event.preventDefault();
            pick(Math.min(Math.max(picked + step, 0), hours.length - 1));
          },
        },
        [0, 0.5, 1].map((part) => el("div", { class: "line", style: `bottom:${100 * part}%` }, el("span", {}, this._number(top * part)))),
        bars,
        tip,
      );
      // A time every 12 hours, from the first one; the last is left out when it would run off the edge.
      const times = hours
        .map((hour, index) => [hour, index])
        .filter(([, index]) => index % 12 === 0 && index < hours.length - 6)
        .map(([hour, index]) =>
          el("span", { style: `left:${(100 * index) / hours.length}%` }, this._date(hour.time, { weekday: "short", hour: "numeric" })),
        );
      const levels = [...new Map(hours.map((hour) => [hour.level, hour])).values()].sort((a, b) => a.severity - b.severity);
      const summary = worst.severity ? fill(text.peak, { pm25: this._number(worst.pm25), when: when(worst) }) : fill(text.clean, { pm25: this._number(worst.pm25) });
      return [
        el("p", { class: "second" }, summary),
        el("div", { class: "chart" }, plot, el("div", { class: "times" }, times)),
        el("div", { class: "legend" }, levels.map(level)),
        el(
          "details",
          {},
          el("summary", {}, text.table),
          this._table(
            [
              { name: text.time, cell: (hour) => this._date(hour.time, { weekday: "short", hour: "numeric" }) },
              { name: "µg/m³", number: true, cell: (hour) => this._number(hour.pm25) },
              { name: text.level, cell: level },
            ],
            hours,
          ),
        ),
      ];
    }
  }
  customElements.define("cwfis-card", CwfisCard);
}

// Only in a browser: the tests import this file without one.
if (typeof window !== "undefined" && !customElements.get("cwfis-card")) define();
