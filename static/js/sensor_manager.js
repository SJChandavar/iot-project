/**
 * Sensor Management and Future Expansion Wizard controller.
 */
(() => {
  const { api, showToast, statusBadge, sourcePill, formatTime, escapeHtml } = window.AgriApp;

  // =========================================================================
  // Sensor Management Page
  // =========================================================================
  async function loadSensorsTable() {
    const tbody = document.getElementById("sensorRegistryTableBody");
    if (!tbody) return;
    try {
      const cat = document.getElementById("sensorCatFilter")?.value || "all";
      const [sensorRes, deviceRes] = await Promise.all([
        api(`/api/sensors?category=${encodeURIComponent(cat)}`),
        api("/api/devices"),
      ]);
      const sensors = sensorRes.sensors || [];
      window.__devicesCache = deviceRes.devices || [];
      window.__sensorsCache = sensors;

      if (!sensors.length) {
        tbody.innerHTML = `<tr><td colspan="8" class="text-center text-muted py-3">No sensors registered in this category.</td></tr>`;
        return;
      }

      tbody.innerHTML = sensors
        .map((s) => {
          const pin = (s.pin_config && s.pin_config.pin) || "-";
          const isSoil = s.measurement_type === "soil_moisture";
          const isCalibrated = s.is_calibrated !== false;
          let latestDisplay = `<strong>${s.current_value ?? "--"}</strong> ${escapeHtml(s.unit)}`;
          if (isSoil && !isCalibrated) {
            latestDisplay = `<span class="badge bg-warning text-dark">Not calibrated</span>` +
              (s.current_raw_value !== null && s.current_raw_value !== undefined
                ? `<div class="small text-muted">Raw ADC: ${escapeHtml(s.current_raw_value)}</div>`
                : "");
          } else if (s.current_raw_value !== null && s.current_raw_value !== undefined) {
            latestDisplay += `<div class="small text-muted">Raw ADC: ${escapeHtml(s.current_raw_value)}</div>`;
          }
          const calibrateBtn = (isSoil || s.interface === "ADC")
            ? `<button class="btn-agri btn-sm btn-calibrate-sensor" data-id="${escapeHtml(s.sensor_id)}">Calibrate</button>`
            : "";
          return `
            <tr>
              <td>
                <strong>${escapeHtml(s.name)}</strong>
                <div class="small text-muted"><code>${escapeHtml(s.sensor_id)}</code> &bull; ${escapeHtml(s.measurement_type)}</div>
              </td>
              <td>${escapeHtml(s.category)}</td>
              <td>${escapeHtml(s.device_id || "Unassigned")}</td>
              <td>${escapeHtml(s.interface)} <span class="text-muted small">(${escapeHtml(pin)})</span></td>
              <td>${latestDisplay}</td>
              <td>${statusBadge(s.status)} ${sourcePill(s.data_source)}</td>
              <td class="small text-muted">${escapeHtml(formatTime(s.last_updated))}</td>
              <td>
                <div class="d-flex gap-1 flex-wrap">
                  ${calibrateBtn}
                  <button class="btn-agri-outline btn-sm btn-toggle-sensor" data-id="${escapeHtml(s.sensor_id)}" data-enabled="${s.enabled}">
                    ${s.enabled ? "Disable" : "Enable"}
                  </button>
                  <button class="btn-agri-outline btn-sm btn-edit-sensor" data-id="${escapeHtml(s.sensor_id)}">
                    Configure
                  </button>
                </div>
              </td>
            </tr>
          `;
        })
        .join("");

      tbody.querySelectorAll(".btn-toggle-sensor").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const sid = btn.dataset.id;
          const isEnabled = btn.dataset.enabled === "true";
          await api(`/api/sensors/${encodeURIComponent(sid)}/${isEnabled ? "disable" : "enable"}`, {
            method: "POST",
          });
          showToast(`${isEnabled ? "Disabled" : "Enabled"} ${sid}`);
          loadSensorsTable();
        });
      });

      tbody.querySelectorAll(".btn-calibrate-sensor").forEach((btn) => {
        btn.addEventListener("click", () => openCalibrateModal(btn.dataset.id));
      });

      tbody.querySelectorAll(".btn-edit-sensor").forEach((btn) => {
        btn.addEventListener("click", () => openEditSensorModal(btn.dataset.id));
      });
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function openEditSensorModal(sensorId) {
    const sensor = (window.__sensorsCache || []).find((s) => s.sensor_id === sensorId);
    if (!sensor) return;
    document.getElementById("editSensorId").value = sensor.sensor_id;
    document.getElementById("editSensorName").value = sensor.name;
    document.getElementById("editSensorInterface").value = sensor.interface || "GPIO";
    document.getElementById("editSensorPin").value = (sensor.pin_config && sensor.pin_config.pin) || "";
    document.getElementById("editSensorUnit").value = sensor.unit;
    document.getElementById("editSensorThresholds").value = JSON.stringify(sensor.thresholds || {}, null, 2);
    document.getElementById("editSensorCalibration").value = JSON.stringify(sensor.calibration || {}, null, 2);

    const devSelect = document.getElementById("editSensorDevice");
    devSelect.innerHTML = (window.__devicesCache || [])
      .map(
        (d) =>
          `<option value="${escapeHtml(d.device_id)}" ${d.device_id === sensor.device_id ? "selected" : ""}>${escapeHtml(d.device_id)} - ${escapeHtml(d.name)}</option>`
      )
      .join("");

    bootstrap.Modal.getOrCreateInstance(document.getElementById("editSensorModal")).show();
  }

  let activeCalRaw = null;

  function updateCalibrationPreview() {
    const box = document.getElementById("calPreviewBox");
    if (!box) return;
    const dryStr = document.getElementById("calRawDry").value.trim();
    const wetStr = document.getElementById("calRawWet").value.trim();
    if (!dryStr || !wetStr) {
      box.className = "alert alert-secondary mb-0";
      box.textContent = "Enter both dry and wet reference values to preview moisture conversion.";
      return;
    }
    const dry = Number(dryStr);
    const wet = Number(wetStr);
    if (!Number.isFinite(dry) || !Number.isFinite(wet) || dry === wet) {
      box.className = "alert alert-danger mb-0";
      box.textContent = "Dry and wet reference values must be distinct numbers (cannot be equal).";
      return;
    }
    if (activeCalRaw === null || activeCalRaw === undefined) {
      box.className = "alert alert-info mb-0";
      box.textContent = `Valid calibration curve (dry=${dry}, wet=${wet}). Waiting for live raw ADC reading.`;
      return;
    }
    const pct = Math.max(0, Math.min(100, ((dry - activeCalRaw) / (dry - wet)) * 100));
    box.className = "alert alert-success mb-0";
    box.innerHTML = `With current raw ADC <strong>${escapeHtml(activeCalRaw)}</strong>, calibrated moisture = <strong>${pct.toFixed(1)}%</strong>.`;
  }

  function openCalibrateModal(sensorId) {
    const sensor = (window.__sensorsCache || []).find((s) => s.sensor_id === sensorId);
    if (!sensor) return;
    const cal = sensor.calibration || {};
    activeCalRaw = sensor.current_raw_value;

    document.getElementById("calSensorId").value = sensor.sensor_id;
    document.getElementById("calSensorTitle").textContent = `${sensor.name} (${sensor.sensor_id})`;
    document.getElementById("calSensorPin").textContent = (sensor.pin_config && sensor.pin_config.pin) || sensor.interface || "-";
    document.getElementById("calStatusBadge").innerHTML = statusBadge(sensor.is_calibrated ? "CONNECTED" : "NOT CONFIGURED").replace("CONNECTED", "CALIBRATED").replace("NOT CONFIGURED", "NOT CALIBRATED");
    document.getElementById("calCurrentRaw").textContent = activeCalRaw !== null && activeCalRaw !== undefined ? activeCalRaw : "--";
    document.getElementById("calRawDry").value = cal.raw_dry ?? "";
    document.getElementById("calRawWet").value = cal.raw_wet ?? "";
    updateCalibrationPreview();
    bootstrap.Modal.getOrCreateInstance(document.getElementById("calibrateSensorModal")).show();
  }

  async function saveCalibrationForm(e) {
    e.preventDefault();
    const sid = document.getElementById("calSensorId").value;
    const dryStr = document.getElementById("calRawDry").value.trim();
    const wetStr = document.getElementById("calRawWet").value.trim();
    const raw_dry = dryStr === "" ? null : Number(dryStr);
    const raw_wet = wetStr === "" ? null : Number(wetStr);

    try {
      await api(`/api/sensors/${encodeURIComponent(sid)}/config`, {
        method: "PUT",
        body: JSON.stringify({ calibration: { raw_dry, raw_wet } }),
      });
      bootstrap.Modal.getInstance(document.getElementById("calibrateSensorModal")).hide();
      showToast(raw_dry === null ? `Cleared calibration for ${sid}` : `Saved calibration for ${sid}`);
      loadSensorsTable();
    } catch (err) {
      showToast(`Calibration error: ${err.message}`, true);
    }
  }

  async function saveEditSensor(e) {
    e.preventDefault();
    const sid = document.getElementById("editSensorId").value;
    try {
      const thresholds = JSON.parse(document.getElementById("editSensorThresholds").value || "{}");
      const calibration = JSON.parse(document.getElementById("editSensorCalibration").value || "{}");
      await api(`/api/sensors/${encodeURIComponent(sid)}/config`, {
        method: "PUT",
        body: JSON.stringify({
          name: document.getElementById("editSensorName").value,
          device_id: document.getElementById("editSensorDevice").value,
          interface: document.getElementById("editSensorInterface").value,
          pin_config: { pin: document.getElementById("editSensorPin").value },
          unit: document.getElementById("editSensorUnit").value,
          thresholds,
          calibration,
        }),
      });
      bootstrap.Modal.getInstance(document.getElementById("editSensorModal")).hide();
      showToast(`Saved configuration for ${sid}`);
      loadSensorsTable();
    } catch (err) {
      showToast(`Configuration error: ${err.message}`, true);
    }
  }

  async function submitQuickRegisterSensor(e) {
    e.preventDefault();
    try {
      const payload = {
        sensor_id: document.getElementById("regSensorId").value.trim(),
        name: document.getElementById("regSensorName").value.trim(),
        category: document.getElementById("regSensorCategory").value,
        measurement_type: document.getElementById("regSensorMeasurement").value.trim(),
        unit: document.getElementById("regSensorUnit").value.trim(),
        device_id: document.getElementById("regSensorDevice").value,
        interface: document.getElementById("regSensorInterface").value,
        pin_config: { pin: document.getElementById("regSensorPin").value.trim() },
      };
      await api("/api/sensors/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      bootstrap.Modal.getInstance(document.getElementById("registerSensorModal")).hide();
      e.target.reset();
      showToast(`Registered sensor ${payload.sensor_id} (status: NOT CONFIGURED until data arrives).`);
      loadSensorsTable();
    } catch (err) {
      showToast(err.message, true);
    }
  }

  // =========================================================================
  // Future Expansion Catalogue & 9-Step Wizard
  // =========================================================================
  let catalogCache = [];

  async function loadFutureExpansion() {
    const container = document.getElementById("futureCatalogContainer");
    if (!container) return;
    try {
      const catFilter = document.getElementById("expansionCategoryFilter")?.value || "all";
      const [catRes, devRes] = await Promise.all([
        api(`/api/catalog?category=${encodeURIComponent(catFilter)}`),
        api("/api/devices"),
      ]);
      catalogCache = catRes.sensors || [];
      const categories = catRes.categories || {};
      window.__expansionDevices = devRes.devices || [];

      if (!catalogCache.length) {
        container.innerHTML = `<div class="agri-card text-muted">No catalog sensors found.</div>`;
        return;
      }

      // Group by category
      const grouped = {};
      catalogCache.forEach((item) => {
        grouped[item.category] = grouped[item.category] || [];
        grouped[item.category].push(item);
      });

      container.innerHTML = Object.entries(grouped)
        .map(([catKey, items]) => {
          const catMeta = categories[catKey] || { label: catKey, icon: "fa-microchip", description: "" };
          const cards = items
            .map(
              (item) => `
              <div class="col-md-6 col-xl-4">
                <div class="agri-card h-100 d-flex flex-column justify-content-between">
                  <div>
                    <div class="d-flex justify-content-between align-items-start gap-2 mb-2">
                      <h5 class="h6 fw-bold mb-0">${escapeHtml(item.name)}</h5>
                      ${statusBadge(item.integration_status)}
                    </div>
                    <div class="small text-muted mb-2">
                      <strong>Measures:</strong> ${escapeHtml(item.measurement_type)} (${escapeHtml(item.unit)}) &bull;
                      <strong>Role:</strong> ${escapeHtml(item.role)}
                    </div>
                    <p class="small mb-2">${escapeHtml(item.purpose)}</p>
                    <div class="small text-muted mb-2"><strong>Use case:</strong> ${escapeHtml(item.use_case)}</div>
                    ${
                      item.registered_sensor_ids && item.registered_sensor_ids.length
                        ? `<div class="small text-success mb-2">Registered IDs: <code>${escapeHtml(item.registered_sensor_ids.join(", "))}</code></div>`
                        : ""
                    }
                  </div>
                  <div class="d-flex gap-2 pt-2 border-top">
                    <button class="btn-agri-outline btn-sm flex-fill btn-catalog-detail" data-key="${escapeHtml(item.catalog_key)}">
                      <i class="fa-solid fa-circle-info me-1"></i>Details
                    </button>
                    <button class="btn-agri btn-sm flex-fill btn-open-wizard" data-key="${escapeHtml(item.catalog_key)}">
                      <i class="fa-solid fa-wand-magic-sparkles me-1"></i>Configure
                    </button>
                  </div>
                </div>
              </div>
            `
            )
            .join("");

          return `
            <div class="mb-4">
              <div class="d-flex align-items-center gap-2 mb-2">
                <i class="fa-solid ${escapeHtml(catMeta.icon)} text-success"></i>
                <h4 class="h5 fw-bold mb-0">${escapeHtml(catMeta.label)}</h4>
                <span class="badge bg-light text-dark border">${items.length}</span>
              </div>
              <p class="small text-muted mb-3">${escapeHtml(catMeta.description)}</p>
              <div class="row g-3">${cards}</div>
            </div>
          `;
        })
        .join("");

      container.querySelectorAll(".btn-catalog-detail").forEach((btn) => {
        btn.addEventListener("click", () => openCatalogDetailModal(btn.dataset.key));
      });
      container.querySelectorAll(".btn-open-wizard").forEach((btn) => {
        btn.addEventListener("click", () => openIntegrationWizard(btn.dataset.key));
      });

      populateWizardCatalogSelect();
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function openCatalogDetailModal(catalogKey) {
    const item = catalogCache.find((c) => c.catalog_key === catalogKey);
    if (!item) return;
    document.getElementById("catalogDetailTitle").textContent = item.name;
    document.getElementById("catalogDetailBody").innerHTML = `
      <div class="mb-2">${statusBadge(item.integration_status)} <span class="ms-2 small text-muted">${escapeHtml(item.category_label)}</span></div>
      <p>${escapeHtml(item.purpose)}</p>
      <ul class="small">
        <li><strong>Measurement & Unit:</strong> ${escapeHtml(item.measurement_type)} (${escapeHtml(item.unit)})</li>
        <li><strong>Supported Interfaces:</strong> ${escapeHtml((item.supported_interfaces || []).join(", "))}</li>
        <li><strong>Hardware Requirements:</strong> ${escapeHtml(item.hardware_requirements)}</li>
        <li><strong>Example Controller Integration:</strong> ${escapeHtml(item.esp32_integration)}</li>
        <li><strong>Dashboard Visualization Type:</strong> <code>${escapeHtml(item.widget_type)}</code></li>
      </ul>
      <div class="small fw-bold mb-1">Expected JSON Reading Payload:</div>
      <pre class="bg-light p-2 rounded border small mb-0">${escapeHtml(JSON.stringify(item.expected_data_format, null, 2))}</pre>
    `;
    bootstrap.Modal.getOrCreateInstance(document.getElementById("catalogDetailModal")).show();
  }

  function populateWizardCatalogSelect() {
    const sel = document.getElementById("wizCatalogKey");
    if (!sel) return;
    sel.innerHTML = catalogCache
      .map((c) => `<option value="${escapeHtml(c.catalog_key)}">${escapeHtml(c.name)} (${escapeHtml(c.category_label)})</option>`)
      .join("");

    const devSel = document.getElementById("wizDeviceId");
    if (devSel) {
      devSel.innerHTML = (window.__expansionDevices || [])
        .map((d) => `<option value="${escapeHtml(d.device_id)}">${escapeHtml(d.device_id)} — ${escapeHtml(d.name)}</option>`)
        .join("");
    }
  }

  function openIntegrationWizard(catalogKey) {
    populateWizardCatalogSelect();
    const sel = document.getElementById("wizCatalogKey");
    if (sel && catalogKey) {
      sel.value = catalogKey;
      applyWizardDefaults(catalogKey);
    }
    bootstrap.Modal.getOrCreateInstance(document.getElementById("integrationWizardModal")).show();
  }

  function applyWizardDefaults(catalogKey) {
    const item = catalogCache.find((c) => c.catalog_key === catalogKey);
    if (!item) return;
    document.getElementById("wizCategory").value = item.category;
    document.getElementById("wizSensorId").value = `${item.catalog_key}_02`;
    document.getElementById("wizSensorName").value = item.name;
    document.getElementById("wizInterface").value = item.default_interface;
    document.getElementById("wizPin").value = item.default_pin;
    document.getElementById("wizUnit").value = item.unit;
    document.getElementById("wizCalibration").value = JSON.stringify(item.calibration_defaults || {});
    document.getElementById("wizThresholds").value = JSON.stringify(item.default_thresholds || {});
    const simCheck = document.getElementById("wizEnableSim");
    if (simCheck) {
      simCheck.disabled = !item.simulation_supported;
      simCheck.checked = false;
    }
  }

  async function submitIntegrationWizard(e) {
    e.preventDefault();
    const catalogKey = document.getElementById("wizCatalogKey").value;
    const item = catalogCache.find((c) => c.catalog_key === catalogKey);
    try {
      const calibration = JSON.parse(document.getElementById("wizCalibration").value || "{}");
      const thresholds = JSON.parse(document.getElementById("wizThresholds").value || "{}");
      const enableSim = Boolean(document.getElementById("wizEnableSim")?.checked);

      const payload = {
        catalog_key: catalogKey,
        category: document.getElementById("wizCategory").value,
        sensor_id: document.getElementById("wizSensorId").value.trim(),
        name: document.getElementById("wizSensorName").value.trim(),
        measurement_type: item ? item.measurement_type : "custom",
        device_id: document.getElementById("wizDeviceId").value,
        interface: document.getElementById("wizInterface").value,
        pin_config: { pin: document.getElementById("wizPin").value.trim() },
        unit: document.getElementById("wizUnit").value.trim(),
        calibration,
        thresholds,
        enabled: document.getElementById("wizEnabled").checked,
        status: enableSim ? "SIMULATED" : "NOT CONFIGURED",
        data_source: enableSim ? "simulated" : "none",
      };
      if (enableSim && item && item.simulation_profile) {
        payload.simulation = { enabled: true, ...item.simulation_profile };
      }

      await api("/api/sensors/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });

      bootstrap.Modal.getInstance(document.getElementById("integrationWizardModal")).hide();
      showToast(
        enableSim
          ? `Sensor ${payload.sensor_id} registered in SIMULATED mode.`
          : `Sensor ${payload.sensor_id} saved (Pending physical controller connection — NOT CONFIGURED).`
      );
      loadFutureExpansion();
    } catch (err) {
      showToast(`Wizard error: ${err.message}`, true);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("sensorCatFilter")?.addEventListener("change", loadSensorsTable);
    document.getElementById("editSensorForm")?.addEventListener("submit", saveEditSensor);
    document.getElementById("registerSensorForm")?.addEventListener("submit", submitQuickRegisterSensor);
    document.getElementById("calibrateSensorForm")?.addEventListener("submit", saveCalibrationForm);
    document.getElementById("calRawDry")?.addEventListener("input", updateCalibrationPreview);
    document.getElementById("calRawWet")?.addEventListener("input", updateCalibrationPreview);
    document.getElementById("btnUseRawDry")?.addEventListener("click", () => {
      if (activeCalRaw === null || activeCalRaw === undefined) return showToast("No live raw ADC reading available yet.", true);
      document.getElementById("calRawDry").value = activeCalRaw;
      updateCalibrationPreview();
    });
    document.getElementById("btnUseRawWet")?.addEventListener("click", () => {
      if (activeCalRaw === null || activeCalRaw === undefined) return showToast("No live raw ADC reading available yet.", true);
      document.getElementById("calRawWet").value = activeCalRaw;
      updateCalibrationPreview();
    });
    document.getElementById("btnClearCalibration")?.addEventListener("click", async () => {
      const sid = document.getElementById("calSensorId").value;
      try {
        await api(`/api/sensors/${encodeURIComponent(sid)}/config`, {
          method: "PUT",
          body: JSON.stringify({ calibration: { raw_dry: null, raw_wet: null } }),
        });
        bootstrap.Modal.getInstance(document.getElementById("calibrateSensorModal")).hide();
        showToast(`Cleared calibration for ${sid}; sensor marked Not calibrated.`);
        loadSensorsTable();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    document.getElementById("btnOpenRegisterModal")?.addEventListener("click", () => {
      const devSel = document.getElementById("regSensorDevice");
      if (devSel && window.__devicesCache) {
        devSel.innerHTML = window.__devicesCache
          .map((d) => `<option value="${escapeHtml(d.device_id)}">${escapeHtml(d.device_id)} — ${escapeHtml(d.name)}</option>`)
          .join("");
      }
      bootstrap.Modal.getOrCreateInstance(document.getElementById("registerSensorModal")).show();
    });

    document.getElementById("expansionCategoryFilter")?.addEventListener("change", loadFutureExpansion);
    document.getElementById("wizCatalogKey")?.addEventListener("change", (e) => applyWizardDefaults(e.target.value));
    document.getElementById("integrationWizardForm")?.addEventListener("submit", submitIntegrationWizard);
    document.getElementById("btnLaunchWizardTop")?.addEventListener("click", () => openIntegrationWizard(catalogCache[0]?.catalog_key));

    loadSensorsTable();
    loadFutureExpansion();
  });
})();
