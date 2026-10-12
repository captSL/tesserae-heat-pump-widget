function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function number(value, unit = "", digits = 1) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) {
    return "—";
  }
  const formatted = new Intl.NumberFormat(undefined, {
    maximumFractionDigits: digits,
  }).format(Number(value));
  return `${formatted}${unit ? ` ${escapeHtml(unit)}` : ""}`;
}

function titleCase(value) {
  if (!value) return "—";
  return String(value)
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function temperature(item) {
  if (!item || item.value === null || item.value === undefined) return "—";
  return number(item.value, item.unit || "°C");
}

function measurement(item) {
  if (!item || item.value === null || item.value === undefined) return "—";
  return number(item.value, item.unit);
}

function metric(label, value, detail = "") {
  return `<div class="metric"><span class="label">${escapeHtml(label)}</span><strong>${value}</strong>${detail ? `<span class="detail">${escapeHtml(detail)}</span>` : ""}</div>`;
}

export default function render(shadow, ctx) {
  const data = ctx.data || {};
  const size = ["xs", "sm", "md", "lg"].includes(ctx.size) ? ctx.size : "md";
  const compressor = data.compressor || {};
  const heating = data.heating || {};
  const hotWater = data.hot_water || {};
  const temperatures = data.temperatures || {};
  const energy = data.energy || {};
  const spf = data.seasonal_spf || {};
  const active = compressor.active;
  const statusText = active === null || active === undefined
    ? "Status unavailable"
    : active ? "Compressor running" : "Compressor idle";
  const statusClass = active ? "active" : active === false ? "idle" : "unknown";
  const mode = (value) => escapeHtml(titleCase(value));

  shadow.innerHTML = `
    <style>
      :host { display:block; color:var(--text, #202522); font:inherit; }
      * { box-sizing:border-box; }
      .card { background:var(--bg, #fff); border:1px solid var(--line, #d7ddd8); border-radius:12px; padding:14px; height:100%; overflow:hidden; }
      .head { display:flex; align-items:flex-start; justify-content:space-between; gap:8px; margin-bottom:12px; }
      h2 { font-size:1.05rem; line-height:1.2; margin:0 0 3px; font-weight:700; }
      .time, .detail, .label { color:var(--muted, #66716a); }
      .time { font-size:.75rem; }
      .status { white-space:nowrap; border-radius:999px; border:1px solid currentColor; padding:4px 7px; font-size:.7rem; font-weight:650; }
      .active { color:var(--accent, #26734d); }
      .idle { color:var(--muted, #66716a); }
      .unknown { color:var(--muted, #66716a); opacity:.75; }
      .section { border-top:1px solid var(--line, #d7ddd8); padding-top:10px; margin-top:10px; }
      .section-title { color:var(--muted, #66716a); font-size:.68rem; font-weight:700; letter-spacing:.06em; text-transform:uppercase; margin:0 0 7px; }
      .grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; }
      .metric { min-width:0; display:flex; flex-direction:column; gap:2px; }
      .label { font-size:.7rem; }
      strong { font-size:.96rem; line-height:1.15; font-variant-numeric:tabular-nums; }
      .detail { font-size:.67rem; }
      .modes { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; }
      .xs .card { padding:10px; border-radius:9px; }
      .xs h2 { font-size:.93rem; }
      .xs .head { margin-bottom:8px; }
      .xs .section { margin-top:7px; padding-top:7px; }
      .xs .label { font-size:.65rem; }
      .xs strong { font-size:.84rem; }
      .xs .detail { display:none; }
      .xs .status { font-size:.62rem; padding:3px 5px; }
      @media (min-width:520px) {
        .wide-grid { grid-template-columns:repeat(3,minmax(0,1fr)); }
      }
    </style>
    <article class="${size}">
      <div class="card">
        <header class="head">
          <div><h2>${escapeHtml(data.place || "Heat pump")}</h2><div class="time">${escapeHtml(data.time || "")}</div></div>
          <span class="status ${statusClass}">${escapeHtml(statusText)}</span>
        </header>
        <section class="modes">
          ${metric("Heating", mode(heating.mode), heating.target_temperature == null ? "" : `Target ${number(heating.target_temperature, "°C")}`)}
          ${metric("Hot water", mode(hotWater.mode), hotWater.target_temperature == null ? "" : `Target ${number(hotWater.target_temperature, "°C")}`)}
        </section>
        <section class="section">
          <h3 class="section-title">Temperatures</h3>
          <div class="grid wide-grid">
            ${metric("Outdoor", temperature(temperatures.outdoor))}
            ${metric("Flow", temperature(temperatures.flow))}
            ${metric("Return", temperature(temperatures.return))}
            ${metric("Hot-water tank", temperatures.hot_water && temperatures.hot_water.available ? temperature(temperatures.hot_water) : hotWater.current_temperature == null ? "—" : number(hotWater.current_temperature, "°C"))}
            ${metric("Buffer", temperature(temperatures.buffer))}
            ${metric("Heating now", heating.current_temperature == null ? "—" : number(heating.current_temperature, "°C"))}
          </div>
        </section>
        <section class="section">
          <h3 class="section-title">Electricity today</h3>
          <div class="grid">
            ${metric("Heating", measurement(energy.heating_today))}
            ${metric("Hot water", measurement(energy.hot_water_today))}
          </div>
        </section>
        <section class="section">
          <h3 class="section-title">Seasonal performance</h3>
          <div class="grid wide-grid">
            ${metric("Overall", number(spf.overall && spf.overall.value, "", 2))}
            ${metric("Heating", number(spf.heating && spf.heating.value, "", 2))}
            ${metric("Hot water", number(spf.hot_water && spf.hot_water.value, "", 2))}
          </div>
        </section>
      </div>
    </article>`;
}
