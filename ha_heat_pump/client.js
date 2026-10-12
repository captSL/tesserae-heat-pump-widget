function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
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

function metric(label, value, detail = "") {
  return `<div class="hp-metric"><span class="hp-label">${escapeHtml(label)}</span><strong>${value}</strong>${detail ? `<span class="hp-detail">${escapeHtml(detail)}</span>` : ""}</div>`;
}

function sensorValue(item, defaultUnit = "") {
  if (!item || item.value === null || item.value === undefined) return "—";
  return number(item.value, item.unit || defaultUnit);
}

export default function render(shadow, ctx) {
  const data = ctx?.data ?? {};
  const t = ctx?.t || ((key, fallback) => fallback ?? key);
  const css = `<link rel="stylesheet" href="/static/style/spectra-widgets.css">`;
  const size = ["xs", "sm", "md", "lg"].includes(ctx?.cell?.size)
    ? ctx.cell.size
    : "md";
  const place = data.place && data.place !== "Heat pump"
    ? data.place
    : t("heat_pump", "Heat pump");

  if (data.error) {
    shadow.innerHTML = `
      ${css}
      <div class="w hp hp-${size}" data-widget="ha_heat_pump">
        <div class="w-title">
          <i class="ph-bold ph-warning-circle"></i>
          <h3>${escapeHtml(place)}</h3>
        </div>
        <div class="w-body hp-body">
          <p class="u-muted">${escapeHtml(data.error)}</p>
        </div>
      </div>`;
    return;
  }

  const compressor = data.compressor || {};
  const heating = data.heating || {};
  const hotWater = data.hot_water || {};
  const temperatures = data.temperatures || {};
  const energy = data.energy || {};
  const spf = data.seasonal_spf || {};
  const active = compressor.active;
  const statusText = active === null || active === undefined
    ? t("status_unavailable", "Status unavailable")
    : active
      ? t("compressor_running", "Compressor running")
      : t("compressor_idle", "Compressor idle");
  const compactStatus = active === null || active === undefined
    ? t("status_unknown_short", "N/A")
    : active
      ? t("status_running_short", "Running")
      : t("status_idle_short", "Idle");
  const statusClass = active ? "hp-active" : active === false ? "hp-idle" : "hp-unknown";
  const mode = (value) => {
    if (!value) return "—";
    const key = `mode_${String(value).toLowerCase()}`;
    return escapeHtml(t(key, String(value).replaceAll("_", " ")));
  };
  const target = (value) => value == null ? "" : `${t("target", "Target")} ${number(value, "°C")}`;
  const tankTemperature = temperatures.hot_water?.available
    ? sensorValue(temperatures.hot_water, "°C")
    : number(hotWater.current_temperature, "°C");

  const layout = `
    .hp { display:flex; flex-direction:column; width:100%; height:100%; min-height:0; color:var(--text-primary); }
    .hp-body { display:flex; flex:1 1 auto; flex-direction:column; gap:var(--space-2); min-height:0; overflow:hidden; }
    .hp .w-title-meta { margin-left:auto; padding:var(--space-1) var(--space-2); border-radius:var(--radius-1); font-size:var(--fs-caption); font-weight:var(--fw-bold); white-space:nowrap; }
    .hp-active { color:var(--accent-3); background:color-mix(in oklab,var(--accent-3) 12%,var(--surface)); }
    .hp-idle, .hp-unknown { color:var(--text-secondary); background:color-mix(in oklab,var(--text-secondary) 8%,var(--surface)); }
    .hp-grid { display:grid; gap:var(--space-2); min-width:0; }
    .hp-modes { grid-template-columns:repeat(2,minmax(0,1fr)); }
    .hp-temps { grid-template-columns:repeat(3,minmax(0,1fr)); }
    .hp-energy { grid-template-columns:repeat(2,minmax(0,1fr)); }
    .hp-spf { grid-template-columns:repeat(3,minmax(0,1fr)); }
    .hp-measurements { display:grid; gap:var(--space-2); }
    .hp-metric { display:flex; min-width:0; flex-direction:column; gap:var(--space-1); }
    .hp-label, .hp-detail { color:var(--text-muted); font-size:var(--fs-caption); line-height:1.15; }
    .hp-metric strong { overflow:hidden; color:var(--text-primary); font-size:var(--fs-body); font-weight:var(--fw-bold); line-height:1.15; text-overflow:ellipsis; white-space:nowrap; font-variant-numeric:tabular-nums; }
    .hp-section-title { margin:0 0 var(--space-1); color:var(--text-secondary); font-size:var(--fs-caption); font-weight:var(--fw-bold); letter-spacing:var(--ls-label); text-transform:uppercase; }
    .hp-section { display:flex; flex-direction:column; gap:var(--space-1); min-height:0; }
    .hp-xs .hp-body, .hp-sm .hp-body { gap:var(--space-1); }
    .hp-xs .hp-metric { gap:2px; }
    .hp-xs .hp-metric strong { font-size:var(--fs-caption); }
    .hp-xs .hp-label, .hp-xs .hp-detail { font-size:var(--fs-caption); }
    .hp-xs .hp-detail { display:none; }
    .hp-xs .hp-extra-temperature, .hp-xs .hp-extended { display:none; }
    .hp-xs .w-title-meta { max-width:5.5em; overflow:hidden; padding:var(--space-1); text-overflow:ellipsis; }
    .hp-xs .hp-grid { gap:var(--space-1); }
    .hp-xs .hp-active::after, .hp-xs .hp-idle::after, .hp-xs .hp-unknown::after { content:attr(data-short-status); font-size:var(--fs-caption); }
    .hp-xs .hp-active, .hp-xs .hp-idle, .hp-xs .hp-unknown { font-size:0; }
    .hp-sm .hp-extra-temperature, .hp-sm .hp-spf-panel { display:none; }
    .hp-sm .hp-grid { gap:var(--space-1); }
    .hp-sm .hp-body { gap:var(--space-2); }
  `;
  const titleMarkup = `
    <div class="w-title">
      <i class="ph-bold ph-thermometer"></i>
      <h3>${escapeHtml(place)}</h3>
      <span class="w-title-meta ${statusClass}" data-short-status="${escapeHtml(compactStatus)}">${escapeHtml(statusText)}</span>
    </div>`;

  shadow.innerHTML = `
    ${css}
    <style>${layout}</style>
    <div class="w hp hp-${size}" data-widget="ha_heat_pump">
      ${titleMarkup}
      <div class="w-body hp-body">
        <div class="hp-grid hp-modes">
          ${metric(t("heating", "Heating"), mode(heating.mode), target(heating.target_temperature))}
          ${metric(t("hot_water", "Hot water"), mode(hotWater.mode), target(hotWater.target_temperature))}
        </div>
        <section class="hp-section">
          <h4 class="hp-section-title">${escapeHtml(t("temperatures", "Temperatures"))}</h4>
          <div class="hp-grid hp-temps">
            ${metric(t("outdoor", "Outdoor"), sensorValue(temperatures.outdoor, "°C"))}
            ${metric(t("flow", "Flow"), sensorValue(temperatures.flow, "°C"))}
            ${metric(t("return", "Return"), sensorValue(temperatures.return, "°C"))}
            <div class="hp-extra-temperature">${metric(t("hot_water_tank", "Hot-water tank"), tankTemperature)}</div>
            <div class="hp-extra-temperature">${metric(t("buffer", "Buffer"), sensorValue(temperatures.buffer, "°C"))}</div>
            <div class="hp-extra-temperature">${metric(t("heating_now", "Heating now"), number(heating.current_temperature, "°C"))}</div>
          </div>
        </section>
        <section class="hp-section hp-measurements hp-extended hp-energy-panel">
          <h4 class="hp-section-title">${escapeHtml(t("electricity_today", "Electricity today"))}</h4>
          <div class="hp-grid hp-energy">
            ${metric(t("heating", "Heating"), sensorValue(energy.heating_today))}
            ${metric(t("hot_water", "Hot water"), sensorValue(energy.hot_water_today))}
          </div>
        </section>
        <section class="hp-section hp-measurements hp-extended hp-spf-panel">
          <h4 class="hp-section-title">${escapeHtml(t("seasonal_performance", "Seasonal performance"))}</h4>
          <div class="hp-grid hp-spf">
            ${metric(t("overall", "Overall"), number(spf.overall?.value, "", 2))}
            ${metric(t("heating", "Heating"), number(spf.heating?.value, "", 2))}
            ${metric(t("hot_water", "Hot water"), number(spf.hot_water?.value, "", 2))}
          </div>
        </section>
      </div>
    </div>`;
}
