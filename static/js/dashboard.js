/**
 * Overview Dashboard controller.
 */
(() => {
  const { api, showToast, statusBadge, formatTime, escapeHtml } = window.AgriApp;
  let selectedCategory = "all";
  let lastSummary = null;

  function rainPillMeta(rainStatus) {
    const st = (rainStatus && rainStatus.state) || "DATA UNAVAILABLE";
    const clr = (rainStatus && rainStatus.color) || "grey";
    if (clr === "yellow") return { label: st, cls: "rain-yellow", dotHex: "#eab308" };
    if (clr === "green") return { label: st, cls: "rain-green", dotHex: "#16a34a" };
    return { label: st, cls: "rain-grey", dotHex: "#6b7280" };
  }

  function formatRgbHardwareLine(rgb) {
    if (rgb && rgb.reported_state && rgb.reported_state !== "NOT_REPORTED" && rgb.reported_color) {
      const stateWord = rgb.active === true ? "ON" : rgb.active === false ? "OFF" : "Active";
      return `Reported by firmware: ${rgb.reported_color} (${stateWord})`;
    }
    return "Not reported by firmware";
  }

  async function loadDashboard() {
    const errBanner = document.getElementById("dashboardErrorBanner");
    try {
      const data = await api("/api/dashboard/summary");
      if (errBanner) errBanner.classList.add("d-none");
      lastSummary = data;

      const byStatus = (data.sensor_counts && data.sensor_counts.by_status) || {};
      const onlineSensors = (byStatus.CONNECTED || 0) + (byStatus.SIMULATED || 0);
      document.getElementById("kpiSensors").textContent =
        `${onlineSensors} / ${data.sensor_counts.total_registered}`;

      const hw = data.hardware_status || {};
      const ctrl = hw.controller || {};
      document.getElementById("kpiDevices").textContent =
        ctrl.status ? String(ctrl.status).toUpperCase() : `${data.device_counts.online + data.device_counts.simulated} / ${data.device_counts.total}`;

      const rainMeta = rainPillMeta(hw.rain_status || (data.hardware_indicators && data.hardware_indicators.rain_status));
      const envEl = document.getElementById("kpiEnvSummary");
      if (envEl) {
        envEl.textContent = `Rain: ${rainMeta.label} • Alerts: ${hw.environment_status || "Normal"}`;
      }

      document.getElementById("kpiReadings").textContent = data.total_readings;
      const updEl = document.getElementById("kpiLastUpdate");
      if (updEl) {
        updEl.textContent = `Last update: ${formatTime(hw.last_data_update)}`;
      }
      document.getElementById("kpiAlerts").textContent = data.active_alert_count;

      renderWidgets();
      renderHardwareIndicators(data.hardware_indicators);
      renderHardwareStatusPanel(hw);
      renderIrrigationQuick(data.irrigation_advisory);
      renderRecentAlerts(data.active_alerts);
      window.AgriApp.refreshTopbarStatus();
    } catch (err) {
      if (errBanner) {
        errBanner.textContent = `Unable to refresh dashboard data (rain/sensor status unavailable): ${err.message}`;
        errBanner.classList.remove("d-none");
      }
      const envEl = document.getElementById("kpiEnvSummary");
      if (envEl) envEl.textContent = "Rain: DATA UNAVAILABLE (API error)";
      showToast(`Dashboard error: ${err.message}`, true);
    }
  }

  function renderWidgets() {
    if (!lastSummary) return;
    const filtered =
      selectedCategory === "all"
        ? lastSummary.sensors
        : lastSummary.sensors.filter((s) => s.category === selectedCategory);

    window.AgriWidgets.renderGrid("overviewWidgetGrid", filtered, {
      allowReorder: selectedCategory === "all",
      onRefresh: loadDashboard,
    });
  }

  function renderHardwareStatusPanel(hw) {
    const el = document.getElementById("hardwareStatusPanel");
    if (!el || !hw || !hw.controller) return;
    const ctrl = hw.controller;
    const s = hw.sensors || {};
    const rgb = hw.rgb_led || {};
    const buz = hw.buzzer || {};
    const rainMeta = rainPillMeta(hw.rain_status);

    const sensorRow = (label, item, extra = "") => {
      if (!item) {
        return `<div class="p-2 border rounded bg-light"><strong>${label}:</strong> <span class="text-muted">Not registered</span></div>`;
      }
      const st = item.is_stale ? "DISCONNECTED" : item.status;
      return `
        <div class="p-2 border rounded bg-light d-flex justify-content-between align-items-center gap-2">
          <div>
            <strong>${escapeHtml(label)}</strong>
            <div class="text-muted">${escapeHtml((item.pin_config && item.pin_config.pin) || item.interface)}${extra ? " &bull; " + escapeHtml(extra) : ""}</div>
          </div>
          ${statusBadge(st)}
        </div>
      `;
    };

    const soilCalExtra = s.soil_moisture
      ? (s.soil_moisture.is_calibrated ? "Calibrated" : "Not Calibrated")
      : "";

    const rgbDotColor =
      rgb.reported_state && rgb.reported_state !== "NOT_REPORTED" && rgb.reported_color
        ? (rgb.reported_color === "YELLOW" ? "#eab308" : rgb.reported_color === "RED" ? "#dc2626" : "#16a34a")
        : "#9ca3af";

    el.innerHTML = `
      <div class="row g-2">
        <div class="col-md-6 col-xl-4">
          <div class="p-2 border rounded bg-light d-flex justify-content-between align-items-center gap-2">
            <div>
              <strong>NodeMCU ESP8266 (<code>${escapeHtml(ctrl.device_id)}</code>)</strong>
              <div class="text-muted">Mode: ${escapeHtml(ctrl.operating_mode)} &bull; Last seen: ${escapeHtml(formatTime(ctrl.last_seen))}</div>
            </div>
            ${statusBadge(ctrl.status)}
          </div>
        </div>
        <div class="col-md-6 col-xl-4">${sensorRow("Resistive Soil Sensor", s.soil_moisture, soilCalExtra)}</div>
        <div class="col-md-6 col-xl-4">${sensorRow("DHT11 (Temp & Humidity)", s.temperature, s.humidity ? `Humidity: ${s.humidity.status}` : "")}</div>
        <div class="col-md-6 col-xl-4">
          <div class="p-2 border rounded bg-light d-flex justify-content-between align-items-center gap-2">
            <div>
              <strong>FC-37 Rain Sensor (D5)</strong>
              <div class="mt-1">
                <span class="rain-status-pill ${rainMeta.cls}" style="padding: 0.15rem 0.5rem; font-size: 0.72rem;">
                  <span class="status-dot" style="width:9px;height:9px;background:${rainMeta.dotHex};"></span>
                  ${escapeHtml(rainMeta.label)}
                </span>
              </div>
            </div>
            ${statusBadge(s.rain && s.rain.is_stale ? "DISCONNECTED" : (s.rain ? s.rain.status : "NOT CONFIGURED"))}
          </div>
        </div>
        <div class="col-md-6 col-xl-4">
          <div class="p-2 border rounded bg-light d-flex justify-content-between align-items-center gap-2">
            <div>
              <strong>RGB LED Hardware Status</strong>
              <div class="text-muted">${escapeHtml(formatRgbHardwareLine(rgb))}</div>
              <div class="text-muted">Pins: R=${escapeHtml(rgb.pins.red)}, G=${escapeHtml(rgb.pins.green)}, B=${escapeHtml(rgb.pins.blue)}</div>
            </div>
            <span class="led-dot" style="background:${escapeHtml(rgbDotColor)};" title="Firmware-reported RGB state"></span>
          </div>
        </div>
        <div class="col-md-6 col-xl-4">
          <div class="p-2 border rounded bg-light">
            <div class="d-flex justify-content-between align-items-center">
              <strong>3V Active Buzzer</strong>
              ${statusBadge(buz.muted ? "WARNING" : (buz.sound_enabled ? "CONNECTED" : "OFFLINE")).replace("CONNECTED", "SOUND ON").replace("OFFLINE", "SOUND OFF").replace("WARNING", "MUTED")}
            </div>
            <div class="text-muted">
              Pattern: <code>${escapeHtml(buz.pattern || "OFF")}</code> &bull;
              Hardware: ${buz.reported_at ? `${escapeHtml(buz.reported_output_state)} (${escapeHtml(buz.reported_pattern || "OFF")})` : "Not reported by firmware"}
            </div>
          </div>
        </div>
      </div>
    `;
  }

  function renderHardwareIndicators(ind) {
    const el = document.getElementById("hardwareIndicatorsBox");
    if (!el || !ind) return;
    const led = ind.rgb_led;
    const buz = ind.buzzer;
    const rainMeta = rainPillMeta(ind.rain_status);

    el.innerHTML = `
      <div class="d-flex align-items-center justify-content-between mb-2 pb-2 border-bottom">
        <div>
          <div class="small text-muted fw-bold text-uppercase">Live Rain Sensor Status</div>
          <span class="rain-status-pill ${rainMeta.cls} mt-1">
            <span class="status-dot" style="background:${rainMeta.dotHex};"></span>
            ${escapeHtml(rainMeta.label)}
          </span>
        </div>
        <div class="text-end">
          <div class="small text-muted fw-bold text-uppercase">Alert Status</div>
          ${statusBadge(ind.active_critical_count > 0 ? "Critical" : (ind.active_warning_count > 0 ? "Warning" : "Connected")).replace("CONNECTED", "NORMAL")}
        </div>
      </div>

      <div class="d-flex align-items-center justify-content-between mb-2">
        <div class="d-flex align-items-center gap-2">
          <span class="led-dot" style="background:${escapeHtml(led.hex)};"></span>
          <div>
            <div class="fw-bold">RGB Indicator: ${escapeHtml(led.color)} (${escapeHtml(led.state)})</div>
            <div class="small text-muted">
              ${escapeHtml(formatRgbHardwareLine(led))}
            </div>
          </div>
        </div>
      </div>

      <div class="pt-2 border-top">
        <div class="d-flex align-items-center justify-content-between gap-2 flex-wrap">
          <div>
            <div class="fw-bold">
              <i class="fa-solid fa-volume-high me-1"></i>
              3V Active Buzzer: ${escapeHtml(buz.pattern || "OFF")}
            </div>
            <div class="small text-muted">
              Sound: <strong>${buz.sound_enabled ? "Enabled" : "Disabled"}</strong> &bull;
              ${buz.muted ? "<strong class='text-warning'>Muted</strong>" : "Unmuted"}
            </div>
          </div>
          <div class="d-flex gap-1 flex-wrap">
            <button class="btn-agri-outline btn-sm" id="btnToggleMuteOverview">${buz.muted ? "Unmute" : "Mute 15m"}</button>
            <button class="btn-agri-outline btn-sm" id="btnToggleSoundOverview">${buz.sound_enabled ? "Disable Sound" : "Enable Sound"}</button>
          </div>
        </div>
      </div>
      <div class="small text-muted mt-2">${escapeHtml(ind.mode_note)}</div>
    `;
    const muteBtn = document.getElementById("btnToggleMuteOverview");
    if (muteBtn) {
      muteBtn.onclick = async () => {
        try {
          if (buz.muted) {
            await api("/api/hardware-indicators/unmute-buzzer", { method: "POST" });
            showToast("Buzzer unmuted.");
          } else {
            await api("/api/hardware-indicators/mute-buzzer", {
              method: "POST",
              body: JSON.stringify({ minutes: 15 }),
            });
            showToast("Buzzer muted for 15 minutes.");
          }
          loadDashboard();
        } catch (err) {
          showToast(err.message, true);
        }
      };
    }
    const soundBtn = document.getElementById("btnToggleSoundOverview");
    if (soundBtn) {
      soundBtn.onclick = async () => {
        try {
          await api("/api/hardware-indicators/sound", {
            method: "POST",
            body: JSON.stringify({ enabled: !buz.sound_enabled }),
          });
          showToast(`Alert sound ${!buz.sound_enabled ? "enabled" : "disabled"}.`);
          loadDashboard();
        } catch (err) {
          showToast(err.message, true);
        }
      };
    }
  }

  function renderIrrigationQuick(adv) {
    const el = document.getElementById("irrigationQuickBox");
    if (!el || !adv) return;
    el.innerHTML = `
      <div class="fw-bold text-success mb-1">${escapeHtml(adv.recommendation)}</div>
      <ul class="small mb-2 ps-3">
        ${(adv.reasons || []).map((r) => `<li>${escapeHtml(r)}</li>`).join("")}
      </ul>
      <div class="small text-muted">
        Mode: <strong>${escapeHtml(adv.automation.mode)}</strong> &bull;
        Sources: ${adv.data_sources.length ? adv.data_sources.map((s) => escapeHtml(s.toUpperCase())).join(", ") : "None"}
      </div>
    `;
  }

  function renderRecentAlerts(alerts) {
    const el = document.getElementById("overviewAlertsList");
    if (!el) return;
    if (!alerts || alerts.length === 0) {
      el.innerHTML = `<div class="text-muted small">No unacknowledged alerts.</div>`;
      return;
    }
    el.innerHTML = alerts
      .slice(0, 5)
      .map(
        (a) => `
        <div class="d-flex justify-content-between align-items-start py-2 border-bottom small">
          <div>
            ${statusBadge(a.severity)}
            <strong class="ms-1">${escapeHtml(a.alert_type)}</strong>
            <div class="text-muted">${escapeHtml(a.message)}</div>
          </div>
          <span class="text-muted ms-2 text-nowrap">${escapeHtml(formatTime(a.timestamp))}</span>
        </div>
      `
      )
      .join("");
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("#categoryFilterPills button").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#categoryFilterPills button").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        selectedCategory = btn.dataset.category;
        renderWidgets();
      });
    });

    document.getElementById("btnRefreshDashboard")?.addEventListener("click", async () => {
      await loadDashboard();
      showToast("Sensor readings refreshed.");
    });

    const stepBtn = document.getElementById("btnQuickStepSim");
    if (stepBtn) {
      stepBtn.addEventListener("click", async () => {
        try {
          await api("/api/simulator/step", { method: "POST", body: JSON.stringify({}) });
          showToast("Generated new simulated sensor tick.");
          loadDashboard();
        } catch (err) {
          showToast(err.message, true);
        }
      });
    }

    loadDashboard();
    setInterval(loadDashboard, 3000);
  });
})();
