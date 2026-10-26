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

function energyMetric(label, current, yesterday, yesterdayLabel, historyUnavailableLabel) {
  const hasYesterday = yesterday?.value !== null
    && yesterday?.value !== undefined
    && Number.isFinite(Number(yesterday.value));
  return `
    <div class="hp-energy-metric hp-metric">
      <span class="hp-label">${escapeHtml(label)}</span>
      <strong>${sensorValue(current)}</strong>
      ${hasYesterday
        ? `<span class="hp-detail hp-yesterday">(${escapeHtml(yesterdayLabel)} ${sensorValue(yesterday)})</span>`
        : yesterday?.error
          ? `<span class="hp-detail hp-yesterday-error" title="${escapeHtml(yesterday.error)}">${escapeHtml(historyUnavailableLabel)}</span>`
          : ""}
    </div>`;
}

function temperatureGauge(label, item, defaultUnit = "°C") {
  const value = item?.value;
  const available = value !== null && value !== undefined && Number.isFinite(Number(value));
  const numericValue = available ? Number(value) : 0;
  const valueText = available ? number(numericValue, item.unit || defaultUnit) : "—";
  const maxValue = 60;
  const arcLength = Math.PI * 40;
  const fill = Math.max(0, Math.min(1, numericValue / maxValue));
  const dashOffset = arcLength * (1 - fill);
  const ariaValue = available ? `aria-valuenow="${Math.max(0, Math.min(maxValue, numericValue))}"` : "";
  return `
    <div class="hp-temperature">
      <svg class="hp-temperature-gauge" viewBox="0 0 100 58" role="meter" aria-label="${escapeHtml(label)}" aria-valuemin="0" aria-valuemax="${maxValue}" ${ariaValue} aria-valuetext="${escapeHtml(valueText)}">
        <path class="hp-gauge-track" d="M 10 50 A 40 40 0 0 1 90 50" pathLength="${arcLength}"></path>
        <path class="hp-gauge-value" d="M 10 50 A 40 40 0 0 1 90 50" pathLength="${arcLength}" stroke-dasharray="${arcLength}" stroke-dashoffset="${dashOffset}"></path>
        <text class="hp-gauge-reading" x="50" y="49" text-anchor="middle">${escapeHtml(valueText)}</text>
      </svg>
      <span class="hp-temperature-label">${escapeHtml(label)}</span>
    </div>`;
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
  const energyMarkup = `
    <div class="hp-energy-total">
      ${energyMetric(t("daily_total", "Total"), energy.daily_total, energy.daily_total_yesterday, t("yesterday", "Yesterday"), t("history_unavailable", "History unavailable"))}
    </div>
    <div class="hp-energy-split">
      ${energyMetric(t("heating", "Heating"), energy.heating_today, energy.heating_yesterday, t("yesterday", "Yesterday"), t("history_unavailable", "History unavailable"))}
      ${energyMetric(t("hot_water", "Hot water"), energy.hot_water_today, energy.hot_water_yesterday, t("yesterday", "Yesterday"), t("history_unavailable", "History unavailable"))}
    </div>`;

  const layout = `
    .hp { container:heat-pump / inline-size; display:flex; flex-direction:column; width:100%; height:100%; min-height:0; color:var(--text-primary); }
    .hp-body { display:flex; flex:1 1 auto; flex-direction:column; gap:var(--space-2); min-height:0; overflow:hidden; }
    .hp .w-title-meta { margin-left:auto; padding:var(--space-1) var(--space-2); border-radius:var(--radius-1); font-size:var(--fs-caption); font-weight:var(--fw-bold); white-space:nowrap; }
    .hp-active { color:var(--accent-3); background:color-mix(in oklab,var(--accent-3) 12%,var(--surface)); }
    .hp-idle, .hp-unknown { color:var(--text-secondary); background:color-mix(in oklab,var(--text-secondary) 8%,var(--surface)); }
    .hp-grid { display:grid; gap:var(--space-2); min-width:0; }
    .hp-modes { grid-template-columns:repeat(3,minmax(0,1fr)); }
    .hp-temps { grid-template-columns:repeat(3,minmax(0,1fr)); }
    .hp-energy { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); align-items:stretch; }
    .hp-energy-total { display:flex; min-height:100%; align-items:center; justify-content:flex-start; }
    .hp-energy-split { display:flex; min-width:0; flex-direction:column; gap:var(--space-2); }
    .hp-energy-total .hp-metric { align-items:flex-start; text-align:left; }
    .hp-energy-total .hp-label { font-size:1.3em; }
    .hp-energy-total .hp-metric strong { font-size:2.5em; }
    .hp-measurements { display:grid; gap:var(--space-2); }
    .hp-compact-summary { display:none; }
    .hp-temperature { display:flex; min-width:0; flex-direction:column; align-items:center; gap:var(--space-1); }
    .hp-temperature-gauge { display:block; width:100%; max-width:11em; overflow:visible; }
    .hp-gauge-track, .hp-gauge-value { fill:none; stroke-width:10; stroke-linecap:round; }
    .hp-gauge-track { stroke:color-mix(in oklab,var(--text-muted) 18%,var(--surface)); }
    .hp-gauge-value { stroke:var(--accent-2); }
    .hp-gauge-reading { fill:var(--text-primary); font-size:12px; font-weight:var(--fw-bold); font-variant-numeric:tabular-nums; }
    .hp-temperature-label { width:100%; overflow:hidden; color:var(--text-secondary); font-size:var(--fs-caption); line-height:1.1; text-align:center; text-overflow:ellipsis; white-space:nowrap; }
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
    .hp-xs .hp-energy-panel { display:none; }
    .hp-xs .hp-compact-summary { display:grid; gap:var(--space-1); }
    .hp-xs .w-title-meta { max-width:5.5em; overflow:hidden; padding:var(--space-1); text-overflow:ellipsis; }
    .hp-xs .hp-grid { gap:var(--space-1); }
    .hp-xs .hp-temperature-gauge { max-height:3.5em; }
    .hp-xs .hp-gauge-reading { font-size:13px; }
    .hp-xs .hp-temperature-label { font-size:var(--fs-caption); }
    .hp-xs .hp-active::after, .hp-xs .hp-idle::after, .hp-xs .hp-unknown::after { content:attr(data-short-status); font-size:var(--fs-caption); }
    .hp-xs .hp-active, .hp-xs .hp-idle, .hp-xs .hp-unknown { font-size:0; }
    .hp-sm .hp-grid { gap:var(--space-1); }
    .hp-sm .hp-body { gap:var(--space-2); }
    @container heat-pump (min-width: 520px) {
      .hp-body { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); grid-template-areas:"modes modes" "temperatures temperatures" "metrics metrics"; align-content:start; }
      .hp-modes { grid-area:modes; }
      .hp-temperature-panel { grid-area:temperatures; }
      .hp-energy-panel { grid-area:metrics; }
    }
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
          ${metric(t("overall_spf", "Overall SPF"), number(spf.overall?.value, "", 2))}
        </div>
        <section class="hp-section hp-temperature-panel">
          <h4 class="hp-section-title">${escapeHtml(t("temperatures", "Temperatures"))}</h4>
          <div class="hp-grid hp-temps">
            ${temperatureGauge(t("flow", "Flow"), temperatures.flow)}
            ${temperatureGauge(t("return", "Return"), temperatures.return)}
            ${temperatureGauge(
              t("hot_water_tank", "Hot-water tank"),
              temperatures.hot_water?.available
                ? temperatures.hot_water
                : { value: hotWater.current_temperature, unit: "°C" },
            )}
          </div>
        </section>
        <section class="hp-section hp-measurements hp-extended hp-energy-panel">
          <h4 class="hp-section-title">${escapeHtml(t("electricity_today", "Electricity today"))}</h4>
          <div class="hp-energy">${energyMarkup}</div>
        </section>
        <div class="hp-compact-summary">
          <div class="hp-energy">${energyMarkup}</div>
        </div>
      </div>
    </div>`;
}
