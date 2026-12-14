/**
 * AI Crop Recommendation controller.
 */
(() => {
  const { api, showToast, sourcePill, formatTime, escapeHtml } = window.AgriApp;
  let currentSources = {
    N: "manual",
    P: "manual",
    K: "manual",
    temperature: "manual",
    humidity: "manual",
    ph: "manual",
    rainfall: "manual",
  };

  async function prefillFromSensors() {
    try {
      const data = await api("/api/crop-recommendation/prefill");
      const fields = data.fields || {};

      Object.entries(fields).forEach(([key, info]) => {
        const input = document.getElementById(`crop_${key}`);
        const badge = document.getElementById(`src_${key}`);
        const note = document.getElementById(`note_${key}`);
        if (input && info.value !== null && info.value !== undefined) {
          input.value = info.value;
          currentSources[key] = info.source;
        } else {
          currentSources[key] = "manual";
        }
        if (badge) badge.innerHTML = sourcePill(info.source === "manual_required" ? "manual" : info.source);
        if (note) note.textContent = info.note || "";
      });

      const soilEl = document.getElementById("soilContextNotice");
      const sm = data.soil_moisture_context;
      if (soilEl && sm) {
        soilEl.innerHTML = sm.limited_info
          ? `<div class="alert alert-warning py-2 px-3 mb-0"><i class="fa-solid fa-triangle-exclamation me-1"></i><strong>Soil Moisture:</strong> ${escapeHtml(sm.note)}</div>`
          : `<div class="alert alert-success py-2 px-3 mb-0"><i class="fa-solid fa-seedling me-1"></i><strong>Soil Moisture:</strong> ${escapeHtml(sm.note)}</div>`;
      }

      const locInput = document.getElementById("crop_location");
      if (locInput && !locInput.value && data.location) {
        locInput.value = data.location;
      }

      const rainEl = document.getElementById("rainContextNotice");
      if (rainEl && data.rain_context) {
        rainEl.innerHTML = `
          <i class="fa-solid fa-cloud-rain me-1"></i>
          FC-37 Rain Status (${escapeHtml(data.rain_context.source.toUpperCase())}):
          <strong>${data.rain_context.detected ? "Wetness / Rain Detected" : "Dry"}</strong>.
          ${escapeHtml(data.rain_context.note)}
        `;
      }
      showToast("Prefilled available environmental readings from active sensors.");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function submitPrediction(e) {
    e.preventDefault();
    try {
      const payload = {
        N: Number(document.getElementById("crop_N").value),
        P: Number(document.getElementById("crop_P").value),
        K: Number(document.getElementById("crop_K").value),
        temperature: Number(document.getElementById("crop_temperature").value),
        humidity: Number(document.getElementById("crop_humidity").value),
        ph: Number(document.getElementById("crop_ph").value),
        rainfall: Number(document.getElementById("crop_rainfall").value),
        soil_type: document.getElementById("crop_soil_type")?.value || "",
        season: document.getElementById("crop_season")?.value || "",
        location: document.getElementById("crop_location")?.value.trim() || "",
        data_sources: currentSources,
      };
      const res = await api("/api/crop-recommendation", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      renderResult(res);
      loadRecommendationHistory();
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function renderResult(res) {
    const box = document.getElementById("cropResultContainer");
    if (!box) return;
    const meta = res.model_metadata || {};
    const smStatus = res.soil_moisture_status || {};
    const env = res.environmental_conditions || {};
    const moistureSummary = smStatus.calibrated && smStatus.value_pct !== null && smStatus.value_pct !== undefined
      ? `${smStatus.value_pct}% (Calibrated)`
      : `Not calibrated${smStatus.raw_value !== null && smStatus.raw_value !== undefined ? ` (Raw ADC: ${smStatus.raw_value})` : ""}`;

    box.innerHTML = `
      <div class="p-3 rounded-3 mb-3" style="background: var(--emerald-50); border: 1px solid #a7f3d0;">
        <div class="small text-uppercase fw-bold text-success">Recommended Crop</div>
        <div class="display-6 fw-bold text-capitalize" style="color: var(--forest-900);">${escapeHtml(res.recommended_crop)}</div>
        <div class="mt-1">Suitability Score (Model Confidence): <strong>${res.confidence}%</strong></div>
        <div class="progress mt-2" style="height: 10px;">
          <div class="progress-bar bg-success" style="width: ${res.confidence}%"></div>
        </div>
      </div>

      ${smStatus.limited_info ? `
        <div class="alert alert-warning small mb-3">
          <i class="fa-solid fa-triangle-exclamation me-1"></i>
          <strong>Limited Soil-Moisture Information:</strong> ${escapeHtml(smStatus.note)}
        </div>
      ` : ""}

      <h6 class="fw-bold">Top Alternative Crops</h6>
      <div class="d-flex gap-2 flex-wrap mb-3">
        ${(res.alternatives || [])
          .map(
            (alt) =>
              `<span class="badge bg-light text-dark border px-3 py-2 text-capitalize">${escapeHtml(alt.crop)} (${alt.confidence}%)</span>`
          )
          .join("")}
      </div>

      <h6 class="fw-bold">Important Environmental Conditions</h6>
      <div class="row g-2 small mb-3">
        <div class="col-6"><div class="p-2 border rounded bg-light"><strong>Temperature:</strong> ${escapeHtml(env.temperature_c)} &deg;C</div></div>
        <div class="col-6"><div class="p-2 border rounded bg-light"><strong>Humidity:</strong> ${escapeHtml(env.humidity_pct)}%</div></div>
        <div class="col-6"><div class="p-2 border rounded bg-light"><strong>Soil Moisture:</strong> ${escapeHtml(moistureSummary)}</div></div>
        <div class="col-6"><div class="p-2 border rounded bg-light"><strong>Rain Detection:</strong> ${env.rain_detected === true ? "Wet / Rain" : env.rain_detected === false ? "Dry" : "Unavailable"}</div></div>
        <div class="col-6"><div class="p-2 border rounded bg-light"><strong>Soil pH / Rainfall:</strong> ${escapeHtml(env.soil_ph)} / ${escapeHtml(env.rainfall_mm)} mm</div></div>
        <div class="col-6"><div class="p-2 border rounded bg-light"><strong>Context:</strong> ${escapeHtml([env.soil_type, env.season, env.location].filter(Boolean).join(" | ") || "Standard")}</div></div>
      </div>

      <h6 class="fw-bold">Explanation of Recommendation</h6>
      <ul class="small mb-3">
        ${(res.suitability_explanation || []).map((line) => `<li>${escapeHtml(line)}</li>`).join("")}
      </ul>

      <h6 class="fw-bold">Practical Agricultural Suggestions</h6>
      <ul class="small mb-3">
        ${(res.agricultural_suggestions || []).map((line) => `<li>${escapeHtml(line)}</li>`).join("")}
      </ul>

      <div class="alert alert-warning small mb-2">
        <i class="fa-solid fa-triangle-exclamation me-1"></i>
        <strong>Model & Agronomic Limitations:</strong> ${escapeHtml(res.disclaimer)}
      </div>
      <div class="small text-muted">
        Algorithm: ${escapeHtml(meta.algorithm || "RandomForestClassifier")} &bull;
        Dataset: ${escapeHtml(meta.dataset_type || "unknown")} &bull;
        Validation Accuracy: ${meta.validation_accuracy ? (meta.validation_accuracy * 100).toFixed(1) + "%" : "N/A"}
      </div>
    `;
  }

  async function loadRecommendationHistory() {
    const tbody = document.getElementById("cropHistoryBody");
    if (!tbody) return;
    try {
      const data = await api("/api/crop-recommendation/history?limit=10");
      const rows = data.recommendations || [];
      if (!rows.length) {
        tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted">No predictions run yet.</td></tr>`;
        return;
      }
      tbody.innerHTML = rows
        .map(
          (r) => `
          <tr>
            <td class="small">${escapeHtml(formatTime(r.timestamp))}</td>
            <td class="fw-bold text-capitalize">${escapeHtml(r.predicted_crop)}</td>
            <td>${r.confidence}%</td>
            <td class="small">N:${r.input_data.N}, P:${r.input_data.P}, K:${r.input_data.K}, pH:${r.input_data.ph}, Rain:${r.input_data.rainfall}mm</td>
            <td class="small">${Object.entries(r.data_sources || {}).map(([k, v]) => `${k}:${v}`).join(", ")}</td>
          </tr>
        `
        )
        .join("");
    } catch {
      // ignore
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"].forEach((col) => {
      document.getElementById(`crop_${col}`)?.addEventListener("input", () => {
        currentSources[col] = "manual";
        const badge = document.getElementById(`src_${col}`);
        if (badge) badge.innerHTML = sourcePill("manual");
      });
    });

    document.getElementById("btnPrefillSensors")?.addEventListener("click", prefillFromSensors);
    document.getElementById("cropPredictForm")?.addEventListener("submit", submitPrediction);
    prefillFromSensors();
    loadRecommendationHistory();
  });
})();
