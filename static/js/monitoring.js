/**
 * Live Monitoring & Sensor Simulation Engine controller.
 */
(() => {
  const { api, showToast, statusBadge, sourcePill, escapeHtml } = window.AgriApp;

  async function refreshMonitoring() {
    try {
      const [simStatus, sensorData] = await Promise.all([
        api("/api/simulator/status"),
        api("/api/sensors"),
      ]);

      const stateText = document.getElementById("simStateText");
      const ticksText = document.getElementById("simTicksText");
      const intervalInput = document.getElementById("simIntervalInput");
      if (stateText) {
        stateText.innerHTML = simStatus.running
          ? statusBadge("SIMULATED").replace("SIMULATED", "RUNNING")
          : statusBadge("PLANNED").replace("PLANNED", "STOPPED");
      }
      if (ticksText) ticksText.textContent = simStatus.ticks_completed;
      if (intervalInput && document.activeElement !== intervalInput) {
        intervalInput.value = simStatus.interval_seconds;
      }

      window.AgriWidgets.renderGrid("monitoringWidgetGrid", sensorData.sensors, {
        allowReorder: false,
        onRefresh: refreshMonitoring,
      });
      renderPerSensorSimControls(simStatus.sensors || []);
      window.AgriApp.refreshTopbarStatus();
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function renderPerSensorSimControls(sensors) {
    const tbody = document.getElementById("simControlTableBody");
    if (!tbody) return;
    if (!sensors.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted">No enabled sensors registered.</td></tr>`;
      return;
    }

    tbody.innerHTML = sensors
      .map((s) => {
        const isBool = s.unit === "boolean";
        const overrideControl = isBool
          ? `<select class="form-select form-select-sm d-inline-block w-auto" id="ovr_${escapeHtml(s.sensor_id)}">
               <option value="true" ${s.current_value ? "selected" : ""}>true (Wet/Active)</option>
               <option value="false" ${!s.current_value ? "selected" : ""}>false (Dry/Off)</option>
             </select>`
          : `<input type="number" step="0.1" class="form-control form-control-sm d-inline-block" style="width:100px" id="ovr_${escapeHtml(s.sensor_id)}" value="${s.current_value ?? ""}">`;

        return `
          <tr>
            <td><strong>${escapeHtml(s.name)}</strong><div class="small text-muted">${escapeHtml(s.sensor_id)}</div></td>
            <td>${statusBadge(s.status)} ${sourcePill(s.data_source)}</td>
            <td><strong>${s.current_value ?? "--"}</strong> ${escapeHtml(s.unit)}</td>
            <td>
              <div class="form-check form-switch">
                <input class="form-check-input sim-toggle-chk" type="checkbox" data-id="${escapeHtml(s.sensor_id)}" ${s.simulation_enabled ? "checked" : ""}>
              </div>
            </td>
            <td>
              <div class="d-flex gap-1 align-items-center">
                ${overrideControl}
                <button class="btn-agri-outline btn-sm btn-override-sim" data-id="${escapeHtml(s.sensor_id)}" data-bool="${isBool}">Set</button>
              </div>
            </td>
            <td>
              <button class="btn-agri-outline btn-sm btn-step-one" data-id="${escapeHtml(s.sensor_id)}">
                <i class="fa-solid fa-forward-step"></i> Step
              </button>
            </td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".sim-toggle-chk").forEach((chk) => {
      chk.addEventListener("change", async () => {
        try {
          await api(`/api/simulator/sensor/${encodeURIComponent(chk.dataset.id)}/toggle`, {
            method: "POST",
            body: JSON.stringify({ enabled: chk.checked }),
          });
          showToast(`Updated simulation toggle for ${chk.dataset.id}`);
          refreshMonitoring();
        } catch (err) {
          showToast(err.message, true);
        }
      });
    });

    tbody.querySelectorAll(".btn-override-sim").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.id;
        const input = document.getElementById(`ovr_${sid}`);
        let val = input.value;
        if (btn.dataset.bool === "true") {
          val = val === "true";
        } else {
          if (val === "") return showToast("Enter a numeric value first.", true);
          val = Number(val);
        }
        try {
          await api("/api/simulator/override", {
            method: "POST",
            body: JSON.stringify({ sensor_id: sid, value: val }),
          });
          showToast(`Injected manual simulated value for ${sid}`);
          refreshMonitoring();
        } catch (err) {
          showToast(err.message, true);
        }
      });
    });

    tbody.querySelectorAll(".btn-step-one").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api("/api/simulator/step", {
            method: "POST",
            body: JSON.stringify({ sensor_id: btn.dataset.id }),
          });
          showToast(`Simulated single reading for ${btn.dataset.id}`);
          refreshMonitoring();
        } catch (err) {
          showToast(err.message, true);
        }
      });
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("btnStartSim")?.addEventListener("click", async () => {
      try {
        const interval = Number(document.getElementById("simIntervalInput").value || 5);
        await api("/api/simulator/start", {
          method: "POST",
          body: JSON.stringify({ interval_seconds: interval }),
        });
        showToast("Simulation engine started.");
        refreshMonitoring();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    document.getElementById("btnStopSim")?.addEventListener("click", async () => {
      try {
        await api("/api/simulator/stop", { method: "POST" });
        showToast("Simulation engine stopped.");
        refreshMonitoring();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    document.getElementById("btnStepAllSim")?.addEventListener("click", async () => {
      try {
        await api("/api/simulator/step", { method: "POST", body: JSON.stringify({}) });
        showToast("Simulated all enabled sensors.");
        refreshMonitoring();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    document.getElementById("btnSaveInterval")?.addEventListener("click", async () => {
      try {
        const interval = Number(document.getElementById("simIntervalInput").value || 5);
        await api("/api/simulator/interval", {
          method: "POST",
          body: JSON.stringify({ interval_seconds: interval }),
        });
        showToast(`Simulation interval set to ${interval}s.`);
        refreshMonitoring();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    document.getElementById("btnGenHistory")?.addEventListener("click", async () => {
      try {
        const res = await api("/api/simulator/history", {
          method: "POST",
          body: JSON.stringify({ hours: 24, step_minutes: 30 }),
        });
        showToast(`Generated ${res.inserted} historical simulated points.`);
        refreshMonitoring();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    refreshMonitoring();
    setInterval(refreshMonitoring, 4000);
  });
})();
