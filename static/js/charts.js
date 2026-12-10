/**
 * Historical Analytics & CSV Export controller.
 */
(() => {
  const { api, showToast, statusBadge, sourcePill, formatTime, escapeHtml } = window.AgriApp;
  let trendChart = null;

  async function initFilters() {
    const sensorSel = document.getElementById("histSensorSelect");
    const deviceSel = document.getElementById("histDeviceSelect");
    if (!sensorSel || !deviceSel) return;

    const [sRes, dRes] = await Promise.all([api("/api/sensors"), api("/api/devices")]);
    (sRes.sensors || []).forEach((s) => {
      const opt = document.createElement("option");
      opt.value = s.sensor_id;
      opt.textContent = `${s.name} (${s.sensor_id})`;
      sensorSel.appendChild(opt);
    });
    (dRes.devices || []).forEach((d) => {
      const opt = document.createElement("option");
      opt.value = d.device_id;
      opt.textContent = `${d.device_id} — ${d.name}`;
      deviceSel.appendChild(opt);
    });

    await loadAnalytics();
  }

  function buildQueryParams() {
    const params = new URLSearchParams();
    const sid = document.getElementById("histSensorSelect")?.value;
    const did = document.getElementById("histDeviceSelect")?.value;
    const start = document.getElementById("histStartDate")?.value;
    const end = document.getElementById("histEndDate")?.value;
    if (sid && sid !== "all") params.set("sensor_id", sid);
    if (did && did !== "all") params.set("device_id", did);
    if (start) params.set("start_date", start);
    if (end) params.set("end_date", end);
    params.set("limit", "400");
    return params.toString();
  }

  async function loadAnalytics() {
    try {
      const qs = buildQueryParams();
      const [histRes, alertRes] = await Promise.all([
        api(`/api/sensor-data/history?${qs}`),
        api("/api/alerts?limit=40"),
      ]);
      const readings = histRes.readings || [];
      renderChart(readings);
      renderReadingsTable(readings);
      renderAlertHistory(alertRes.alerts || []);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function renderChart(readings) {
    const canvas = document.getElementById("analyticsTrendChart");
    if (!canvas || !window.Chart) return;
    if (trendChart) trendChart.destroy();

    const grouped = {};
    readings.forEach((r) => {
      grouped[r.sensor_id] = grouped[r.sensor_id] || [];
      grouped[r.sensor_id].push(r);
    });

    const palette = ["#059669", "#0284c7", "#d97706", "#7c3aed", "#dc2626", "#0f766e"];
    const labels = [...new Set(readings.map((r) => new Date(r.timestamp).toLocaleString()))];

    const datasets = Object.entries(grouped).map(([sid, list], idx) => {
      const byTime = new Map(
        list.map((r) => [
          new Date(r.timestamp).toLocaleString(),
          typeof r.value === "boolean" ? (r.value ? 1 : 0) : r.value,
        ])
      );
      return {
        label: `${sid} (${list[0]?.unit || ""})`,
        data: labels.map((lbl) => (byTime.has(lbl) ? byTime.get(lbl) : null)),
        borderColor: palette[idx % palette.length],
        backgroundColor: "transparent",
        spanGaps: true,
        tension: 0.25,
      };
    });

    trendChart = new Chart(canvas, {
      type: "line",
      data: { labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
      },
    });
  }

  function renderReadingsTable(readings) {
    const tbody = document.getElementById("analyticsReadingsBody");
    if (!tbody) return;
    const recent = [...readings].reverse().slice(0, 60);
    if (!recent.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-3">No readings match the selected filters.</td></tr>`;
      return;
    }
    tbody.innerHTML = recent
      .map(
        (r) => `
        <tr>
          <td class="small">${escapeHtml(formatTime(r.timestamp))}</td>
          <td><code>${escapeHtml(r.sensor_id)}</code></td>
          <td>${escapeHtml(r.device_id || "-")}</td>
          <td><strong>${escapeHtml(r.value)}</strong> ${escapeHtml(r.unit)}</td>
          <td>${sourcePill(r.data_source)}</td>
          <td><span class="badge bg-light text-dark border">${escapeHtml(r.quality_status)}</span></td>
        </tr>
      `
      )
      .join("");
  }

  function renderAlertHistory(alerts) {
    const tbody = document.getElementById("analyticsAlertHistoryBody");
    if (!tbody) return;
    if (!alerts.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-3">No alerts recorded.</td></tr>`;
      return;
    }
    tbody.innerHTML = alerts
      .slice(0, 25)
      .map(
        (a) => `
        <tr>
          <td class="small">${escapeHtml(formatTime(a.timestamp))}</td>
          <td>${statusBadge(a.severity)}</td>
          <td><strong>${escapeHtml(a.alert_type)}</strong></td>
          <td class="small">${escapeHtml(a.message)}</td>
          <td>${a.acknowledged ? "<span class='text-success'>Acknowledged</span>" : "<span class='text-danger'>Active</span>"}</td>
        </tr>
      `
      )
      .join("");
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("btnApplyAnalytics")?.addEventListener("click", loadAnalytics);
    document.getElementById("btnExportCsv")?.addEventListener("click", () => {
      const qs = buildQueryParams();
      window.location.href = `/api/sensor-data/export?${qs}`;
    });
    initFilters();
  });
})();
