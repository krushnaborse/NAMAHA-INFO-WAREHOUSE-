/* Dashboard KPIs, charts, and recent orders loader */

(() => {
  const { apiFetch, escapeHtml, platformBadge, statusBadge, formatDateTime, showToast } = window.NamahaApp;

  function renderTrendChart(dailyTrend) {
    const el = document.getElementById("trend-chart");
    if (!dailyTrend || !dailyTrend.length) {
      el.innerHTML = '<p class="text-muted">No scan activity yet.</p>';
      return;
    }
    const maxTotal = Math.max(1, ...dailyTrend.map((d) => d.total || 0));
    el.innerHTML = dailyTrend
      .map((d) => {
        const total = d.total || 0;
        const barPx = Math.max(6, Math.round((total / maxTotal) * 116));
        const fkPct = total ? (d.Flipkart / total) * 100 : 0;
        const msPct = total ? (d.Meesho / total) * 100 : 0;
        const unPct = total ? (d.Unknown / total) * 100 : 0;
        const shortDate = d.date.slice(5);
        return `
          <div class="bar-col" title="${escapeHtml(d.date)}: ${total} orders (Flipkart ${d.Flipkart}, Meesho ${d.Meesho})">
            <span class="bar-count">${total}</span>
            <div class="bar-stack" style="height:${barPx}px;">
              <div class="bar-seg-fk" style="height:${fkPct}%"></div>
              <div class="bar-seg-ms" style="height:${msPct}%"></div>
              <div class="bar-seg-un" style="height:${unPct}%"></div>
            </div>
            <span class="bar-label">${escapeHtml(shortDate)}</span>
          </div>
        `;
      })
      .join("");
  }

  function renderSplitBars(data) {
    const el = document.getElementById("split-bars");
    const total = Math.max(1, data.total_orders || 0);
    const items = [
      { label: "Flipkart Orders", count: data.flipkart_orders, color: "var(--flipkart)" },
      { label: "Meesho Orders", count: data.meesho_orders, color: "var(--meesho)" },
      { label: "Verified Orders", count: data.verified_orders, color: "var(--success)" },
      { label: "Needs Review", count: data.needs_review_orders, color: "var(--warning)" },
    ];

    el.innerHTML = items
      .map((item) => {
        const pct = data.total_orders ? Math.round((item.count / total) * 100) : 0;
        return `
          <div>
            <div class="flex-row justify-between" style="font-size:0.84rem;margin-bottom:4px;">
              <strong>${escapeHtml(item.label)}</strong>
              <span>${item.count} (${pct}%)</span>
            </div>
            <div class="progress-track">
              <div style="width:${pct}%;height:100%;background:${item.color};border-radius:999px;"></div>
            </div>
          </div>
        `;
      })
      .join("");
  }

  function renderRecentOrders(orders) {
    const el = document.getElementById("recent-orders-list");
    if (!orders || !orders.length) {
      el.innerHTML = `
        <div class="alert alert-info" style="margin-bottom:0;">
          No orders scanned yet. Tap <strong>Scan Order</strong> to scan your first Flipkart or Meesho parcel.
        </div>
      `;
      return;
    }

    el.innerHTML = orders
      .map(
        (o) => `
      <div class="order-card">
        <div class="order-card-top">
          <div class="flex-row">
            ${platformBadge(o.platform)}
            ${statusBadge(o.verification_status)}
          </div>
          <a href="/orders?highlight=${o.id}" class="btn btn-sm btn-outline">Details</a>
        </div>
        <div class="order-meta-grid">
          <div>Order ID: <strong>${escapeHtml(o.order_id || "—")}</strong></div>
          <div>AWB: <strong>${escapeHtml(o.awb_number || "—")}</strong></div>
          <div>Customer: <strong>${escapeHtml(o.customer_name || "—")}</strong></div>
          <div>Scanned: <strong>${escapeHtml(formatDateTime(o.scan_date))}</strong></div>
        </div>
      </div>
    `
      )
      .join("");
  }

  async function loadDashboard() {
    try {
      const data = await apiFetch("/api/reports/dashboard");
      document.getElementById("stat-total").textContent = data.total_orders;
      document.getElementById("stat-today").textContent = data.todays_orders;
      document.getElementById("stat-flipkart").textContent = data.flipkart_orders;
      document.getElementById("stat-meesho").textContent = data.meesho_orders;
      document.getElementById("stat-review").textContent = data.needs_review_orders;

      renderTrendChart(data.daily_trend);
      renderSplitBars(data);
      renderRecentOrders(data.recent_orders);
    } catch (err) {
      showToast(err.message || "Failed to load dashboard.", "error");
    }
  }

  loadDashboard();
})();
