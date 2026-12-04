/* Orders search, filters, view/edit modal, delete confirmation, and Excel export */

(() => {
  const { apiFetch, escapeHtml, platformBadge, statusBadge, formatDateTime, formatCurrency, showToast, downloadExcel } =
    window.NamahaApp;

  let currentPage = 1;
  const pageSize = 20;
  let totalOrders = 0;
  let pendingDeleteId = null;

  const urlParams = new URLSearchParams(window.location.search);
  const highlightId = urlParams.get("highlight") ? Number(urlParams.get("highlight")) : null;
  if (urlParams.get("status")) {
    document.getElementById("filter-status").value = urlParams.get("status");
  }

  function getFilters() {
    return {
      search: document.getElementById("filter-search").value.trim(),
      platform: document.getElementById("filter-platform").value,
      verification_status: document.getElementById("filter-status").value,
      start_date: document.getElementById("filter-start-date").value,
      end_date: document.getElementById("filter-end-date").value,
    };
  }

  async function loadOrders() {
    const f = getFilters();
    const qs = new URLSearchParams({
      page: String(currentPage),
      page_size: String(pageSize),
    });
    if (f.search) qs.set("search", f.search);
    if (f.platform !== "all") qs.set("platform", f.platform);
    if (f.verification_status !== "all") qs.set("verification_status", f.verification_status);
    if (f.start_date) qs.set("start_date", f.start_date);
    if (f.end_date) qs.set("end_date", f.end_date);

    try {
      const data = await apiFetch(`/api/orders?${qs.toString()}`);
      totalOrders = data.total;
      renderOrders(data.items);
      updatePagination();

      if (highlightId) {
        const found = data.items.find((o) => o.id === highlightId);
        if (found) openOrderModal(found.id);
      }
    } catch (err) {
      showToast(err.message || "Failed to load orders.", "error");
    }
  }

  function updatePagination() {
    const totalPages = Math.max(1, Math.ceil(totalOrders / pageSize));
    document.getElementById("orders-count-label").textContent = `Showing ${totalOrders} matching order(s)`;
    document.getElementById("page-indicator").textContent = `Page ${currentPage} of ${totalPages}`;
    document.getElementById("btn-prev-page").disabled = currentPage <= 1;
    document.getElementById("btn-next-page").disabled = currentPage >= totalPages;
  }

  function renderOrders(items) {
    const listEl = document.getElementById("orders-list");
    if (!items.length) {
      listEl.innerHTML = `
        <div class="alert alert-info">
          No orders match your current filters. Try clearing filters or scan a new order.
        </div>
      `;
      return;
    }

    listEl.innerHTML = items
      .map(
        (o) => `
      <div class="order-card" data-order-id="${o.id}">
        <div class="order-card-top">
          <div class="flex-row">
            <strong>#${o.id}</strong>
            ${platformBadge(o.platform)}
            ${statusBadge(o.verification_status)}
          </div>
          <div class="flex-row">
            <button type="button" class="btn btn-sm btn-outline" onclick="window.openOrderModal(${o.id})">View / Edit</button>
            <button type="button" class="btn btn-sm btn-outline" style="color:var(--danger);border-color:#fecaca;" onclick="window.askDeleteOrder(${o.id})">Delete</button>
          </div>
        </div>
        <div class="order-meta-grid">
          <div>Order ID: <strong>${escapeHtml(o.order_id || "—")}</strong></div>
          <div>AWB: <strong>${escapeHtml(o.awb_number || "—")}</strong></div>
          <div>Customer: <strong>${escapeHtml(o.customer_name || "—")}</strong></div>
          <div>Phone: <strong>${escapeHtml(o.customer_phone || "—")}</strong></div>
          <div>Product: <strong>${escapeHtml(o.product_name || "—")}</strong></div>
          <div>SKU / Qty: <strong>${escapeHtml(o.sku || "—")} (${o.quantity ?? "—"})</strong></div>
          <div>Price: <strong>${formatCurrency(o.selling_price)}</strong></div>
          <div>Scan Date: <strong>${escapeHtml(formatDateTime(o.scan_date))}</strong></div>
        </div>
      </div>
    `
      )
      .join("");
  }

  window.openOrderModal = async (id) => {
    document.getElementById("modal-duplicate-err").classList.add("hidden");
    try {
      const o = await apiFetch(`/api/orders/${id}`);
      document.getElementById("modal-title").textContent = `Order #${o.id} — ${o.platform}`;
      document.getElementById("edit-id").value = o.id;
      document.getElementById("edit-platform").value = o.platform;
      document.getElementById("edit-order-id").value = o.order_id || "";
      document.getElementById("edit-awb").value = o.awb_number || "";
      document.getElementById("edit-customer-name").value = o.customer_name || "";
      document.getElementById("edit-customer-phone").value = o.customer_phone || "";
      document.getElementById("edit-sku").value = o.sku || "";
      document.getElementById("edit-product-name").value = o.product_name || "";
      document.getElementById("edit-quantity").value = o.quantity ?? "";
      document.getElementById("edit-price").value = o.selling_price ?? "";
      document.getElementById("edit-address").value = o.customer_address || "";
      document.getElementById("edit-barcode").value = o.barcode_data || "";
      document.getElementById("edit-scan-date").value = formatDateTime(o.scan_date);
      document.getElementById("edit-ocr-raw").value = o.ocr_raw_text || "";
      document.getElementById("edit-confirm-verified").checked = o.verification_status === "Verified";

      document.getElementById("order-modal").classList.add("open");
    } catch (err) {
      showToast(err.message || "Failed to load order details.", "error");
    }
  };

  window.closeOrderModal = () => {
    document.getElementById("order-modal").classList.remove("open");
  };

  window.askDeleteOrder = (id) => {
    pendingDeleteId = id;
    document.getElementById("delete-confirm-text").textContent = `Are you sure you want to delete Order #${id}? This action cannot be undone.`;
    document.getElementById("delete-confirm-modal").classList.add("open");
  };

  window.closeDeleteModal = () => {
    pendingDeleteId = null;
    document.getElementById("delete-confirm-modal").classList.remove("open");
  };

  document.getElementById("btn-modal-delete").addEventListener("click", () => {
    const id = Number(document.getElementById("edit-id").value);
    window.closeOrderModal();
    window.askDeleteOrder(id);
  });

  document.getElementById("btn-confirm-delete").addEventListener("click", async () => {
    if (!pendingDeleteId) return;
    try {
      await apiFetch(`/api/orders/${pendingDeleteId}`, { method: "DELETE" });
      showToast(`Order #${pendingDeleteId} deleted.`, "success");
      window.closeDeleteModal();
      loadOrders();
    } catch (err) {
      showToast(err.message || "Failed to delete order.", "error");
    }
  });

  document.getElementById("edit-order-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = Number(document.getElementById("edit-id").value);
    const errBox = document.getElementById("modal-duplicate-err");
    errBox.classList.add("hidden");

    const qtyRaw = document.getElementById("edit-quantity").value;
    const priceRaw = document.getElementById("edit-price").value;

    const payload = {
      platform: document.getElementById("edit-platform").value,
      order_id: document.getElementById("edit-order-id").value.trim() || null,
      awb_number: document.getElementById("edit-awb").value.trim() || null,
      customer_name: document.getElementById("edit-customer-name").value.trim() || null,
      customer_phone: document.getElementById("edit-customer-phone").value.trim() || null,
      customer_address: document.getElementById("edit-address").value.trim() || null,
      product_name: document.getElementById("edit-product-name").value.trim() || null,
      sku: document.getElementById("edit-sku").value.trim() || null,
      quantity: qtyRaw ? parseInt(qtyRaw, 10) : null,
      selling_price: priceRaw ? parseFloat(priceRaw) : null,
      confirm_verified: document.getElementById("edit-confirm-verified").checked,
    };

    try {
      const updated = await apiFetch(`/api/orders/${id}`, {
        method: "PUT",
        body: payload,
      });
      showToast(`Order #${updated.id} updated (${updated.verification_status}).`, "success");
      window.closeOrderModal();
      loadOrders();
    } catch (err) {
      if (err.status === 409) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      } else {
        showToast(err.message || "Failed to update order.", "error");
      }
    }
  });

  document.getElementById("orders-filter-form").addEventListener("submit", (e) => {
    e.preventDefault();
    currentPage = 1;
    loadOrders();
  });

  document.getElementById("btn-reset-filters").addEventListener("click", () => {
    document.getElementById("filter-search").value = "";
    document.getElementById("filter-platform").value = "all";
    document.getElementById("filter-status").value = "all";
    document.getElementById("filter-start-date").value = "";
    document.getElementById("filter-end-date").value = "";
    currentPage = 1;
    loadOrders();
  });

  document.getElementById("btn-prev-page").addEventListener("click", () => {
    if (currentPage > 1) {
      currentPage -= 1;
      loadOrders();
    }
  });

  document.getElementById("btn-next-page").addEventListener("click", () => {
    currentPage += 1;
    loadOrders();
  });

  document.getElementById("btn-export-filtered").addEventListener("click", () => {
    const f = getFilters();
    const hasDates = Boolean(f.start_date || f.end_date);
    downloadExcel({
      scope: hasDates ? "range" : "all",
      platform: f.platform === "Unknown" ? "all" : f.platform,
      verification_status: f.verification_status,
      start_date: f.start_date,
      end_date: f.end_date,
      search: f.search,
    });
  });

  loadOrders();
})();
