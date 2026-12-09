import { renderSeriesChart } from "/static/chart.js";

const state = {
  datasets: [],
  activeDataset: null,
  displayedRows: [],
  chartField: "latency_ms",
  chartZoom: 1.0,
  showMa: false,
  seriesCache: null,
  queuedTransformSteps: [],
  presets: [],
};

function showToast(msg) {
  const el = document.getElementById("toast-banner");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add("hidden"), 2500);
}

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
  return res.json();
}

function renderTable(rows) {
  const tbody = document.getElementById("data-table-body");
  if (!tbody) return;
  tbody.innerHTML = rows
    .slice(0, 60)
    .map(
      (r) =>
        `<tr><td>${r.ts || "-"}</td><td>${r.service || "-"}</td><td>${r.latency_ms ?? "-"}</td><td>${r.rps ?? "-"}</td><td>${r.error_rate ?? "-"}</td><td>${r.region || "-"}</td></tr>`
    )
    .join("");
  const badge = document.getElementById("query-row-count");
  if (badge) badge.textContent = `${rows.length} rows`;
}

function renderBasicChart(rows) {
  const svg = document.getElementById("metric-chart-svg");
  if (!svg) return;
  if (!rows.length) {
    svg.innerHTML = `<text x="24" y="40" fill="#94a3b8">No data points</text>`;
    return;
  }
  const vals = rows.map((r) => Number(r.latency_ms || 0));
  const maxV = Math.max(...vals, 1);
  const w = 800;
  const h = 190;
  const pts = vals.map((v, i) => {
    const x = 30 + (i / Math.max(1, vals.length - 1)) * (w - 50);
    const y = 20 + h - (v / maxV) * (h - 20);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  svg.innerHTML = `<polyline fill="none" stroke="#10b981" stroke-width="2.5" points="${pts.join(" ")}" />`;
}

function renderDatasetSelect() {
  const sel = document.getElementById("dataset-select");
  if (!sel) return;
  sel.innerHTML = "";
  for (const d of state.datasets) {
    const opt = document.createElement("option");
    opt.value = String(d.id);
    opt.textContent = d.name;
    if (state.activeDataset && d.id === state.activeDataset.id) opt.selected = true;
    sel.appendChild(opt);
  }
  document.getElementById("kpi-datasets").textContent = String(state.datasets.length);
  document.getElementById("kpi-rows").textContent = String(state.activeDataset?.row_count || 0);
  document.getElementById("kpi-p95").textContent = `${state.activeDataset?.p95_latency || 0}ms`;
}

async function refreshSeriesChart() {
  if (!state.activeDataset) return;
  const data = await api(`/api/datasets/${state.activeDataset.id}/series?field=${encodeURIComponent(state.chartField)}&window=3`);
  state.seriesCache = data;
  renderSeriesChart(document.getElementById("metric-chart-svg"), data, {
    field: state.chartField,
    showMa: state.showMa,
    zoom: state.chartZoom,
    tooltipEl: document.getElementById("chart-tooltip"),
  });
}

function renderTransformSteps() {
  const box = document.getElementById("transform-steps-list");
  if (!box) return;
  if (!state.queuedTransformSteps.length) {
    box.innerHTML = `<p class="muted">No transform steps queued.</p>`;
    return;
  }
  box.innerHTML = state.queuedTransformSteps
    .map(
      (step, idx) => `
    <div class="list-item">
      <span>${idx + 1}. <strong>${step.type}</strong> (${step.field || "all"})</span>
      <button class="btn btn-sm btn-ghost btn-remove-step" data-idx="${idx}">✕</button>
    </div>
  `
    )
    .join("");

  box.querySelectorAll(".btn-remove-step").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      const idx = Number(e.currentTarget.getAttribute("data-idx"));
      state.queuedTransformSteps.splice(idx, 1);
      renderTransformSteps();
    });
  });
}

async function loadPresets() {
  if (!state.activeDataset) return;
  try {
    const res = await api(`/api/datasets/${state.activeDataset.id}/presets`);
    state.presets = res.presets || [];
    renderPresets();
  } catch (err) {
    console.warn("Failed loading presets:", err);
  }
}

function renderPresets() {
  const box = document.getElementById("presets-list");
  if (!box) return;
  if (!state.presets.length) {
    box.innerHTML = `<p class="muted">No saved presets.</p>`;
    return;
  }
  box.innerHTML = state.presets
    .map(
      (p) => `
    <div class="list-item">
      <span><strong>${p.name}</strong> (${(p.steps || []).length} steps)</span>
      <button class="btn btn-sm btn-accent btn-apply-preset" data-id="${p.id}">Apply</button>
    </div>
  `
    )
    .join("");

  box.querySelectorAll(".btn-apply-preset").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      const pid = Number(e.currentTarget.getAttribute("data-id"));
      const preset = state.presets.find((p) => p.id === pid);
      if (preset && preset.steps) {
        state.queuedTransformSteps = [...preset.steps];
        renderTransformSteps();
        showToast(`Loaded preset "${preset.name}"`);
      }
    });
  });
}

async function loadDatasets(selectId = null) {
  const data = await api("/api/datasets");
  state.datasets = data.datasets || [];
  if (selectId != null) {
    state.activeDataset = state.datasets.find((d) => d.id === Number(selectId)) || state.datasets[0] || null;
  } else if (!state.activeDataset) {
    state.activeDataset = state.datasets[0] || null;
  }
  state.displayedRows = state.activeDataset?.rows || [];
  renderDatasetSelect();
  renderTable(state.displayedRows);
  await refreshSeriesChart();
  await loadPresets();
}

function wireTabs() {
  const tabs = [
    ["tab-transform", "pane-transform"],
    ["tab-alerts", "pane-alerts"],
    ["tab-validator", "pane-validator"],
    ["tab-io", "pane-io"],
  ];
  for (const [b, p] of tabs) {
    document.getElementById(b)?.addEventListener("click", () => {
      for (const [tb, tp] of tabs) {
        document.getElementById(tb)?.classList.toggle("active", tb === b);
        document.getElementById(tp)?.classList.toggle("active", tp === p);
      }
    });
  }
}

async function init() {
  wireTabs();
  const h = await api("/api/health");
  const hb = document.getElementById("health-badge");
  if (hb) hb.textContent = `WAL ${h.status.toUpperCase()}`;
  await loadDatasets();

  document.getElementById("dataset-select")?.addEventListener("change", (e) => loadDatasets(Number(e.target.value)));
  document.getElementById("btn-new-dataset")?.addEventListener("click", () => {
    document.getElementById("modal-new-dataset")?.classList.remove("hidden");
  });
  document.getElementById("btn-close-modal")?.addEventListener("click", () => {
    document.getElementById("modal-new-dataset")?.classList.add("hidden");
  });
  document.getElementById("btn-create-dataset-confirm")?.addEventListener("click", async () => {
    const name = document.getElementById("input-dataset-name")?.value?.trim();
    if (!name) return;
    const res = await api("/api/datasets", { method: "POST", body: JSON.stringify({ name }) });
    document.getElementById("modal-new-dataset")?.classList.add("hidden");
    await loadDatasets(res.dataset.id);
    showToast(`Created dataset "${res.dataset.name}"`);
  });
  document.getElementById("btn-refresh-data")?.addEventListener("click", async () => {
    await loadDatasets(state.activeDataset?.id);
    showToast("Dataset refreshed");
  });

  // Phase 2: Live filter, sort & group-by pipeline
  async function runQuery(extra = {}) {
    if (!state.activeDataset) return;
    const filterField = document.getElementById("select-filter-field")?.value || null;
    const filterOp = document.getElementById("select-filter-op")?.value || null;
    const filterValRaw = document.getElementById("input-filter-value")?.value?.trim();
    const payload = {
      filter_field: filterValRaw ? filterField : null,
      filter_op: filterValRaw ? filterOp : null,
      filter_value: filterValRaw || null,
      ...extra,
    };
    const res = await api(`/api/datasets/${state.activeDataset.id}/query`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    state.displayedRows = res.rows || [];
    renderTable(state.displayedRows);
    renderBasicChart(state.displayedRows);
    if (res.groups) {
      const box = document.getElementById("compare-result-box");
      if (box) {
        const summary = Object.entries(res.groups)
          .map(([k, v]) => `${k}: n=${v.count}, avg=${v.avg_latency.toFixed(1)}ms, p95=${v.p95_latency.toFixed(1)}ms`)
          .join(" | ");
        box.textContent = `Grouped by service — ${summary}`;
      }
    }
    showToast(`Query returned ${res.filtered_count} rows`);
  }

  document.getElementById("btn-apply-filter")?.addEventListener("click", () => runQuery());
  document.getElementById("btn-clear-filter")?.addEventListener("click", () => {
    const inp = document.getElementById("input-filter-value");
    if (inp) inp.value = "";
    state.displayedRows = state.activeDataset?.rows || [];
    renderTable(state.displayedRows);
    renderBasicChart(state.displayedRows);
    showToast("Filter cleared");
  });
  document.getElementById("btn-sort-asc")?.addEventListener("click", () => runQuery({ sort_by: "latency_ms", sort_dir: "asc" }));
  document.getElementById("btn-sort-desc")?.addEventListener("click", () => runQuery({ sort_by: "latency_ms", sort_dir: "desc" }));
  document.getElementById("btn-group-service")?.addEventListener("click", () => runQuery({ group_by: "service" }));

  // Phase 3: Interactive SVG series switcher, moving average & zoom
  document.getElementById("btn-metric-latency")?.addEventListener("click", async () => {
    state.chartField = "latency_ms";
    await refreshSeriesChart();
  });
  document.getElementById("btn-metric-rps")?.addEventListener("click", async () => {
    state.chartField = "rps";
    await refreshSeriesChart();
  });
  document.getElementById("btn-metric-errors")?.addEventListener("click", async () => {
    state.chartField = "error_rate";
    await refreshSeriesChart();
  });
  document.getElementById("btn-toggle-ma")?.addEventListener("click", async () => {
    state.showMa = !state.showMa;
    await refreshSeriesChart();
    showToast(state.showMa ? "Moving average enabled" : "Moving average hidden");
  });
  document.getElementById("btn-chart-zoom-in")?.addEventListener("click", async () => {
    state.chartZoom = Math.min(4.0, +(state.chartZoom + 0.5).toFixed(2));
    await refreshSeriesChart();
  });
  document.getElementById("btn-chart-zoom-out")?.addEventListener("click", async () => {
    state.chartZoom = Math.max(1.0, +(state.chartZoom - 0.5).toFixed(2));
    await refreshSeriesChart();
  });
  document.getElementById("btn-chart-reset")?.addEventListener("click", async () => {
    state.chartZoom = 1.0;
    await refreshSeriesChart();
  });

  // Phase 4: Multi-Step Data Transformer Pipeline & Preset Persistence
  document.getElementById("btn-add-step-clamp")?.addEventListener("click", () => {
    state.queuedTransformSteps.push({ type: "clamp_outliers", field: "latency_ms", min: 0, max: 200 });
    renderTransformSteps();
  });
  document.getElementById("btn-add-step-normalize")?.addEventListener("click", () => {
    state.queuedTransformSteps.push({ type: "normalize_0_1", field: "latency_ms" });
    renderTransformSteps();
  });
  document.getElementById("btn-add-step-sla")?.addEventListener("click", () => {
    state.queuedTransformSteps.push({ type: "compute_sla_flag", threshold: 100 });
    renderTransformSteps();
  });
  document.getElementById("btn-reset-steps")?.addEventListener("click", () => {
    state.queuedTransformSteps = [];
    renderTransformSteps();
    showToast("Transform steps reset");
  });

  document.getElementById("btn-run-transform")?.addEventListener("click", async () => {
    if (!state.activeDataset) return;
    if (!state.queuedTransformSteps.length) {
      showToast("No transform steps queued");
      return;
    }
    const res = await api(`/api/datasets/${state.activeDataset.id}/transform`, {
      method: "POST",
      body: JSON.stringify({ steps: state.queuedTransformSteps }),
    });
    state.displayedRows = res.rows || [];
    renderTable(state.displayedRows);
    renderBasicChart(state.displayedRows);
    showToast(`Applied ${state.queuedTransformSteps.length} transform step(s)`);
  });

  document.getElementById("btn-save-preset")?.addEventListener("click", async () => {
    if (!state.activeDataset) return;
    if (!state.queuedTransformSteps.length) {
      showToast("Queue steps before saving preset");
      return;
    }
    const name = prompt("Enter preset name:", `Preset ${state.presets.length + 1}`);
    if (!name) return;
    await api(`/api/datasets/${state.activeDataset.id}/presets`, {
      method: "POST",
      body: JSON.stringify({ name, steps: state.queuedTransformSteps }),
    });
    showToast(`Saved preset "${name}"`);
    await loadPresets();
  });

  // Phase 5: Alert Rule Engine & Live Alert Simulation
  async function loadAlerts() {
    if (!state.activeDataset) return;
    const [rulesRes, eventsRes] = await Promise.all([
      api(`/api/datasets/${state.activeDataset.id}/alerts/rules`),
      api(`/api/datasets/${state.activeDataset.id}/alerts/events`),
    ]);
    const rules = rulesRes.rules || [];
    const events = eventsRes.events || [];
    const kpiAlerts = document.getElementById("kpi-alerts");
    if (kpiAlerts) kpiAlerts.textContent = String(events.length);
    const rulesList = document.getElementById("alert-rules-list");
    if (rulesList) {
      rulesList.innerHTML = rules.length
        ? rules
            .map(
              (r) => `
          <div class="list-item">
            <div><strong>${r.name}</strong><div class="muted">${r.metric_field} ${r.operator} ${r.threshold} (${r.severity})</div></div>
            <div class="btn-row">
              <button class="btn btn-sm btn-ghost btn-toggle-alert" data-id="${r.id}" type="button">${r.enabled ? "Disable" : "Enable"}</button>
              <button class="btn btn-sm btn-danger btn-del-alert" data-id="${r.id}" type="button">Del</button>
            </div>
          </div>`
            )
            .join("")
        : `<p class="muted">No alert rules configured.</p>`;
      rulesList.querySelectorAll(".btn-toggle-alert").forEach((b) =>
        b.addEventListener("click", async () => {
          await api(`/api/alerts/rules/${b.getAttribute("data-id")}/toggle`, { method: "PATCH" });
          await loadAlerts();
        })
      );
      rulesList.querySelectorAll(".btn-del-alert").forEach((b) =>
        b.addEventListener("click", async () => {
          await api(`/api/alerts/rules/${b.getAttribute("data-id")}`, { method: "DELETE" });
          await loadAlerts();
        })
      );
    }
    const eventsList = document.getElementById("alert-events-list");
    if (eventsList) {
      eventsList.innerHTML = events.length
        ? events.map((e) => `<div class="list-item"><span>${e.message}</span></div>`).join("")
        : `<p class="muted">No simulated alerts yet.</p>`;
    }
  }

  document.getElementById("tab-alerts")?.addEventListener("click", loadAlerts);
  document.getElementById("btn-add-alert-rule")?.addEventListener("click", async () => {
    if (!state.activeDataset) return;
    const name = (document.getElementById("input-alert-name")?.value || "").trim() || "High Latency Alert";
    const metric_field = document.getElementById("select-alert-field")?.value || "latency_ms";
    const threshold = Number(document.getElementById("input-alert-threshold")?.value || 100);
    const severity = document.getElementById("select-alert-severity")?.value || "warning";
    await api(`/api/datasets/${state.activeDataset.id}/alerts/rules`, {
      method: "POST",
      body: JSON.stringify({ name, metric_field, operator: "gt", threshold, severity }),
    });
    await loadAlerts();
    showToast(`Added alert rule "${name}"`);
  });
  document.getElementById("btn-simulate-alerts")?.addEventListener("click", async () => {
    if (!state.activeDataset) return;
    const res = await api(`/api/datasets/${state.activeDataset.id}/alerts/simulate`, { method: "POST" });
    await loadAlerts();
    showToast(`Simulated ${res.rules_evaluated} rule(s): ${res.triggered_count} alert(s) triggered`);
  });
  document.getElementById("btn-ack-alerts")?.addEventListener("click", async () => {
    if (!state.activeDataset) return;
    await api(`/api/datasets/${state.activeDataset.id}/alerts/events`, { method: "DELETE" });
    await loadAlerts();
    showToast("Acknowledged all alerts");
  });
  await loadAlerts();

  // Phase 6: Strict JSON Schema Validator & Anomaly Detector Wiring
  document.getElementById("btn-run-schema-check")?.addEventListener("click", async () => {
    if (!state.activeDataset) return;
    try {
      const res = await api(`/api/datasets/${state.activeDataset.id}/validate-schema`, { method: "POST" });
      const reportBox = document.getElementById("validator-report-box");
      if (reportBox) {
        if (res.valid) {
          reportBox.textContent = `Schema Check PASSED: All ${res.checked_rows} checked rows conform to schema.`;
        } else {
          const violationSummary = res.violations
            .slice(0, 10)
            .map((v) => `Row #${v.row} [${v.field}]: ${v.error}`)
            .join("\n");
          reportBox.textContent = `Schema Check FAILED: Found ${res.violations.length} violation(s) across ${res.checked_rows} rows.\n\n${violationSummary}`;
        }
      }
      showToast(res.valid ? "Schema validation passed" : `Schema validation failed: ${res.violations.length} violation(s)`);
    } catch (err) {
      console.error("Schema check error:", err);
      showToast("Schema validation error");
    }
  });

  document.getElementById("btn-detect-anomalies")?.addEventListener("click", async () => {
    if (!state.activeDataset) return;
    const thresholdVal = Number(document.getElementById("input-z-threshold")?.value || 2.0);
    try {
      const res = await api(`/api/datasets/${state.activeDataset.id}/detect-anomalies`, {
        method: "POST",
        body: JSON.stringify({ field: "latency_ms", threshold: thresholdVal }),
      });
      const reportBox = document.getElementById("validator-report-box");
      if (reportBox) {
        if (res.count === 0) {
          reportBox.textContent = `Anomaly Detection completed for ${res.field} (threshold z > ${res.threshold}): No anomalies detected (mean=${res.mean.toFixed(2)}, std=${res.std.toFixed(2)}).`;
        } else {
          const anomalyList = res.anomalies
            .slice(0, 10)
            .map((a) => `Row #${a.row}: ${res.field} = ${a.value} (z-score: ${a.z_score.toFixed(2)})`)
            .join("\n");
          reportBox.textContent = `Anomaly Detection completed for ${res.field} (threshold z > ${res.threshold}): Detected ${res.count} anomaly(ies) (mean=${res.mean.toFixed(2)}, std=${res.std.toFixed(2)}).\n\n${anomalyList}`;
        }
      }
      showToast(`Detected ${res.count} anomaly(ies) for ${res.field}`);
    } catch (err) {
      console.error("Anomaly detection error:", err);
      showToast("Anomaly detection error");
    }
  });

  // Phase 7: Synthetic Telemetry Ingestion & Spike Stress Generator
  async function runIngest(mode, count) {
    if (!state.activeDataset) return;
    const res = await api(`/api/datasets/${state.activeDataset.id}/ingest`, {
      method: "POST",
      body: JSON.stringify({ mode, count }),
    });
    await loadDatasets();
    await refreshSeriesChart();
    showToast(`Ingested ${res.ingested_count} ${mode} row(s) — total ${res.row_count}`);
  }
  document.getElementById("btn-ingest-normal")?.addEventListener("click", () => runIngest("normal", 3));
  document.getElementById("btn-ingest-spike")?.addEventListener("click", () => runIngest("spike", 5));
  document.getElementById("btn-seed-burst")?.addEventListener("click", () => runIngest("normal", 10));

  // Phase 9: Compare Snapshots, Quick Search & Density Controls
  document.getElementById("btn-compare-halves")?.addEventListener("click", async () => {
    if (!state.activeDataset) return;
    const res = await api(`/api/datasets/${state.activeDataset.id}/compare`);
    const box = document.getElementById("compare-result-box");
    if (box) {
      box.textContent = `Compare Halves (${res.trend.toUpperCase()}): Latency ${res.delta_latency_pct >= 0 ? "+" : ""}${res.delta_latency_pct}% | RPS ${res.delta_rps_pct >= 0 ? "+" : ""}${res.delta_rps_pct}% | Errors ${res.delta_error_pct >= 0 ? "+" : ""}${res.delta_error_pct}%`;
    }
    showToast(`Trend: ${res.trend} (Latency ${res.delta_latency_pct}%)`);
  });

  document.getElementById("input-row-search")?.addEventListener("input", (e) => {
    const q = String(e.target.value || "").trim().toLowerCase();
    const base = state.activeDataset?.rows || [];
    state.displayedRows = q
      ? base.filter((r) => JSON.stringify(r).toLowerCase().includes(q))
      : base;
    renderTable(state.displayedRows);
  });

  document.getElementById("btn-toggle-density")?.addEventListener("click", () => {
    document.body.classList.toggle("compact-density");
    showToast(document.body.classList.contains("compact-density") ? "Compact density enabled" : "Standard density enabled");
  });
}

window.addEventListener("DOMContentLoaded", init);