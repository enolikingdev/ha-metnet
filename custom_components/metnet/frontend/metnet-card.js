/*
 * MetNet.hu card for Home Assistant.
 *
 * Shows the latest reading of the MetNet station nearest to a configured
 * settlement. Served and auto-loaded by the MetNet.hu integration.
 *
 *   type: custom:metnet-card
 *   device_id: <optional, a MetNet device; the first one is used if omitted>
 *   name: <optional title>
 */

const SOURCE_URL = "https://www.metnet.hu/";
const STALE_MINUTES = 30;

const STRINGS = {
  hu: {
    humidity: "Páratartalom",
    wind_speed: "Szél",
    pressure: "Légnyomás",
    station: "Állomás",
    measured: "Mérve",
    ago_now: "most",
    ago_min: (n) => `${n} perce`,
    ago_hour: (n) => `${n} órája`,
    stale: "Régi adat",
    no_data: "Nincs friss adat az állomástól.",
    no_device:
      "Nem találok MetNet.hu eszközt. Előbb add hozzá az integrációt a Beállítások → Eszközök és szolgáltatások alatt.",
    source: "Forrás",
    card_name: "MetNet.hu időjárás",
    card_desc: "A legközelebbi MetNet állomás mérése.",
  },
  en: {
    humidity: "Humidity",
    wind_speed: "Wind",
    pressure: "Pressure",
    station: "Station",
    measured: "Measured",
    ago_now: "just now",
    ago_min: (n) => `${n} min ago`,
    ago_hour: (n) => `${n} h ago`,
    stale: "Stale data",
    no_data: "No recent data from the station.",
    no_device:
      "No MetNet.hu device found. Add the integration under Settings → Devices & services first.",
    source: "Source",
    card_name: "MetNet.hu weather",
    card_desc: "Reading of the nearest MetNet station.",
  },
};

const KEYS = [
  "temperature",
  "humidity",
  "wind_speed",
  "pressure",
  "last_update",
  "station",
  "station_distance",
];

// Accent hue along a temperature scale: cold blue -> teal -> green -> amber -> red.
const TEMP_STOPS = [
  [-15, 222],
  [0, 205],
  [10, 175],
  [18, 140],
  [25, 40],
  [32, 12],
];

function tempHue(t) {
  if (t == null || Number.isNaN(t)) return 205;
  if (t <= TEMP_STOPS[0][0]) return TEMP_STOPS[0][1];
  for (let i = 1; i < TEMP_STOPS.length; i++) {
    const [t1, h1] = TEMP_STOPS[i];
    const [t0, h0] = TEMP_STOPS[i - 1];
    if (t <= t1) return h0 + ((t - t0) / (t1 - t0)) * (h1 - h0);
  }
  return TEMP_STOPS[TEMP_STOPS.length - 1][1];
}

function esc(s) {
  return String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
}

function metnetDevices(hass) {
  const ids = new Set();
  for (const ent of Object.values(hass.entities || {})) {
    if (ent.platform === "metnet" && ent.device_id) ids.add(ent.device_id);
  }
  return [...ids];
}

class MetnetCard extends HTMLElement {
  static getStubConfig(hass) {
    const dev = metnetDevices(hass)[0];
    return dev ? { device_id: dev } : {};
  }

  setConfig(config) {
    this._config = { ...config };
    this._sig = null;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
  }

  set hass(hass) {
    this._hass = hass;
    const ents = this._entities();
    const sig = JSON.stringify([
      hass.language,
      hass.themes?.darkMode,
      Object.values(ents).map((id) => {
        const s = hass.states[id];
        return s && [s.state, s.attributes.station_url];
      }),
      Math.floor(Date.now() / 60000),
    ]);
    if (sig === this._sig) return;
    this._sig = sig;
    this._render(ents);
  }

  connectedCallback() {
    // Keep "x min ago" current between state changes.
    this._timer = setInterval(() => this._hass && (this.hass = this._hass), 60000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  getCardSize() {
    return 5;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  _t(key) {
    const lang = (this._hass?.language || "hu").startsWith("hu") ? "hu" : "en";
    return STRINGS[lang][key];
  }

  _deviceId() {
    return this._config.device_id || metnetDevices(this._hass)[0];
  }

  _entities() {
    const dev = this._deviceId();
    const out = {};
    if (!dev) return out;
    for (const ent of Object.values(this._hass.entities || {})) {
      if (ent.platform !== "metnet" || ent.device_id !== dev) continue;
      if (KEYS.includes(ent.translation_key)) out[ent.translation_key] = ent.entity_id;
    }
    return out;
  }

  _num(entityId, fallbackDigits = 0) {
    const s = this._hass.states[entityId];
    if (!s) return null;
    const v = Number.parseFloat(s.state);
    if (Number.isNaN(v)) return null;
    const p = this._hass.entities?.[entityId]?.display_precision;
    const digits = p ?? fallbackDigits;
    return {
      value: v,
      text: new Intl.NumberFormat(this._hass.locale?.language || this._hass.language, {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      }).format(v),
      unit: s.attributes.unit_of_measurement || "",
    };
  }

  _placeName() {
    if (this._config.name) return this._config.name;
    const dev = this._hass.devices?.[this._deviceId()];
    const name = dev?.name_by_user || dev?.name || "MetNet";
    return name.replace(/^MetNet\s+/, "");
  }

  _ago(date) {
    const min = Math.max(0, Math.round((Date.now() - date.getTime()) / 60000));
    if (min < 1) return this._t("ago_now");
    if (min < 90) return this._t("ago_min")(min);
    return this._t("ago_hour")(Math.round(min / 60));
  }

  _moreInfo(entityId) {
    const ev = new Event("hass-more-info", { bubbles: true, composed: true });
    ev.detail = { entityId };
    this.dispatchEvent(ev);
  }

  _render(ents) {
    const root = this.shadowRoot;
    if (!root) return;
    const hass = this._hass;

    if (!this._deviceId()) {
      root.innerHTML = `${STYLE}<ha-card><div class="empty">${esc(this._t("no_device"))}</div>${this._footer(null)}</ha-card>`;
      return;
    }

    const temp = this._num(ents.temperature, 1);
    const stationState = hass.states[ents.station];
    const attrs = (hass.states[ents.temperature] || stationState)?.attributes || {};
    const stationName = stationState?.state && !["unavailable", "unknown"].includes(stationState.state)
      ? stationState.state
      : attrs.station;
    const dist = attrs.station_distance_km;
    const distText =
      dist != null
        ? `${new Intl.NumberFormat(hass.locale?.language || hass.language, { maximumFractionDigits: 1 }).format(dist)} km`
        : "";

    const tsState = hass.states[ents.last_update]?.state;
    const ts = tsState && !Number.isNaN(Date.parse(tsState)) ? new Date(tsState) : null;
    const stale = ts ? Date.now() - ts.getTime() > STALE_MINUTES * 60000 : false;
    const timeText = ts
      ? new Intl.DateTimeFormat(hass.locale?.language || hass.language, {
          hour: "2-digit",
          minute: "2-digit",
        }).format(ts)
      : "";

    const hue = tempHue(temp?.value);

    const chip = (key, icon) => {
      // A station that does not measure a quantity reports "unknown": leave it out.
      if (!ents[key] || hass.states[ents[key]]?.state === "unknown") return "";
      const n = this._num(ents[key], key === "pressure" ? 1 : 0);
      return `
        <button class="chip" data-entity="${esc(ents[key])}" aria-label="${esc(this._t(key))}: ${n ? esc(n.text + " " + n.unit) : "–"}">
          <span class="chip-label"><ha-icon icon="${icon}" aria-hidden="true"></ha-icon>${esc(this._t(key))}</span>
          <span class="chip-value">${n ? esc(n.text) : "–"}<span class="unit">${n ? esc(n.unit) : ""}</span></span>
        </button>`;
    };

    root.innerHTML = `${STYLE}
      <ha-card style="--metnet-hue:${hue.toFixed(0)}">
        <div class="where">
          <div class="place">${esc(this._placeName())}</div>
          ${
            stationName
              ? `<div class="station">
                  <ha-icon icon="mdi:map-marker-radius-outline" aria-hidden="true"></ha-icon>
                  <span>${esc(stationName)}${distText ? ` · ${esc(distText)}` : ""}</span>
                </div>`
              : ""
          }
        </div>
        <button class="temp" data-entity="${esc(ents.temperature || "")}" aria-label="${temp ? esc(temp.text + " " + temp.unit) : esc(this._t("no_data"))}">
          ${
            temp
              ? `<span class="temp-value">${esc(temp.text)}</span><span class="temp-unit">${esc(temp.unit)}</span>`
              : `<span class="temp-value muted">–</span>`
          }
        </button>
        ${temp ? "" : `<div class="empty">${esc(this._t("no_data"))}</div>`}
        <div class="chips">
          ${chip("humidity", "mdi:water-percent")}
          ${chip("wind_speed", "mdi:weather-windy")}
          ${chip("pressure", "mdi:gauge")}
        </div>
        ${this._footer(ts ? { timeText, ago: this._ago(ts), stale } : null)}
      </ha-card>`;

    root.querySelectorAll("[data-entity]").forEach((el) => {
      if (!el.dataset.entity) return;
      el.addEventListener("click", () => this._moreInfo(el.dataset.entity));
    });
  }

  _footer(time) {
    const stationUrl = this._hass && Object.values(this._entities())
      .map((id) => this._hass.states[id]?.attributes?.station_url)
      .find(Boolean);
    // Only allow https links from the API (blocks javascript:, data:, etc.).
    const safeUrl = (() => {
      try {
        return new URL(stationUrl).protocol === "https:" ? stationUrl : SOURCE_URL;
      } catch (_e) {
        return SOURCE_URL;
      }
    })();
    return `
      <div class="footer">
        <span class="time ${time?.stale ? "stale" : ""}">
          ${
            time
              ? `${time.stale ? `<ha-icon icon="mdi:clock-alert-outline" aria-hidden="true"></ha-icon><span>${esc(this._t("stale"))} · </span>` : ""}
                 <span>${esc(this._t("measured"))} ${esc(time.timeText)} (${esc(time.ago)})</span>`
              : ""
          }
        </span>
        <a class="source" href="${esc(safeUrl)}" target="_blank" rel="noopener noreferrer">
          ${esc(this._t("source"))}: MetNet.hu
        </a>
      </div>`;
  }
}

const STYLE = `
<style>
  :host { display: block; }
  ha-card {
    overflow: hidden;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 14px;
    background:
      linear-gradient(160deg,
        hsla(var(--metnet-hue, 205), 75%, 55%, 0.20) 0%,
        hsla(var(--metnet-hue, 205), 75%, 55%, 0.05) 55%,
        transparent 100%),
      var(--ha-card-background, var(--card-background-color));
    font-variant-numeric: tabular-nums;
  }
  button {
    font: inherit;
    color: inherit;
    background: none;
    border: 0;
    padding: 0;
    cursor: pointer;
    text-align: inherit;
    -webkit-tap-highlight-color: transparent;
    touch-action: manipulation;
  }
  button:focus-visible, a:focus-visible {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
    border-radius: 12px;
  }
  .where { min-width: 0; }
  .place {
    font-size: 1.25rem;
    font-weight: 600;
    line-height: 1.3;
    color: var(--primary-text-color);
  }
  .station {
    display: flex;
    align-items: center;
    gap: 4px;
    margin-top: 2px;
    font-size: 0.875rem;
    line-height: 1.4;
    color: var(--secondary-text-color);
  }
  .station ha-icon { --mdc-icon-size: 16px; flex: none; }
  .station span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .temp {
    display: flex;
    align-items: flex-start;
    min-height: 44px;
    align-self: flex-start;
    border-radius: 12px;
    color: var(--primary-text-color);
  }
  .temp-value {
    font-size: 3.5rem;
    font-weight: 300;
    line-height: 1;
    letter-spacing: -0.02em;
  }
  .temp-unit {
    font-size: 1.25rem;
    font-weight: 400;
    margin: 4px 0 0 2px;
    color: var(--secondary-text-color);
  }
  .muted { color: var(--secondary-text-color); }
  .chips {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(96px, 1fr));
    gap: 8px;
  }
  .chip {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-height: 44px;
    padding: 10px 12px;
    border-radius: 12px;
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.1));
    transition: background-color 150ms ease-out;
  }
  .chip:hover { background: rgba(var(--rgb-primary-color, 3, 169, 244), 0.12); }
  .chip-label {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 0.75rem;
    line-height: 1.3;
    color: var(--secondary-text-color);
  }
  .chip-label ha-icon { --mdc-icon-size: 16px; flex: none; }
  .chip-value {
    font-size: 1.125rem;
    font-weight: 500;
    line-height: 1.3;
    color: var(--primary-text-color);
    white-space: nowrap;
  }
  .unit {
    font-size: 0.8125rem;
    font-weight: 400;
    margin-left: 3px;
    color: var(--secondary-text-color);
  }
  .empty {
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  .footer {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 4px 12px;
    font-size: 0.8125rem;
    line-height: 1.4;
    color: var(--secondary-text-color);
  }
  .time { display: flex; align-items: center; gap: 4px; }
  .time ha-icon { --mdc-icon-size: 16px; }
  .time.stale { color: var(--warning-color, #b26a00); }
  .source {
    display: inline-flex;
    align-items: center;
    min-height: 32px;
    color: var(--primary-color);
    text-decoration: none;
    font-weight: 500;
  }
  .source:hover { text-decoration: underline; }
  @media (prefers-reduced-motion: reduce) {
    .chip { transition: none; }
  }
</style>`;

if (!customElements.get("metnet-card")) {
  customElements.define("metnet-card", MetnetCard);
  let stored = null;
  try {
    stored = JSON.parse(localStorage.getItem("selectedLanguage"));
  } catch (_e) {
    stored = null;
  }
  const pageLang = stored || document.documentElement.lang || navigator.language || "hu";
  const lang = pageLang.startsWith("hu") ? "hu" : "en";
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "metnet-card",
    name: STRINGS[lang].card_name,
    description: STRINGS[lang].card_desc,
    preview: true,
    // HA 2026.6+: offer the card in the "by entity" tab for MetNet entities.
    getEntitySuggestion: (hass, entityId) => {
      const ent = hass.entities?.[entityId];
      if (ent?.platform !== "metnet" || !ent.device_id) return null;
      return { config: { type: "custom:metnet-card", device_id: ent.device_id } };
    },
    documentationURL: "https://github.com/enolikingdev/ha-metnet",
  });
}
