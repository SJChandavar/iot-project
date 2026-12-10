/**
 * Overview Dashboard controller.
 */
(() => {
  const { api, showToast, statusBadge, formatTime, escapeHtml } = window.AgriApp;
  let selectedCategory = "all";
  let lastSummary = null;

  async function loadDashboard() {
    try {
      const data = await api("/api/dashboard/summary");
      lastSummary = data;

      document.getElementById("kpiSensors").textContent =
        `${data.sensor_counts.enabled} / ${data.sensor_counts.total_registered}`;
      document.getElementById("kpiDevices").textContent =
        `${data.device_counts.online + data.device_counts.simulated} / ${data.device_counts.total}`;
      document.getElementById("kpiReadings").textContent = data.total_readings;
      document.getElementById("kpiAlerts").textContent = data.active_alert_count;

      renderWidgets();
      renderHardwareIndicators(data.hardware_indicators);
      renderIrrigationQuick(data.irrigation_advisory);
      renderRecentAlerts(data.active_alerts);
      window.AgriApp.refreshTopbarStatus();
    } catch (err) {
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

  function renderHardwareIndicators(ind) {
    const el = document.getElementById("hardwareIndicatorsBox");
    if (!el || !ind) return;
    const led = ind.rgb_led;
    const buz = ind.buzzer;
    el.innerHTML = `
      <div class="d-flex align-items-center justify-content-between mb-2">
        <div class="d-flex align-items-center gap-2">
          <span class="led-dot" style="background:${escapeHtml(led.hex)};"></span>
          <div>
            <div class="fw-bold">RGB LED: ${escapeHtml(led.color)} (${escapeHtml(led.state)})</div>
            <div class="small text-muted">Pins: R=${led.pins.red}, G=${led.pins.green}, B=${led.pins.blue}</div>
          </div>
        </div>
        ${statusBadge(led.state)}
      </div>
      <div class="d-flex align-items-center justify-content-between pt-2 border-top">
        <div>
          <div class="fw-bold">
            <i class="fa-solid fa-volume-high me-1"></i>
            Buzzer (${buz.pin}): ${buz.recommended_active ? "TRIGGER RECOMMENDED" : "STANDBY"}
          </div>
          <div class="small text-muted">
            Cooldown: ${buz.cooldown_remaining_seconds}s remaining &bull; Max pulse: ${buz.max_pulse_seconds}s
            ${buz.muted ? " &bull; <strong class='text-warning'>Muted</strong>" : ""}
          </div>
        </div>
        <button class="btn-agri-outline btn-sm" id="btnMuteBuzzerOverview">Mute 15m</button>
      </div>
      <div class="small text-muted mt-2">${escapeHtml(ind.mode_note)}</div>
    `;
    const muteBtn = document.getElementById("btnMuteBuzzerOverview");
    if (muteBtn) {
      muteBtn.onclick = async () => {
        await api("/api/hardware-indicators/mute-buzzer", {
          method: "POST",
          body: JSON.stringify({ minutes: 15 }),
        });
        showToast("Buzzer alert output muted for 15 minutes.");
        loadDashboard();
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

    const stepBtn = document.getElementById("btnQuickStepSim");
    if (stepBtn) {
      stepBtn.addEventListener("click", async () => {
        await api("/api/simulator/step", { method: "POST", body: JSON.stringify({}) });
        showToast("Generated new simulated sensor tick.");
        loadDashboard();
      });
    }

    loadDashboard();
    setInterval(loadDashboard, 5000);
  });
})();
