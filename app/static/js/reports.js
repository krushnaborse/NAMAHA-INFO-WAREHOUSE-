/* Reports page date filtering, daily/monthly tables, and Excel downloads */

(() => {
  const { apiFetch, escapeHtml, showToast, downloadExcel } = window.NamahaApp;

  const startInput = document.getElementById("rep-start-date");
  const endInput = document.getElementById("rep-end-date");

  function renderBreakdownTable(containerId, rows, keyCol, keyLabel) {
    const el = document.getElementById(containerId);
    if (!rows || !rows.length) {
      el.innerHTML = '<p class="text-muted">No orders recorded in this date range.</p>';
      return;
    }

    el.innerHTML = `
      <table style="width:100%;border-collapse:collapse;font-size:0.86rem;">
        <thead>
          <tr style="border-bottom:2px solid var(--border);text-align:left;color:var(--navy);">
            <th style="padding:8px 6px;">${escapeHtml(keyLabel)}</th>
            <th style="padding:8px 6px;">Flipkart</th>
            <th style="padding:8px 6px;">Meesho</th>
            <th style="padding:8px 6px;">Review</th>
            <th style="padding:8px 6px;">Total</th>
          </tr>
        </thead>
        <tbody>
          ${rows
            .map(
              (r) => `
            <tr style="border-bottom:1px solid var(--border);">
              <td style="padding:8px 6px;font-weight:600;">${escapeHtml(r[keyCol])}</td>
              <td style="padding:8px 6px;">${r.Flipkart}</td>
              <td style="padding:8px 6px;">${r.Meesho}</td>
              <td style="padding:8px 6px;color:var(--warning);font-weight:600;">${r.needs_review}</td>
              <td style="padding:8px 6px;font-weight:700;color:var(--navy);">${r.total}</td>
            </tr>
          `
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  async function loadReport() {
    const qs = new URLSearchParams();
    if (startInput.value) qs.set("start_date", startInput.value);
    if (endInput.value) qs.set("end_date", endInput.value);

    try {
      const data = await apiFetch(`/api/reports/summary?${qs.toString()}`);
      if (!startInput.value) startInput.value = data.start_date;
      if (!endInput.value) endInput.value = data.end_date;

      document.getElementById("rep-total").textContent = data.total_orders;
      document.getElementById("rep-flipkart").textContent = data.flipkart_orders;
      document.getElementById("rep-meesho").textContent = data.meesho_orders;
      document.getElementById("rep-verified").textContent = data.verified_orders;
      document.getElementById("rep-review").textContent = data.needs_review_orders;

      renderBreakdownTable("daily-table-wrap", [...data.daily_counts].reverse(), "date", "Date");
      renderBreakdownTable("monthly-table-wrap", [...data.monthly_counts].reverse(), "month", "Month");
    } catch (err) {
      showToast(err.message || "Failed to load report.", "error");
    }
  }

  document.getElementById("reports-filter-form").addEventListener("submit", (e) => {
    e.preventDefault();
    loadReport();
  });

  document.getElementById("btn-report-excel").addEventListener("click", () => {
    downloadExcel({
      scope: "range",
      start_date: startInput.value,
      end_date: endInput.value,
    });
  });

  loadReport();
})();
