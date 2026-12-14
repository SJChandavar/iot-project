/**
 * Generic data-driven dynamic sensor widget renderer.
 * Supports arbitrary registered sensor types, honest calibration states,
 * and live rain/staleness status indicators.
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

  function isSensorCalibrated(sensor) {
    if (typeof sensor.is_calibrated === "boolean") {
      return sensor.is_calibrated;
    }
    if (sensor.measurement_type !== "soil_moisture") return true;
    const cal = sensor.calibration || {};
    return (
      cal.raw_dry !== null &&
      cal.raw_dry !== undefined &&
      cal.raw_wet !== null &&
      cal.raw_wet !== undefined &&
      Number(cal.raw_dry) !== Number(cal.raw_wet)
    );
  }

  function isSensorStale(sensor) {
    if (sensor.is_stale === true) return true;
    if (sensor.status === "DISCONNECTED") return true;
    if (sensor.data_source === "hardware") {
      if (!sensor.last_updated) return true;
      if (sensor.server_time) {
        const ageMs = Date.parse(sensor.server_time) - Date.parse(sensor.last_updated);
        const limitMs = (sensor.stale_after_seconds || 30) * 1000;
        if (Number.isFinite(ageMs) && ageMs > limitMs) return true;
      }
    }
    return false;
  }

  function getRainStatus(sensor) {
    const stale = isSensorStale(sensor);
    if (stale) {
      return {
        label: "SENSOR OFFLINE",
        color: "grey",
        dotHex: "#6b7280",
        pillClass: "rain-grey",
        widgetClass: "rain-grey",
        note: "No recent reading within stale timeout.",
      };
    }
    const val = sensor.current_value;
    if (val === null || val === undefined) {
      return {
        label: "DATA UNAVAILABLE",
        color: "grey",
        dotHex: "#6b7280",
        pillClass: "rain-grey",
        widgetClass: "rain-grey",
        note: "Waiting for rain sensor reading.",
      };
    }
    if (Boolean(val)) {
      return {
        label: "RAIN DETECTED",
        color: "yellow",
        dotHex: "#eab308",
        pillClass: "rain-yellow",
        widgetClass: "rain-yellow",
        note: "FC-37 plate wet (DO = LOW).",
      };
    }
    return {
      label: "NO RAIN",
      color: "green",
      dotHex: "#16a34a",
      pillClass: "rain-green",
      widgetClass: "rain-green",
      note: "FC-37 plate dry (DO = HIGH).",
    };
  }

  function formatDisplayValue(sensor) {
    if (isSensorStale(sensor)) {
      return { main: "--", unit: sensor.unit === "boolean" ? "" : (sensor.unit || "") };
    }
    if (
      sensor.measurement_type === "soil_moisture" &&
      !isSensorCalibrated(sensor) &&
      sensor.data_source === "hardware"
    ) {
      return { main: "--", unit: "%" };
    }
    const val = sensor.current_value;
    if (val === null || val === undefined) {
      return { main: "--", unit: sensor.unit === "boolean" ? "" : (sensor.unit || "") };
    }
    if (sensor.unit === "boolean") {
      if (sensor.measurement_type === "rain_detected") {
        return { main: val ? "RAIN DETECTED" : "NO RAIN", unit: "" };
      }
      return { main: val ? "ACTIVE" : "OFF", unit: "" };
    }
    if (typeof val === "number") {
      const decimals =
        sensor.measurement_type.includes("ph") || sensor.measurement_type === "soil_ec" ? 2 : 1;
      return { main: val.toFixed(decimals), unit: sensor.unit || "" };
    }
    return { main: String(val), unit: sensor.unit || "" };
  }

  function computeGaugePercent(sensor) {
    if (isSensorStale(sensor)) return 0;
    const num = sensor.numeric_value;
    if (num === null || num === undefined) return 0;
    if (sensor.unit === "%") return Math.max(0, Math.min(100, num));
    if (sensor.measurement_type === "temperature" || sensor.measurement_type === "soil_temperature") {
      return Math.max(0, Math.min(100, (num / 50) * 100));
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
    const { allowReorder = true } = options;
    const stale = isSensorStale(sensor);
    const effectiveStatus = stale ? "DISCONNECTED" : sensor.status;
    let statusClass = `status-${String(effectiveStatus || "not-configured").toLowerCase().replace(/\s+/g, "-")}`;
    const icon = iconForCategory(sensor.category, sensor.measurement_type);
    const formatted = formatDisplayValue(sensor);
    const widgetType = (sensor.display && sensor.display.widget_type) || "numeric";
    const pct = computeGaugePercent(sensor);
    const pinText = (sensor.pin_config && sensor.pin_config.pin) || sensor.interface || "";
    const isSoil = sensor.measurement_type === "soil_moisture";
    const isRain = sensor.measurement_type === "rain_detected";
    const calibrated = isSensorCalibrated(sensor);
    const deviceLabel =
      sensor.device_id === "ESP32_01" ? "ESP8266 (ESP32_01)" : sensor.device_id || "Unassigned";

    let readingRowHtml = `
      <div class="widget-reading-row">
        <div>
          <span class="widget-value">${escapeHtml(formatted.main)}</span>
          <span class="widget-unit">${escapeHtml(formatted.unit)}</span>
        </div>
        <div>${sourcePill(sensor.data_source)}</div>
      </div>
    `;

    let visualBlock = "";
    if (isRain) {
      const rain = getRainStatus(sensor);
      statusClass = `${statusClass} ${rain.widgetClass}`;
      readingRowHtml = `
        <div class="widget-reading-row align-items-center">
          <div>
            <span class="rain-status-pill ${rain.pillClass}">
              <span class="status-dot" style="background:${rain.dotHex};"></span>
              ${escapeHtml(rain.label)}
            </span>
          </div>
          <div>${sourcePill(sensor.data_source)}</div>
        </div>
      `;
      visualBlock = `<div class="widget-meta">${escapeHtml(rain.note)}</div>`;
    } else if (stale) {
      visualBlock = `
        <div class="p-2 rounded border bg-light small text-muted">
          <strong>SENSOR OFFLINE:</strong> Reading is older than ${escapeHtml(sensor.stale_after_seconds || 30)}s.
        </div>
      `;
    } else if (sensor.unit === "boolean") {
      if (sensor.current_value === null || sensor.current_value === undefined) {
        visualBlock = `<div class="widget-meta text-muted">DATA UNAVAILABLE</div>`;
      } else {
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
      }
    } else if (isSoil && !calibrated) {
      visualBlock = `
        <div class="p-2 rounded border bg-light small">
          <div class="d-flex justify-content-between align-items-center mb-1">
            <span class="status-badge badge-warning">Not calibrated</span>
            <a href="/sensors" class="text-success fw-bold text-decoration-none">Calibrate &rarr;</a>
          </div>
          <div class="text-muted">Enter dry &amp; wet soil reference values in Sensor Management to convert raw ADC into %.</div>
        </div>
      `;
    } else if (
      widgetType === "percentage_gauge" ||
      widgetType === "gauge" ||
      widgetType === "temperature"
    ) {
      visualBlock = `
        <div class="widget-progress" title="${pct.toFixed(0)}%">
          <div class="widget-progress-bar" style="width: ${pct.toFixed(1)}%"></div>
        </div>
      `;
    }

    let rawHint = "";
    if (!stale && sensor.current_raw_value !== null && sensor.current_raw_value !== undefined) {
      rawHint = calibrated
        ? `<div class="widget-meta">Raw ADC: <strong>${escapeHtml(sensor.current_raw_value)}</strong> &bull; Calibrated</div>`
        : `<div class="widget-meta">Raw ADC: <strong>${escapeHtml(sensor.current_raw_value)}</strong> (uncalibrated)</div>`;
    } else if (!stale && isSoil && !calibrated) {
      rawHint = `<div class="widget-meta">Raw ADC: <strong>--</strong> (waiting for sensor reading)</div>`;
    }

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
            <div class="widget-meta">${escapeHtml(sensor.sensor_id)} &bull; ${escapeHtml(deviceLabel)} &bull; Pin: ${escapeHtml(pinText)}</div>
          </div>
          <div class="text-end">
            ${statusBadge(effectiveStatus)}
          </div>
        </div>

        ${readingRowHtml}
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
      const data = await api(`/api/sensors/${encodeURIComponent(sensorId)}/history?limit=60`);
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

      const cal = s.calibration || {};
      const calLabel =
        s.measurement_type === "soil_moisture"
          ? isSensorCalibrated(s)
            ? `Calibrated (dry=${cal.raw_dry}, wet=${cal.raw_wet})`
            : "Not calibrated"
          : "N/A";

      document.getElementById("sensorModalTitle").textContent = `${s.name} (${s.sensor_id})`;
      document.getElementById("sensorModalBody").innerHTML = `
        <div class="row g-2 mb-3 small">
          <div class="col-md-4"><strong>Category:</strong> ${escapeHtml(s.category)}</div>
          <div class="col-md-4"><strong>Device:</strong> ${escapeHtml(s.device_id || "Unassigned")}</div>
          <div class="col-md-4"><strong>Interface / Pin:</strong> ${escapeHtml(s.interface)} (${escapeHtml((s.pin_config && s.pin_config.pin) || "-")})</div>
          <div class="col-md-4"><strong>Status:</strong> ${statusBadge(s.status)}</div>
          <div class="col-md-4"><strong>Data Source:</strong> ${sourcePill(s.data_source)}</div>
          <div class="col-md-4"><strong>Calibration:</strong> ${escapeHtml(calLabel)}</div>
        </div>
        ${s.description ? `<p class="small text-muted mb-3">${escapeHtml(s.description)}</p>` : ""}
        <div style="height: 260px;" id="sensorModalChartWrap">
          <canvas id="sensorModalChart"></canvas>
        </div>
      `;

      const bsModal = bootstrap.Modal.getOrCreateInstance(modalEl);
      bsModal.show();

      const ctx = document.getElementById("sensorModalChart");
      if (historyChartInstance) {
        historyChartInstance.destroy();
      }
      if (!readings.length) {
        document.getElementById("sensorModalChartWrap").innerHTML =
          `<div class="text-center text-muted py-5 small">No historical readings recorded for this sensor yet.</div>`;
        return;
      }

      if (window.Chart && ctx) {
        const hasNumericVal = readings.some((r) => r.value !== null && r.value !== undefined);
        const hasRawVal = readings.some((r) => r.raw_value !== null && r.raw_value !== undefined);
        const datasets = [];

        if (hasNumericVal) {
          datasets.push({
            label: `${s.name} (${s.unit})`,
            data: readings.map((r) => (typeof r.value === "boolean" ? (r.value ? 1 : 0) : r.value)),
            borderColor: "#059669",
            backgroundColor: "rgba(16, 185, 129, 0.14)",
            tension: 0.3,
            spanGaps: true,
            fill: true,
            yAxisID: "y",
          });
        }
        if (hasRawVal && s.measurement_type === "soil_moisture") {
          datasets.push({
            label: "Raw Soil ADC",
            data: readings.map((r) => r.raw_value),
            borderColor: "#d97706",
            backgroundColor: "rgba(217, 119, 6, 0.12)",
            tension: 0.25,
            spanGaps: true,
            fill: !hasNumericVal,
            yAxisID: hasNumericVal ? "yRaw" : "y",
          });
        }

        const scales = { y: { beginAtZero: false } };
        if (hasNumericVal && hasRawVal && s.measurement_type === "soil_moisture") {
          scales.yRaw = {
            type: "linear",
            position: "right",
            grid: { drawOnChartArea: false },
            title: { display: true, text: "Raw ADC" },
          };
        }

        historyChartInstance = new Chart(ctx, {
          type: "line",
          data: {
            labels: readings.map((r) => new Date(r.timestamp).toLocaleTimeString()),
            datasets,
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            scales,
          },
        });
      }
    } catch (err) {
      showToast(err.message, true);
    }
  }

  return { renderGrid, openSensorModal, getRainStatus, isSensorStale };
})();
