/* Shared client helpers for NAMAHA Smart Order Scanner */

window.NamahaApp = (() => {
  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(message, type = "info", timeoutMs = 3600) {
    let container = document.getElementById("toast-container");
    if (!container) {
      container = document.createElement("div");
      container.id = "toast-container";
      container.className = "toast-container";
      document.body.appendChild(container);
    }
    const el = document.createElement("div");
    el.className = `toast toast-${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.remove();
    }, timeoutMs);
  }

  async function apiFetch(url, options = {}) {
    const config = {
      credentials: "same-origin",
      cache: "no-store",
      ...options,
    };
    if (config.body && !(config.body instanceof FormData) && typeof config.body === "object") {
      config.headers = {
        "Content-Type": "application/json",
        ...(config.headers || {}),
      };
      config.body = JSON.stringify(config.body);
    }

    let response;
    try {
      response = await fetch(url, config);
    } catch (_err) {
      throw new Error("Network connection failed. Please check your internet and retry.");
    }

    const contentType = response.headers.get("content-type") || "";
    let data = null;
    if (contentType.includes("application/json")) {
      data = await response.json();
    }

    if (!response.ok) {
      const detail = data && data.detail;
      let message = `Request failed (${response.status})`;
      if (typeof detail === "string") {
        message = detail;
      } else if (Array.isArray(detail) && detail.length > 0) {
        message = detail
          .map((item) => {
            const loc = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : "field";
            return `${loc}: ${item.msg}`;
          })
          .join("; ");
      } else if (detail && detail.message) {
        message = detail.message;
      }
      const err = new Error(message);
      err.status = response.status;
      err.detail = detail;
      throw err;
    }

    return data;
  }

  function platformBadge(platform) {
    if (platform === "Flipkart") return '<span class="badge badge-flipkart">Flipkart</span>';
    if (platform === "Meesho") return '<span class="badge badge-meesho">Meesho</span>';
    return '<span class="badge badge-unknown">Unknown</span>';
  }

  function statusBadge(status) {
    if (status === "Verified") return '<span class="badge badge-verified">Verified</span>';
    return '<span class="badge badge-review">Needs Review</span>';
  }

  function formatDateTime(isoString) {
    if (!isoString) return "—";
    const dt = new Date(isoString);
    if (Number.isNaN(dt.getTime())) return isoString;
    return dt.toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function formatCurrency(val) {
    if (val === null || val === undefined || val === "") return "—";
    const num = Number(val);
    if (Number.isNaN(num)) return escapeHtml(val);
    return `₹${num.toFixed(2)}`;
  }

  async function logout() {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch (_e) {
      // ignore
    }
    window.location.href = "/login";
  }

  function downloadExcel(params = {}) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, val]) => {
      if (val !== undefined && val !== null && val !== "") {
        query.set(key, val);
      }
    });
    window.location.href = `/api/export/excel?${query.toString()}`;
  }

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    });
  }

  return {
    escapeHtml,
    showToast,
    apiFetch,
    platformBadge,
    statusBadge,
    formatDateTime,
    formatCurrency,
    logout,
    downloadExcel,
  };
})();
