/**
 * Shared frontend utilities for Smart Agriculture Advisor.
 */
window.AgriApp = (() => {
  async function api(url, options = {}) {
    const config = {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    };
    const res = await fetch(url, config);
    const contentType = res.headers.get("content-type") || "";
    const payload = contentType.includes("application/json")
      ? await res.json()
      : await res.text();
    if (!res.ok) {
      const msg =
        (payload && payload.error) ||
        (typeof payload === "string" && payload) ||
        `HTTP ${res.status}`;
      throw new Error(msg);
    }
    return payload;
  }

  function showToast(message, isError = false) {
    let container = document.getElementById("agriToastContainer");
    if (!container) {
      container = document.createElement("div");
      container.id = "agriToastContainer";
      container.className = "toast-container-custom";
      document.body.appendChild(container);
    }
    const toast = document.createElement("div");
    toast.className = `toast-item ${isError ? "error" : ""}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 3600);
  }

  function statusBadge(status) {
    const normalized = String(status || "NOT CONFIGURED").toUpperCase();
    const clsMap = {
      CONNECTED: "badge-connected",
      ONLINE: "badge-connected",
      SIMULATED: "badge-simulated",
      PLANNED: "badge-planned",
      "NOT CONFIGURED": "badge-not-configured",
      DISCONNECTED: "badge-disconnected",
      OFFLINE: "badge-disconnected",
      CRITICAL: "badge-critical",
      WARNING: "badge-warning",
      INFORMATION: "badge-information",
    };
    const cls = clsMap[normalized] || "badge-planned";
    return `<span class="status-badge ${cls}">${escapeHtml(normalized)}</span>`;
  }

  function sourcePill(source) {
    const s = String(source || "none").toLowerCase();
    const label = s === "none" ? "NO DATA" : s.toUpperCase();
    return `<span class="source-pill ${escapeHtml(s)}">${escapeHtml(label)}</span>`;
  }

  function formatTime(iso) {
    if (!iso) return "Never";
    try {
      const d = new Date(iso);
      return d.toLocaleString();
    } catch {
      return iso;
    }
  }

  function escapeHtml(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  async function refreshTopbarStatus() {
    try {
      const sim = await api("/api/simulator/status");
      const badge = document.getElementById("topbarSimBadge");
      if (badge) {
        badge.innerHTML = sim.running
          ? `<span class="status-badge badge-simulated"><i class="fa-solid fa-wave-square"></i> Simulation Running (${sim.interval_seconds}s)</span>`
          : `<span class="status-badge badge-planned"><i class="fa-solid fa-pause"></i> Simulation Paused</span>`;
      }
    } catch {
      // Ignore transient errors in topbar status check
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    const sidebar = document.getElementById("appSidebar");
    if (toggleBtn && sidebar) {
      toggleBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
    }
    refreshTopbarStatus();
  });

  return {
    api,
    showToast,
    statusBadge,
    sourcePill,
    formatTime,
    escapeHtml,
    refreshTopbarStatus,
  };
})();
