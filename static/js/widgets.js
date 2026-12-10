/**
 * Generic data-driven dynamic sensor widget renderer.
 * Supports arbitrary registered sensor types without hardcoding per-sensor UI cards.
 */
window.AgriWidgets = (() => {
  const { api, showToast, statusBadge, sourcePill, formatTime, escapeHtml } = window.AgriApp;
  let historyChartInstance = null;

  function iconForCategory(category, measurement) {
    if (measurement === "rain_detected") return "fa-cloud-rain";
    if (measurement === "temperature" || measurement === "soil_temperature") return "fa-temperature-half";
    if (measurement === "humidity") return "fa-droplet";
    if (measurement === "soil_moisture") return "fa-seedling";
    if (measurement === "light_intensity") return "fa-sun";
    if (measurement === "soil_ph" || measurement === "water_ph") return "fa-flask";
    if (measurement === "water_level" || measurement === "water_flow") return "fa-water";
    const map = {
      soil: "fa-seedling",
      weather: "fa-cloud-sun",
      water: "fa-droplet",
      automation: "fa-gears",
      advanced: "fa-microchip",
    };
    return map[category] || "fa-gauge-high";
  }

  function formatDisplayValue(sensor) {
    const val = sensor.current_value;
    if (val === null || val === undefined) {
      return { main: "--", unit: sensor.unit || "" };
    }
    if (sensor.unit === "boolean") {
      if (sensor.measurement_type === "rain_detected") {
        return { main: val ? "RAIN / WET" : "DRY", unit: "" };
      }
      return { main: val ? "ACTIVE" : "OFF", unit: "" };
    }
    if (typeof val === "number") {
      const decimals = sensor.measurement_type.includes("ph") || sensor.measurement_type === "soil_ec" ? 2 : 1;
      return { main: val.toFixed(decimals), unit: sensor.unit || "" };
    }
    return { main: String(val), unit: sensor.unit || "" };
  }

  function computeGaugePercent(sensor) {
    const num = sensor.numeric_value;
    if (num === null || num === undefined) return 0;
    if (sensor.unit === "%") return Math.max(0, Math.min(100, num));
    if (sensor.measurement_type === "temperature" || sensor.measurement_type === "soil_temperature") {
      return Math.max(0, Math.min(100, ((num - 0) / 50) * 100));
    }
    if (sensor.measurement_type.includes("ph")) {
      return Math.max(0, Math.min(100, (num / 14) * 100));
    }
    if (sensor.measurement_type === "light_intensity") {
      return Math.max(0, Math.min(100, (num / 80000) * 100));
    }
    if (sensor.measurement_type === "water_flow") {
      return Math.max(0, Math.min(100, (num / 35) * 100));
    }
    return 50;
  }

  function renderWidgetCard(sensor, index, totalCount, options = {}) {
    const { allowReorder = true, onRefresh = null } = options;
    const statusClass = `status-${String(sensor.status || "not-configured").toLowerCase().replace(/\s+/g, "-")}`;
    const icon = iconForCategory(sensor.category, sensor.measurement_type);
    const formatted = formatDisplayValue(sensor);
    const widgetType = (sensor.display && sensor.display.widget_type) || "numeric";
    const pct = computeGaugePercent(sensor);
    const pinText = (sensor.pin_config && sensor.pin_config.pin) || sensor.interface || "";

    let visualBlock = "";
    if (sensor.unit === "boolean") {
      const active = Boolean(sensor.current_value);
      const pillClass = active ? "badge-warning" : "badge-connected";
      visualBlock = `
        <div class="d-flex align-items-center gap-2">
          <span class="status-badge ${pillClass}">
            <i class="fa-solid ${active ? "fa-circle-exclamation" : "fa-circle-check"}"></i>
            ${escapeHtml(formatted.main)}
          </span>
        </div>
      `;
    } else if (widgetType === "percentage_gauge" || widgetType === "gauge" || widgetType === "temperature") {
      visualBlock = `
        <div class="widget-progress" title="${pct.toFixed(0)}%">
          <div class="widget-progress-bar" style="width: ${pct.toFixed(1)}%"></div>
        </div>
      `;
    }

    const rawHint =
      sensor.current_raw_value !== null && sensor.current_raw_value !== undefined
        ? `<div class="widget-meta">Raw ADC: ${escapeHtml(sensor.current_raw_value)} -> Calibrated</div>`
        : "";

    const reorderControls = allowReorder
      ? `
        <button class="btn-icon-xs" data-action="move-left" data-id="${escapeHtml(sensor.sensor_id)}" title="Move widget earlier" ${index === 0 ? "disabled" : ""}>
          <i class="fa-solid fa-arrow-left"></i>
        </button>
        <button class="btn-icon-xs" data-action="move-right" data-id="${escapeHtml(sensor.sensor_id)}" title="Move widget later" ${index === totalCount - 1 ? "disabled" : ""}>
          <i class="fa-solid fa-arrow-right"></i>
        </button>
      `
      : "";

    return `
      <div class="sensor-widget ${statusClass}" data-sensor-id="${escapeHtml(sensor.sensor_id)}">
        <div class="widget-header">
          <div>
            <h4 class="widget-title"><i class="fa-solid ${icon} text-success me-1"></i>${escapeHtml(sensor.name)}</h4>
            <div class="widget-meta">${escapeHtml(sensor.sensor_id)} &bull; ${escapeHtml(sensor.device_id || "Unassigned")} &bull; ${escapeHtml(pinText)}</div>
          </div>
          <div class="text-end">
            ${statusBadge(sensor.status)}
          </div>
        </div>

        <div class="widget-reading-row">
          <div>
            <span class="widget-value">${escapeHtml(formatted.main)}</span>
            <span class="widget-unit">${escapeHtml(formatted.unit)}</span>
          </div>
          <div>${sourcePill(sensor.data_source)}</div>
        </div>

        ${visualBlock}
        ${rawHint}

        <div class="widget-footer">
          <span title="${escapeHtml(sensor.last_updated || "")}">Updated: ${escapeHtml(formatTime(sensor.last_updated))}</span>
          <div class="widget-actions">
            ${reorderControls}
            <button class="btn-icon-xs" data-action="history" data-id="${escapeHtml(sensor.sensor_id)}" title="View history & details">
              <i class="fa-solid fa-chart-line"></i>
            </button>
            <button class="btn-icon-xs" data-action="disable" data-id="${escapeHtml(sensor.sensor_id)}" title="Disable widget">
              <i class="fa-solid fa-power-off"></i>
            </button>
          </div>
        </div>
      </div>
    `;
  }

  function renderGrid(containerId, sensors, options = {}) {
    const container = document.getElementById(containerId);
    if (!container) return;

    const visible = (sensors || []).filter(
      (s) => s.enabled && (!s.display || s.display.show_on_dashboard !== false)
    );

    if (visible.length === 0) {
      container.innerHTML = `
        <div class="agri-card text-center py-4 text-muted">
          <i class="fa-solid fa-circle-info fa-lg mb-2"></i>
          <div>No enabled sensor widgets match this filter. Enable sensors in Sensor Management or register a new sensor in Future Expansion.</div>
        </div>
      `;
      return;
    }

    container.innerHTML = visible
      .map((sensor, idx) => renderWidgetCard(sensor, idx, visible.length, options))
      .join("");

    container.querySelectorAll("button[data-action]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const action = btn.dataset.action;
        const sid = btn.dataset.id;
        if (action === "history") {
          await openSensorModal(sid);
        } else if (action === "disable") {
          try {
            await api(`/api/sensors/${encodeURIComponent(sid)}/disable`, { method: "POST" });
            showToast(`Disabled widget ${sid}`);
            if (options.onRefresh) await options.onRefresh();
          } catch (err) {
            showToast(err.message, true);
          }
        } else if (action === "move-left" || action === "move-right") {
          const ids = visible.map((s) => s.sensor_id);
          const pos = ids.indexOf(sid);
          const target = action === "move-left" ? pos - 1 : pos + 1;
          if (target >= 0 && target < ids.length) {
            [ids[pos], ids[target]] = [ids[target], ids[pos]];
            try {
              await api("/api/sensors/reorder", {
                method: "POST",
                body: JSON.stringify({ sensor_ids: ids }),
              });
              if (options.onRefresh) await options.onRefresh();
            } catch (err) {
              showToast(err.message, true);
            }
          }
        }
      });
    });
  }

  async function openSensorModal(sensorId) {
    try {
      const data = await api(`/api/sensors/${encodeURIComponent(sensorId)}/history?limit=40`);
      const s = data.sensor;
      const readings = data.readings || [];

      let modalEl = document.getElementById("sensorDetailModal");
      if (!modalEl) {
        modalEl = document.createElement("div");
        modalEl.id = "sensorDetailModal";
        modalEl.className = "modal fade";
        modalEl.tabIndex = -1;
        modalEl.innerHTML = `
          <div class="modal-dialog modal-lg modal-dialog-centered">
            <div class="modal-content">
              <div class="modal-header">
                <h5 class="modal-title" id="sensorModalTitle">Sensor Details</h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
              </div>
              <div class="modal-body" id="sensorModalBody"></div>
            </div>
          </div>
        `;
        document.body.appendChild(modalEl);
      }

      document.getElementById("sensorModalTitle").textContent = `${s.name} (${s.sensor_id})`;
      document.getElementById("sensorModalBody").innerHTML = `
        <div class="row g-2 mb-3 small">
          <div class="col-md-4"><strong>Category:</strong> ${escapeHtml(s.category)}</div>
          <div class="col-md-4"><strong>Device:</strong> ${escapeHtml(s.device_id || "Unassigned")}</div>
          <div class="col-md-4"><strong>Interface/Pin:</strong> ${escapeHtml(s.interface)} (${escapeHtml((s.pin_config && s.pin_config.pin) || "-")})</div>
          <div class="col-md-4"><strong>Status:</strong> ${statusBadge(s.status)}</div>
          <div class="col-md-4"><strong>Data Source:</strong> ${sourcePill(s.data_source)}</div>
          <div class="col-md-4"><strong>Thresholds:</strong> <code>${escapeHtml(JSON.stringify(s.thresholds || {}))}</code></div>
        </div>
        <div style="height: 260px;">
          <canvas id="sensorModalChart"></canvas>
        </div>
      `;

      const bsModal = bootstrap.Modal.getOrCreateInstance(modalEl);
      bsModal.show();

      const ctx = document.getElementById("sensorModalChart");
      if (historyChartInstance) {
        historyChartInstance.destroy();
      }
      if (window.Chart && ctx) {
        historyChartInstance = new Chart(ctx, {
          type: "line",
          data: {
            labels: readings.map((r) => new Date(r.timestamp).toLocaleTimeString()),
            datasets: [
              {
                label: `${s.name} (${s.unit})`,
                data: readings.map((r) => (typeof r.value === "boolean" ? (r.value ? 1 : 0) : r.value)),
                borderColor: "#059669",
                backgroundColor: "rgba(16, 185, 129, 0.14)",
                tension: 0.3,
                fill: true,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: { y: { beginAtZero: false } },
          },
        });
      }
    } catch (err) {
      showToast(err.message, true);
    }
  }

  return { renderGrid, openSensorModal };
})();
