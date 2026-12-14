/**
 * Historical Analytics & CSV Export controller.
 */
(() => {
  const { api, showToast, statusBadge, sourcePill, formatTime, escapeHtml } = window.AgriApp;
  const charts = {};
  let quickHours = "all";

  function destroyChart(key) {
    if (charts[key]) {
      charts[key].destroy();
      charts[key] = null;
    }
  }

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

  function buildQueryParams(overrideSensorId = null) {
    const params = new URLSearchParams();
    const sid = overrideSensorId || document.getElementById("histSensorSelect")?.value;
    const did = document.getElementById("histDeviceSelect")?.value;
    let start = document.getElementById("histStartDate")?.value;
    const end = document.getElementById("histEndDate")?.value;

    if (!start && quickHours !== "all") {
      const hrs = Number(quickHours);
      if (Number.isFinite(hrs) && hrs > 0) {
        const dt = new Date(Date.now() - hrs * 3600 * 1000);
        start = dt.toISOString();
      }
    }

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
      const [histRes, tempRes, humRes, soilRes, rainRes, alertRes] = await Promise.all([
        api(`/api/sensor-data/history?${qs}`),
        api(`/api/sensor-data/history?${buildQueryParams("temperature_01")}`),
        api(`/api/sensor-data/history?${buildQueryParams("humidity_01")}`),
        api(`/api/sensor-data/history?${buildQueryParams("soil_moisture_01")}`),
        api(`/api/sensor-data/history?${buildQueryParams("rain_01")}`),
        api("/api/alerts?limit=40"),
      ]);

      const readings = histRes.readings || [];
      renderChart(readings);
      renderSingleSeriesChart("temp", "chartTempHistory", tempRes.readings || [], "Temperature (°C)", "#dc2626");
      renderSingleSeriesChart("hum", "chartHumidityHistory", humRes.readings || [], "Humidity (%)", "#0284c7");
      renderSoilMoistureChart(soilRes.readings || []);
      renderRawAdcChart(soilRes.readings || []);
      renderRainChart(rainRes.readings || []);
      renderReadingsTable(readings);
      renderAlertHistory(alertRes.alerts || []);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function renderChart(readings) {
    const canvas = document.getElementById("analyticsTrendChart");
    if (!canvas || !window.Chart) return;
    destroyChart("combined");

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

    charts.combined = new Chart(canvas, {
      type: "line",
      data: { labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
      },
    });
  }

  function renderSingleSeriesChart(key, canvasId, readings, label, color) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !window.Chart) return;
    destroyChart(key);

    const pts = readings.filter((r) => r.value !== null && r.value !== undefined);
    charts[key] = new Chart(canvas, {
      type: "line",
      data: {
        labels: pts.map((r) => new Date(r.timestamp).toLocaleTimeString()),
        datasets: [
          {
            label,
            data: pts.map((r) => r.value),
            borderColor: color,
            backgroundColor: "transparent",
            tension: 0.25,
          },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false },
    });
  }

  function renderSoilMoistureChart(readings) {
    const canvas = document.getElementById("chartSoilMoistureHistory");
    const noteEl = document.getElementById("soilMoistureChartNote");
    if (!canvas || !window.Chart) return;
    destroyChart("soilPct");

    const pts = readings.filter((r) => r.value !== null && r.value !== undefined);
    if (noteEl) {
      noteEl.textContent = pts.length
        ? ""
        : "No calibrated soil moisture (%) values in this range. Uncalibrated raw ADC readings are displayed in the Raw Soil ADC chart.";
    }

    charts.soilPct = new Chart(canvas, {
      type: "line",
      data: {
        labels: pts.map((r) => new Date(r.timestamp).toLocaleTimeString()),
        datasets: [
          {
            label: "Soil Moisture (%)",
            data: pts.map((r) => r.value),
            borderColor: "#059669",
            backgroundColor: "rgba(16, 185, 129, 0.14)",
            fill: true,
            tension: 0.25,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { min: 0, max: 100 } },
      },
    });
  }

  function renderRawAdcChart(readings) {
    const canvas = document.getElementById("analyticsRawAdcChart");
    if (!canvas || !window.Chart) return;
    destroyChart("rawAdc");

    const rawPoints = readings.filter((r) => r.raw_value !== null && r.raw_value !== undefined);
    charts.rawAdc = new Chart(canvas, {
      type: "line",
      data: {
        labels: rawPoints.map((r) => new Date(r.timestamp).toLocaleTimeString()),
        datasets: [
          {
            label: "Raw Soil ADC (A0)",
            data: rawPoints.map((r) => r.raw_value),
            borderColor: "#d97706",
            backgroundColor: "rgba(217, 119, 6, 0.12)",
            fill: true,
            tension: 0.25,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: false, title: { display: true, text: "ADC Count" } } },
      },
    });
  }

  function renderRainChart(readings) {
    const canvas = document.getElementById("chartRainHistory");
    if (!canvas || !window.Chart) return;
    destroyChart("rain");

    const pts = readings.filter((r) => r.value !== null && r.value !== undefined);
    charts.rain = new Chart(canvas, {
      type: "line",
      data: {
        labels: pts.map((r) => new Date(r.timestamp).toLocaleTimeString()),
        datasets: [
          {
            label: "Rain Detected (1 = Rain/Wet, 0 = Dry)",
            data: pts.map((r) => (r.value ? 1 : 0)),
            borderColor: "#2563eb",
            backgroundColor: "rgba(37, 99, 235, 0.14)",
            stepped: true,
            fill: true,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            min: 0,
            max: 1,
            ticks: { stepSize: 1 },
          },
        },
      },
    });
  }

  function renderReadingsTable(readings) {
    const tbody = document.getElementById("analyticsReadingsBody");
    if (!tbody) return;
    const recent = [...readings].reverse().slice(0, 60);
    if (!recent.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted py-3">No readings match the selected filters.</td></tr>`;
      return;
    }
    tbody.innerHTML = recent
      .map((r) => {
        const valText =
          r.value === null || r.value === undefined
            ? `<span class="text-muted">--</span>`
            : `<strong>${escapeHtml(r.value)}</strong> ${escapeHtml(r.unit)}`;
        const rawText =
          r.raw_value === null || r.raw_value === undefined ? "--" : escapeHtml(r.raw_value);
        return `
        <tr>
          <td class="small">${escapeHtml(formatTime(r.timestamp))}</td>
          <td><code>${escapeHtml(r.sensor_id)}</code></td>
          <td>${escapeHtml(r.device_id || "-")}</td>
          <td>${valText}</td>
          <td class="small">${rawText}</td>
          <td>${sourcePill(r.data_source)}</td>
          <td><span class="badge bg-light text-dark border">${escapeHtml(r.quality_status)}</span></td>
        </tr>
      `;
      })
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
    document.querySelectorAll("#histQuickRangeBtns button").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#histQuickRangeBtns button").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        quickHours = btn.dataset.hours;
        if (quickHours !== "all") {
          document.getElementById("histStartDate").value = "";
          document.getElementById("histEndDate").value = "";
        }
        loadAnalytics();
      });
    });

    document.getElementById("btnApplyAnalytics")?.addEventListener("click", loadAnalytics);
    document.getElementById("btnExportCsv")?.addEventListener("click", () => {
      const qs = buildQueryParams();
      window.location.href = `/api/sensor-data/export?${qs}`;
    });
    initFilters();
  });
})();
