/* Live ZXing Barcode Scanner + Tesseract.js Label OCR + Order Preview Workflow */

(() => {
  const { apiFetch, escapeHtml, showToast } = window.NamahaApp;

  const videoEl = document.getElementById("scanner-video");
  const placeholderEl = document.getElementById("camera-placeholder");
  const camErrBox = document.getElementById("camera-error-box");

  const btnStartCam = document.getElementById("btn-start-camera");
  const btnStopCam = document.getElementById("btn-stop-camera");
  const btnSwitchCam = document.getElementById("btn-switch-camera");
  const btnTorch = document.getElementById("btn-torch");
  const btnCaptureOcr = document.getElementById("btn-capture-for-ocr");

  const barcodeStatusBadge = document.getElementById("barcode-status-badge");
  const barcodeDetectedBox = document.getElementById("barcode-detected-box");
  const detectedValueEl = document.getElementById("detected-barcode-value");
  const detectedFormatEl = document.getElementById("detected-barcode-format");
  const manualBarcodeInput = document.getElementById("manual-barcode-input");
  const btnApplyManualBarcode = document.getElementById("btn-apply-manual-barcode");

  const labelImageInput = document.getElementById("label-image-input");
  const ocrWarningBox = document.getElementById("ocr-warning-box");
  const ocrStatusBadge = document.getElementById("ocr-status-badge");
  const ocrPreviewWrap = document.getElementById("ocr-preview-wrap");
  const ocrImgPreview = document.getElementById("ocr-image-preview");
  const ocrProgressWrap = document.getElementById("ocr-progress-wrap");
  const ocrProgressLabel = document.getElementById("ocr-progress-label");
  const ocrProgressPct = document.getElementById("ocr-progress-pct");
  const ocrProgressFill = document.getElementById("ocr-progress-fill");
  const ocrRawTextarea = document.getElementById("ocr-raw-text");
  const btnRunParseOnly = document.getElementById("btn-run-parse-only");

  const stepPreview = document.getElementById("step-preview");
  const previewForm = document.getElementById("order-preview-form");
  const previewStatusPill = document.getElementById("preview-status-pill");
  const syntheticNoticeBanner = document.getElementById("synthetic-notice-banner");
  const reviewReasonsBanner = document.getElementById("review-reasons-banner");
  const duplicateWarningBanner = document.getElementById("duplicate-warning-banner");

  let codeReader = null;
  let activeStream = null;
  let videoDevices = [];
  let currentDeviceIndex = 0;
  let torchEnabled = false;
  let currentBarcodeData = "";
  let isSyntheticCurrent = false;

  function playSuccessBeep() {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = 880;
      gain.gain.value = 0.08;
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      setTimeout(() => {
        osc.stop();
        ctx.close();
      }, 130);
    } catch (_e) {
      // ignore audio context restrictions
    }
    if (navigator.vibrate) {
      navigator.vibrate(90);
    }
  }

  function showCameraError(message) {
    camErrBox.innerHTML = `${escapeHtml(message)} You can still enter the barcode manually or upload a shipping label photo below.`;
    camErrBox.classList.remove("hidden");
  }

  function clearCameraError() {
    camErrBox.classList.add("hidden");
    camErrBox.innerHTML = "";
  }

  function stopCamera() {
    if (codeReader && typeof codeReader.reset === "function") {
      try {
        codeReader.reset();
      } catch (_e) {}
    }
    if (activeStream) {
      activeStream.getTracks().forEach((t) => t.stop());
      activeStream = null;
    }
    videoEl.srcObject = null;
    torchEnabled = false;
    btnTorch.textContent = "Flashlight: Off";
    btnStopCam.classList.add("hidden");
    btnSwitchCam.classList.add("hidden");
    btnTorch.classList.add("hidden");
    btnCaptureOcr.classList.add("hidden");
    placeholderEl.classList.remove("hidden");
  }

  function buildZXingReader() {
    if (!window.ZXing) return null;
    const hints = new Map();
    if (window.ZXing.BarcodeFormat && window.ZXing.DecodeHintType) {
      const formats = [
        window.ZXing.BarcodeFormat.CODE_128,
        window.ZXing.BarcodeFormat.CODE_39,
        window.ZXing.BarcodeFormat.EAN_13,
        window.ZXing.BarcodeFormat.EAN_8,
        window.ZXing.BarcodeFormat.QR_CODE,
        window.ZXing.BarcodeFormat.UPC_A,
        window.ZXing.BarcodeFormat.ITF,
      ].filter(Boolean);
      hints.set(window.ZXing.DecodeHintType.POSSIBLE_FORMATS, formats);
      hints.set(window.ZXing.DecodeHintType.TRY_HARDER, true);
    }
    return new window.ZXing.BrowserMultiFormatReader(hints);
  }

  function handleBarcodeDetected(rawText, formatLabel = "BARCODE") {
    const cleaned = (rawText || "").trim();
    if (!cleaned || cleaned.length < 3) {
      showToast("Invalid or empty barcode detected. Please scan again.", "warning");
      return;
    }
    if (cleaned === currentBarcodeData) return;

    currentBarcodeData = cleaned;
    manualBarcodeInput.value = cleaned;
    detectedValueEl.textContent = cleaned;
    detectedFormatEl.textContent = formatLabel;
    barcodeDetectedBox.classList.remove("hidden");
    barcodeStatusBadge.className = "badge badge-verified";
    barcodeStatusBadge.textContent = "Detected";

    playSuccessBeep();
    showToast("Barcode detected! Now capture the shipping label for OCR or click Parse.", "success");

    // Pre-populate preview barcode field
    document.getElementById("prev-barcode-data").value = cleaned;
    checkDuplicatesLive();
  }

  async function startCamera(deviceId = null) {
    clearCameraError();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showCameraError("Camera API is unavailable in this browser or requires HTTPS on mobile.");
      return;
    }

    stopCamera();

    try {
      const constraints = {
        video: deviceId
          ? { deviceId: { exact: deviceId }, width: { ideal: 1280 }, height: { ideal: 720 } }
          : { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      };
      activeStream = await navigator.mediaDevices.getUserMedia(constraints);
      videoEl.srcObject = activeStream;
      await videoEl.play();
      placeholderEl.classList.add("hidden");

      btnStopCam.classList.remove("hidden");
      btnCaptureOcr.classList.remove("hidden");

      // Enumerate available video inputs after permission granted
      const devices = await navigator.mediaDevices.enumerateDevices();
      videoDevices = devices.filter((d) => d.kind === "videoinput");
      if (videoDevices.length > 1) {
        btnSwitchCam.classList.remove("hidden");
      }

      // Check torch capability
      const [track] = activeStream.getVideoTracks();
      if (track && typeof track.getCapabilities === "function") {
        const caps = track.getCapabilities();
        if (caps && caps.torch) {
          btnTorch.classList.remove("hidden");
        }
      }

      // Start ZXing continuous decode
      if (!window.ZXing) {
        showCameraError("Barcode scanner library failed to load. Check internet connection or use manual barcode entry.");
        return;
      }

      codeReader = buildZXingReader();
      const selectedId = deviceId || (track && track.getSettings().deviceId) || null;
      codeReader.decodeFromVideoElementContinuously(videoEl, (result, err) => {
        if (result) {
          const fmt = result.getBarcodeFormat ? String(result.getBarcodeFormat()) : "Detected";
          handleBarcodeDetected(result.getText(), fmt);
        } else if (err && window.ZXing && !(err instanceof window.ZXing.NotFoundException)) {
          // Ignore normal frame-by-frame NotFoundException
        }
      });
      if (selectedId && videoDevices.length) {
        const foundIdx = videoDevices.findIndex((d) => d.deviceId === selectedId);
        if (foundIdx >= 0) currentDeviceIndex = foundIdx;
      }
    } catch (err) {
      stopCamera();
      if (err.name === "NotAllowedError" || err.name === "PermissionDeniedError") {
        showCameraError("Camera permission was denied. Please enable camera access in your browser site settings.");
      } else if (err.name === "NotFoundError" || err.name === "DevicesNotFoundError") {
        showCameraError("No camera device was found on this device.");
      } else {
        showCameraError(`Unable to open camera (${err.message || err.name}).`);
      }
    }
  }

  btnStartCam.addEventListener("click", () => startCamera());
  btnStopCam.addEventListener("click", () => stopCamera());

  btnSwitchCam.addEventListener("click", () => {
    if (videoDevices.length < 2) return;
    currentDeviceIndex = (currentDeviceIndex + 1) % videoDevices.length;
    startCamera(videoDevices[currentDeviceIndex].deviceId);
  });

  btnTorch.addEventListener("click", async () => {
    if (!activeStream) return;
    const [track] = activeStream.getVideoTracks();
    if (!track) return;
    torchEnabled = !torchEnabled;
    try {
      await track.applyConstraints({ advanced: [{ torch: torchEnabled }] });
      btnTorch.textContent = torchEnabled ? "Flashlight: On" : "Flashlight: Off";
    } catch (_e) {
      torchEnabled = false;
      showToast("Flashlight control is not supported on this camera.", "warning");
    }
  });

  btnApplyManualBarcode.addEventListener("click", () => {
    const val = manualBarcodeInput.value.trim();
    if (!val) {
      showToast("Please enter a barcode or AWB number first.", "warning");
      return;
    }
    handleBarcodeDetected(val, "MANUAL");
  });

  // Preprocess image for sharper thermal shipping label OCR
  function preprocessImageForOCR(imgEl) {
    const canvas = document.createElement("canvas");
    const maxDim = 1600;
    let w = imgEl.naturalWidth || imgEl.width;
    let h = imgEl.naturalHeight || imgEl.height;
    if (w > maxDim || h > maxDim) {
      const ratio = Math.min(maxDim / w, maxDim / h);
      w = Math.round(w * ratio);
      h = Math.round(h * ratio);
    }
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(imgEl, 0, 0, w, h);

    // Light grayscale contrast boost
    const imgData = ctx.getImageData(0, 0, w, h);
    const data = imgData.data;
    for (let i = 0; i < data.length; i += 4) {
      const lum = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
      const contrasted = Math.min(255, Math.max(0, (lum - 128) * 1.25 + 128));
      data[i] = data[i + 1] = data[i + 2] = contrasted;
    }
    ctx.putImageData(imgData, 0, 0);
    return canvas;
  }

  async function processLabelImageBlob(blob, filename = "label.jpg") {
    ocrWarningBox.classList.add("hidden");
    ocrStatusBadge.className = "badge badge-review";
    ocrStatusBadge.textContent = "Validating...";

    // 1. Server-side image validation & quality diagnostics
    const fd = new FormData();
    fd.append("file", blob, filename);
    try {
      const validation = await apiFetch("/api/scanner/validate-image", {
        method: "POST",
        body: fd,
      });
      if (validation.warnings && validation.warnings.length) {
        ocrWarningBox.innerHTML = validation.warnings.map(escapeHtml).join("<br/>");
        ocrWarningBox.classList.remove("hidden");
      }
    } catch (err) {
      ocrStatusBadge.className = "badge badge-unknown";
      ocrStatusBadge.textContent = "Image Rejected";
      showToast(err.message || "Invalid image file.", "error");
      return;
    }

    // 2. Preview image and run Tesseract.js OCR
    const objUrl = URL.createObjectURL(blob);
    ocrImgPreview.src = objUrl;
    ocrPreviewWrap.classList.remove("hidden");

    await new Promise((resolve) => {
      ocrImgPreview.onload = resolve;
    });

    if (!window.Tesseract) {
      ocrStatusBadge.className = "badge badge-review";
      ocrStatusBadge.textContent = "OCR Unavailable";
      showToast("Tesseract.js OCR library could not be loaded. You can type or paste label text manually.", "warning");
      await runParseAndShowPreview();
      return;
    }

    ocrProgressWrap.classList.remove("hidden");
    ocrStatusBadge.textContent = "Running OCR...";
    ocrProgressFill.style.width = "5%";
    ocrProgressPct.textContent = "5%";

    try {
      const processedCanvas = preprocessImageForOCR(ocrImgPreview);
      const res = await window.Tesseract.recognize(processedCanvas, "eng", {
        logger: (m) => {
          if (m.status === "recognizing text" && typeof m.progress === "number") {
            const pct = Math.round(m.progress * 100);
            ocrProgressFill.style.width = `${pct}%`;
            ocrProgressPct.textContent = `${pct}%`;
            ocrProgressLabel.textContent = "Extracting shipping label text...";
          }
        },
      });
      const extractedText = (res && res.data && res.data.text) ? res.data.text.trim() : "";
      ocrRawTextarea.value = extractedText;
      ocrStatusBadge.className = extractedText ? "badge badge-verified" : "badge badge-review";
      ocrStatusBadge.textContent = extractedText ? "OCR Complete" : "No Text Found";

      if (!extractedText) {
        ocrWarningBox.textContent = "No readable text detected in the label image. Try a sharper photo or enter details manually.";
        ocrWarningBox.classList.remove("hidden");
      }
      await runParseAndShowPreview();
    } catch (err) {
      ocrStatusBadge.className = "badge badge-review";
      ocrStatusBadge.textContent = "OCR Failed";
      showToast("OCR extraction failed. Please fill order details manually.", "error");
      await runParseAndShowPreview();
    } finally {
      URL.revokeObjectURL(objUrl);
    }
  }

  btnCaptureOcr.addEventListener("click", () => {
    if (!activeStream || !videoEl.videoWidth) {
      showToast("Start the camera first before capturing a frame.", "warning");
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = videoEl.videoWidth;
    canvas.height = videoEl.videoHeight;
    canvas.getContext("2d").drawImage(videoEl, 0, 0);
    canvas.toBlob(
      (blob) => {
        if (blob) processLabelImageBlob(blob, "camera-label.jpg");
      },
      "image/jpeg",
      0.92
    );
  });

  labelImageInput.addEventListener("change", (e) => {
    const file = e.target.files && e.target.files[0];
    if (file) {
      isSyntheticCurrent = false;
      processLabelImageBlob(file, file.name);
    }
  });

  async function runParseAndShowPreview(hintPlatform = null, syntheticNotice = null) {
    const barcodeVal = manualBarcodeInput.value.trim() || currentBarcodeData || null;
    const ocrVal = ocrRawTextarea.value.trim() || null;

    try {
      const parsed = await apiFetch("/api/scanner/parse-label", {
        method: "POST",
        body: {
          barcode_data: barcodeVal,
          ocr_raw_text: ocrVal,
          hint_platform: hintPlatform,
        },
      });
      populatePreviewForm(parsed, syntheticNotice);
    } catch (err) {
      showToast(err.message || "Failed to parse label.", "error");
    }
  }

  btnRunParseOnly.addEventListener("click", () => {
    isSyntheticCurrent = false;
    runParseAndShowPreview();
  });

  document.getElementById("btn-manual-entry").addEventListener("click", () => {
    isSyntheticCurrent = false;
    populatePreviewForm(
      {
        platform: "Unknown",
        order_id: "",
        awb_number: manualBarcodeInput.value.trim() || "",
        customer_name: "",
        customer_phone: "",
        customer_address: "",
        product_name: "",
        sku: "",
        quantity: 1,
        selling_price: "",
        barcode_data: manualBarcodeInput.value.trim() || "",
        missing_fields: ["platform", "order_id", "awb_number", "customer_name"],
        review_reasons: ["Manual order entry mode — please fill and verify all fields."],
      },
      null
    );
  });

  function populatePreviewForm(parsed, syntheticNotice = null) {
    stepPreview.classList.remove("hidden");

    const setField = (id, val, fieldKey) => {
      const el = document.getElementById(id);
      el.value = val !== null && val !== undefined ? val : "";
      if (parsed.missing_fields && parsed.missing_fields.includes(fieldKey)) {
        el.classList.add("needs-attention");
      } else {
        el.classList.remove("needs-attention");
      }
    };

    setField("prev-platform", parsed.platform || "Unknown", "platform");
    setField("prev-order-id", parsed.order_id, "order_id");
    setField("prev-awb", parsed.awb_number, "awb_number");
    setField("prev-customer-name", parsed.customer_name, "customer_name");
    setField("prev-customer-phone", parsed.customer_phone, "customer_phone");
    setField("prev-address", parsed.customer_address, "customer_address");
    setField("prev-product-name", parsed.product_name, "product_name");
    setField("prev-sku", parsed.sku, "sku");
    setField("prev-quantity", parsed.quantity, "quantity");
    setField("prev-price", parsed.selling_price, "selling_price");
    document.getElementById("prev-barcode-data").value = parsed.barcode_data || "";

    // Never auto-check verified confirmation
    const confirmCheckbox = document.getElementById("prev-confirm-verified");
    confirmCheckbox.checked = false;
    updatePreviewStatusPill();

    if (syntheticNotice) {
      syntheticNoticeBanner.textContent = syntheticNotice;
      syntheticNoticeBanner.classList.remove("hidden");
    } else {
      syntheticNoticeBanner.classList.add("hidden");
    }

    if (parsed.review_reasons && parsed.review_reasons.length) {
      reviewReasonsBanner.innerHTML = parsed.review_reasons.map(escapeHtml).join("<br/>");
      reviewReasonsBanner.classList.remove("hidden");
    } else {
      reviewReasonsBanner.classList.add("hidden");
    }

    stepPreview.scrollIntoView({ behavior: "smooth", block: "start" });
    checkDuplicatesLive();
  }

  function updatePreviewStatusPill() {
    const checked = document.getElementById("prev-confirm-verified").checked;
    const plat = document.getElementById("prev-platform").value;
    const oid = document.getElementById("prev-order-id").value.trim();
    const awb = document.getElementById("prev-awb").value.trim();
    const isVerifiedReady = checked && (plat === "Flipkart" || plat === "Meesho") && (oid || awb);

    if (isVerifiedReady) {
      previewStatusPill.className = "badge badge-verified";
      previewStatusPill.textContent = "Will Save as Verified";
    } else {
      previewStatusPill.className = "badge badge-review";
      previewStatusPill.textContent = "Needs Review";
    }
  }

  ["prev-confirm-verified", "prev-platform", "prev-order-id", "prev-awb"].forEach((id) => {
    document.getElementById(id).addEventListener("change", () => {
      updatePreviewStatusPill();
      if (id !== "prev-confirm-verified") checkDuplicatesLive();
    });
  });

  async function checkDuplicatesLive() {
    const platform = document.getElementById("prev-platform").value;
    const order_id = document.getElementById("prev-order-id").value.trim() || null;
    const awb_number = document.getElementById("prev-awb").value.trim() || null;

    if (!order_id && !awb_number) {
      duplicateWarningBanner.classList.add("hidden");
      return;
    }

    try {
      const res = await apiFetch("/api/orders/check-duplicate", {
        method: "POST",
        body: { platform, order_id, awb_number },
      });
      if (res.is_duplicate && res.matches.length) {
        const m = res.matches[0];
        duplicateWarningBanner.innerHTML = `
          <strong>Duplicate Order Warning:</strong> Matching ${escapeHtml(m.matched_on)} already exists in Order #${m.id}
          (${escapeHtml(m.platform)} • AWB: ${escapeHtml(m.awb_number || "—")} • Order ID: ${escapeHtml(m.order_id || "—")}).
          <a href="/orders?highlight=${m.id}" style="text-decoration:underline;font-weight:700;">View existing order</a>
        `;
        duplicateWarningBanner.classList.remove("hidden");
      } else {
        duplicateWarningBanner.classList.add("hidden");
      }
    } catch (_e) {
      // ignore background duplicate check errors
    }
  }

  previewForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const saveBtn = document.getElementById("btn-confirm-save");
    saveBtn.disabled = true;
    saveBtn.textContent = "Saving...";

    const qtyRaw = document.getElementById("prev-quantity").value;
    const priceRaw = document.getElementById("prev-price").value;

    const payload = {
      platform: document.getElementById("prev-platform").value,
      order_id: document.getElementById("prev-order-id").value.trim() || null,
      awb_number: document.getElementById("prev-awb").value.trim() || null,
      customer_name: document.getElementById("prev-customer-name").value.trim() || null,
      customer_phone: document.getElementById("prev-customer-phone").value.trim() || null,
      customer_address: document.getElementById("prev-address").value.trim() || null,
      product_name: document.getElementById("prev-product-name").value.trim() || null,
      sku: document.getElementById("prev-sku").value.trim() || null,
      quantity: qtyRaw ? parseInt(qtyRaw, 10) : null,
      selling_price: priceRaw ? parseFloat(priceRaw) : null,
      barcode_data: document.getElementById("prev-barcode-data").value.trim() || null,
      ocr_raw_text: ocrRawTextarea.value.trim() || null,
      confirm_verified: document.getElementById("prev-confirm-verified").checked,
    };

    try {
      const saved = await apiFetch("/api/orders", {
        method: "POST",
        body: payload,
      });
      showToast(`Order #${saved.id} saved (${saved.verification_status})!`, "success");
      resetScannerWorkflow();
    } catch (err) {
      if (err.status === 409) {
        duplicateWarningBanner.textContent = err.message;
        duplicateWarningBanner.classList.remove("hidden");
        showToast("Duplicate order prevented.", "error");
      } else {
        showToast(err.message || "Failed to save order.", "error");
      }
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = "Confirm & Save";
    }
  });

  function resetScannerWorkflow() {
    currentBarcodeData = "";
    isSyntheticCurrent = false;
    manualBarcodeInput.value = "";
    ocrRawTextarea.value = "";
    barcodeDetectedBox.classList.add("hidden");
    barcodeStatusBadge.className = "badge badge-unknown";
    barcodeStatusBadge.textContent = "Waiting";
    ocrStatusBadge.className = "badge badge-unknown";
    ocrStatusBadge.textContent = "Optional / Ready";
    ocrPreviewWrap.classList.add("hidden");
    ocrProgressWrap.classList.add("hidden");
    ocrWarningBox.classList.add("hidden");
    stepPreview.classList.add("hidden");
    previewForm.reset();
    labelImageInput.value = "";
  }

  document.getElementById("btn-edit-details").addEventListener("click", () => {
    const firstInput = document.getElementById("prev-order-id");
    firstInput.focus();
    showToast("You can edit any field above before clicking Confirm & Save.", "info");
  });

  document.getElementById("btn-scan-again").addEventListener("click", () => {
    resetScannerWorkflow();
    startCamera();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  document.getElementById("btn-cancel-preview").addEventListener("click", () => {
    stepPreview.classList.add("hidden");
  });

  // Synthetic Test Mode Loader
  document.getElementById("btn-toggle-test-mode").addEventListener("click", async () => {
    const panel = document.getElementById("test-mode-panel");
    panel.classList.toggle("hidden");
    if (panel.classList.contains("hidden")) return;

    const listEl = document.getElementById("synthetic-samples-list");
    try {
      const data = await apiFetch("/api/scanner/samples");
      listEl.innerHTML = (data.samples || [])
        .map(
          (s, idx) => `
        <button type="button" class="btn btn-outline btn-sm" data-sample-idx="${idx}">
          ${escapeHtml(s.title)}
        </button>
      `
        )
        .join("");

      listEl.querySelectorAll("button").forEach((btn) => {
        btn.addEventListener("click", () => {
          const sample = data.samples[Number(btn.dataset.sampleIdx)];
          isSyntheticCurrent = true;
          handleBarcodeDetected(sample.barcode_data, "SYNTHETIC");
          ocrRawTextarea.value = sample.ocr_raw_text;
          ocrStatusBadge.className = "badge badge-review";
          ocrStatusBadge.textContent = "Synthetic OCR";
          runParseAndShowPreview(null, sample.notice);
        });
      });
    } catch (err) {
      listEl.innerHTML = `<span class="text-muted">${escapeHtml(err.message)}</span>`;
    }
  });
})();
