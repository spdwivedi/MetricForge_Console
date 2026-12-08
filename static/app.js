import { renderSeriesChart } from "/static/chart.js";

const state = {
  datasets: [],
  activeDataset: null,
  displayedRows: [],
  chartField: "latency_ms",
  chartZoom: 1.0,
  showMa: false,
  seriesCache: null,
};

export function showToast(msg) {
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
}

window.addEventListener("DOMContentLoaded", init);
