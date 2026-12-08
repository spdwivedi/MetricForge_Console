/** Interactive SVG Time-Series Chart with Zoom, Moving Average, and Tooltip for MetricForge Console. */

export function renderSeriesChart(svg, seriesData, { field = "latency_ms", showMa = false, zoom = 1.0, tooltipEl = null } = {}) {
  if (!svg) return;
  const allPts = seriesData?.points || [];
  const allMa = seriesData?.moving_avg || [];
  if (!allPts.length) {
    svg.innerHTML = `<text x="24" y="40" fill="#94a3b8">No telemetry points</text>`;
    return;
  }
  const visibleCount = Math.max(4, Math.round(allPts.length / Math.max(1.0, zoom)));
  const startIdx = Math.max(0, allPts.length - visibleCount);
  const pts = allPts.slice(startIdx);
  const ma = allMa.slice(startIdx);

  const vals = pts.map((p) => Number(p.value || 0));
  const maxV = Math.max(...vals, 1) * 1.12;
  const minV = Math.min(...vals, 0);
  const span = Math.max(1e-6, maxV - minV);
  const padL = 48;
  const padR = 20;
  const padT = 18;
  const padB = 26;
  const W = 840;
  const H = 240;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const toX = (i) => padL + (i / Math.max(1, pts.length - 1)) * plotW;
  const toY = (v) => padT + plotH - ((v - minV) / span) * plotH;

  let html = "";
  for (let g = 0; g <= 4; g++) {
    const gy = padT + (g / 4) * plotH;
    const labelVal = (maxV - (g / 4) * span).toFixed(field === "error_rate" ? 2 : 0);
    html += `<line x1="${padL}" y1="${gy.toFixed(1)}" x2="${W - padR}" y2="${gy.toFixed(1)}" stroke="#1f2937" stroke-dasharray="3,3" />`;
    html += `<text x="6" y="${(gy + 4).toFixed(1)}" fill="#64748b" font-size="10">${labelVal}</text>`;
  }

  const coords = pts.map((p, i) => `${toX(i).toFixed(1)},${toY(Number(p.value || 0)).toFixed(1)}`);
  const areaPath = `M ${toX(0).toFixed(1)},${(padT + plotH).toFixed(1)} L ${coords.join(" L ")} L ${toX(pts.length - 1).toFixed(1)},${(padT + plotH).toFixed(1)} Z`;
  const strokeColor = field === "error_rate" ? "#ef4444" : field === "rps" ? "#38bdf8" : "#10b981";
  html += `<path d="${areaPath}" fill="${strokeColor}" fill-opacity="0.14" />`;
  html += `<polyline fill="none" stroke="${strokeColor}" stroke-width="2.4" points="${coords.join(" ")}" />`;

  if (showMa && ma.length === pts.length) {
    const maCoords = ma.map((v, i) => `${toX(i).toFixed(1)},${toY(Number(v || 0)).toFixed(1)}`);
    html += `<polyline fill="none" stroke="#f59e0b" stroke-width="2" stroke-dasharray="5,4" points="${maCoords.join(" ")}" />`;
  }

  pts.forEach((p, i) => {
    html += `<circle class="chart-pt" data-idx="${i}" cx="${toX(i).toFixed(1)}" cy="${toY(Number(p.value || 0)).toFixed(1)}" r="3.6" fill="${strokeColor}" stroke="#090d16" stroke-width="1.2" />`;
  });
  svg.innerHTML = html;

  if (tooltipEl) {
    svg.querySelectorAll(".chart-pt").forEach((el) => {
      el.addEventListener("mouseenter", () => {
        const pt = pts[Number(el.getAttribute("data-idx"))];
        if (!pt) return;
        tooltipEl.textContent = `${pt.service || "svc"} · ${field}=${pt.value} (${pt.ts})`;
        tooltipEl.classList.remove("hidden");
      });
      el.addEventListener("mouseleave", () => tooltipEl.classList.add("hidden"));
    });
  }
}
