/* Live Dual-Engine Barcode Scanner (Native BarcodeDetector + ZXing Multi-Pass) + Tesseract.js OCR + Order Saving */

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
  const saveSuccessBanner = document.getElementById("save-success-banner");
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

  let zxingMultiReader = null;
  let nativeDetector = null;
  let activeStream = null;
  let videoDevices = [];
  let currentDeviceIndex = 0;
  let torchEnabled = false;
  let currentBarcodeData = "";
  let isScanning = false;
  let scanTimerId = null;
  let scanTickCount = 0;

  // Offscreen canvases reused across scan frames to avoid GC churn
  const fullCanvas = document.createElement("canvas");
  const cropCanvas = document.createElement("canvas");
  const rotCanvas = document.createElement("canvas");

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
    isScanning = false;
    if (scanTimerId !== null) {
      clearTimeout(scanTimerId);
      scanTimerId = null;
    }
    if (zxingMultiReader && typeof zxingMultiReader.reset === "function") {
      try {
        zxingMultiReader.reset();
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

  function initDecoders() {
    // 1. Native BarcodeDetector (Chrome Android / Desktop)
    if (!nativeDetector && "BarcodeDetector" in window) {
      try {
        nativeDetector = new window.BarcodeDetector({
          formats: [
            "code_128",
            "code_39",
            "code_93",
            "codabar",
            "ean_13",
            "ean_8",
            "itf",
            "qr_code",
            "upc_a",
            "upc_e",
            "data_matrix",
            "pdf417",
          ],
        });
      } catch (_e) {
        try {
          nativeDetector = new window.BarcodeDetector();
        } catch (_e2) {
          nativeDetector = null;
        }
      }
    }

    // 2. ZXing MultiFormatReader (cross-browser fallback & 1D multi-pass)
    if (!zxingMultiReader && window.ZXing && window.ZXing.MultiFormatReader) {
      const reader = new window.ZXing.MultiFormatReader();
      const hints = new Map();
      if (window.ZXing.BarcodeFormat && window.ZXing.DecodeHintType) {
        const BF = window.ZXing.BarcodeFormat;
        const formats = [
          BF.CODE_128,
          BF.CODE_39,
          BF.CODE_93,
          BF.CODABAR,
          BF.EAN_13,
          BF.EAN_8,
          BF.ITF,
          BF.QR_CODE,
          BF.UPC_A,
          BF.UPC_E,
          BF.DATA_MATRIX,
          BF.PDF_417,
        ].filter((f) => f !== undefined && f !== null);
        hints.set(window.ZXing.DecodeHintType.POSSIBLE_FORMATS, formats);
        hints.set(window.ZXing.DecodeHintType.TRY_HARDER, true);
      }
      reader.setHints(hints);
      zxingMultiReader = reader;
    }
  }

  function zxingFormatName(formatCode) {
    if (!window.ZXing || !window.ZXing.BarcodeFormat || formatCode === undefined || formatCode === null) {
      return "BARCODE";
    }
    const BF = window.ZXing.BarcodeFormat;
    for (const key of Object.keys(BF)) {
      if (BF[key] === formatCode) return key;
    }
    return String(formatCode);
  }

  function decodeCanvasWithZXing(canvasEl) {
    if (!zxingMultiReader || !window.ZXing) return null;
    try {
      const lum = new window.ZXing.HTMLCanvasElementLuminanceSource(canvasEl);
      const bitmap = new window.ZXing.BinaryBitmap(new window.ZXing.HybridBinarizer(lum));
      const res = zxingMultiReader.decode(bitmap);
      if (res && res.getText()) {
        return {
          text: res.getText(),
          format: zxingFormatName(res.getBarcodeFormat ? res.getBarcodeFormat() : null),
        };
      }
    } catch (_err) {
      // NotFoundException or ChecksumException on noisy frames is expected
    } finally {
      try {
        zxingMultiReader.reset();
      } catch (_e) {}
    }
    return null;
  }

  async function detectBarcodeFromSource(sourceCanvas, includeRotated = false) {
    initDecoders();

    // Engine 1: Native BarcodeDetector
    if (nativeDetector) {
      try {
        const detected = await nativeDetector.detect(sourceCanvas);
        if (detected && detected.length > 0 && detected[0].rawValue) {
          return {
            text: detected[0].rawValue,
            format: (detected[0].format || "BARCODE").toUpperCase(),
          };
        }
      } catch (_e) {
        // Ignore detector frame errors and fall through to ZXing
      }
    }

    // Engine 2a: ZXing full canvas
    const fullHit = decodeCanvasWithZXing(sourceCanvas);
    if (fullHit) return fullHit;

    // Engine 2b: ZXing center-reticle crop (improves 1D Code-128 / Code-39 on busy shipping labels)
    const sw = sourceCanvas.width;
    const sh = sourceCanvas.height;
    if (sw >= 240 && sh >= 180) {
      const cw = Math.round(sw * 0.78);
      const ch = Math.round(sh * 0.54);
      const cx = Math.round((sw - cw) / 2);
      const cy = Math.round((sh - ch) / 2);
      cropCanvas.width = cw;
      cropCanvas.height = ch;
      const cCtx = cropCanvas.getContext("2d", { willReadFrequently: true });
      cCtx.drawImage(sourceCanvas, cx, cy, cw, ch, 0, 0, cw, ch);

      const cropHit = decodeCanvasWithZXing(cropCanvas);
      if (cropHit) return cropHit;

      // Engine 2c: 90-degree rotated crop (decodes vertically oriented 1D barcodes)
      if (includeRotated) {
        rotCanvas.width = ch;
        rotCanvas.height = cw;
        const rCtx = rotCanvas.getContext("2d", { willReadFrequently: true });
        rCtx.save();
        rCtx.translate(ch / 2, cw / 2);
        rCtx.rotate(Math.PI / 2);
        rCtx.drawImage(cropCanvas, -cw / 2, -ch / 2);
        rCtx.restore();

        const rotHit = decodeCanvasWithZXing(rotCanvas);
        if (rotHit) return rotHit;
      }
    }

    return null;
  }

  async function scanLoopTick() {
    if (!isScanning || !activeStream) return;

    try {
      if (videoEl.readyState >= 2 && videoEl.videoWidth > 0 && videoEl.videoHeight > 0) {
        const maxWidth = 1024;
        const scale = videoEl.videoWidth > maxWidth ? maxWidth / videoEl.videoWidth : 1;
        const tw = Math.max(1, Math.round(videoEl.videoWidth * scale));
        const th = Math.max(1, Math.round(videoEl.videoHeight * scale));
        fullCanvas.width = tw;
        fullCanvas.height = th;
        const ctx = fullCanvas.getContext("2d", { willReadFrequently: true });
        ctx.drawImage(videoEl, 0, 0, tw, th);

        scanTickCount += 1;
        const hit = await detectBarcodeFromSource(fullCanvas, scanTickCount % 2 === 0);
        if (hit && hit.text) {
          handleBarcodeDetected(hit.text, hit.format, { openPreview: true });
        }
      }
    } catch (_err) {
      // Keep scanning cleanly across individual frame hiccups
    }

    if (isScanning && activeStream) {
      scanTimerId = setTimeout(scanLoopTick, 160);
    }
  }

  async function handleBarcodeDetected(rawText, formatLabel = "BARCODE", options = {}) {
    const { openPreview = true, forceRefresh = false, syntheticNotice = null } = options;
    const cleaned = (rawText || "").trim();
    if (!cleaned || cleaned.length < 3) {
      showToast("Invalid or empty barcode detected. Please scan again.", "warning");
      return;
    }
    if (!forceRefresh && cleaned === currentBarcodeData && !stepPreview.classList.contains("hidden")) {
      return;
    }

    saveSuccessBanner.classList.add("hidden");
    currentBarcodeData = cleaned;
    manualBarcodeInput.value = cleaned;
    detectedValueEl.textContent = cleaned;
    detectedFormatEl.textContent = formatLabel;
    barcodeDetectedBox.classList.remove("hidden");
    barcodeStatusBadge.className = "badge badge-verified";
    barcodeStatusBadge.textContent = "Detected";

    playSuccessBeep();
    showToast("Barcode detected! Review Order Preview below or capture label OCR.", "success");

    document.getElementById("prev-barcode-data").value = cleaned;

    if (openPreview) {
      await runParseAndShowPreview(null, syntheticNotice, { scrollToPreview: false });
    } else {
      await checkDuplicatesLive();
    }
  }

  async function startCamera(deviceId = null) {
    clearCameraError();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showCameraError("Camera API is unavailable in this browser or requires HTTPS on mobile.");
      return;
    }

    stopCamera();
    initDecoders();

    if (!nativeDetector && !zxingMultiReader) {
      showCameraError("Barcode scanner library failed to load. Please refresh the page or use manual barcode entry.");
      return;
    }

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

      const devices = await navigator.mediaDevices.enumerateDevices();
      videoDevices = devices.filter((d) => d.kind === "videoinput");
      if (videoDevices.length > 1) {
        btnSwitchCam.classList.remove("hidden");
      }

      const [track] = activeStream.getVideoTracks();
      if (track && typeof track.getCapabilities === "function") {
        const caps = track.getCapabilities();
        if (caps && caps.torch) {
          btnTorch.classList.remove("hidden");
        }
        // Enable continuous autofocus where supported so close-up 1D barcodes stay sharp
        if (caps && Array.isArray(caps.focusMode) && caps.focusMode.includes("continuous")) {
          track.applyConstraints({ advanced: [{ focusMode: "continuous" }] }).catch(() => {});
        }
      }

      const selectedId = deviceId || (track && track.getSettings().deviceId) || null;
      if (selectedId && videoDevices.length) {
        const foundIdx = videoDevices.findIndex((d) => d.deviceId === selectedId);
        if (foundIdx >= 0) currentDeviceIndex = foundIdx;
      }

      isScanning = true;
      scanTickCount = 0;
      scanLoopTick();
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

  // Always stop camera stream when user navigates away or switches tabs
  window.addEventListener("pagehide", stopCamera);
  window.addEventListener("beforeunload", stopCamera);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stopCamera();
  });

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
    handleBarcodeDetected(val, "MANUAL", { openPreview: true, forceRefresh: true });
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

  async function tryDecodeBarcodeFromImageElement(imgEl) {
    if (currentBarcodeData) return;
    try {
      const tmpCanvas = document.createElement("canvas");
      const maxDim = 1400;
      let w = imgEl.naturalWidth || imgEl.width;
      let h = imgEl.naturalHeight || imgEl.height;
      if (w > maxDim || h > maxDim) {
        const ratio = Math.min(maxDim / w, maxDim / h);
        w = Math.round(w * ratio);
        h = Math.round(h * ratio);
      }
      tmpCanvas.width = w;
      tmpCanvas.height = h;
      tmpCanvas.getContext("2d", { willReadFrequently: true }).drawImage(imgEl, 0, 0, w, h);
      const hit = await detectBarcodeFromSource(tmpCanvas, true);
      if (hit && hit.text) {
        await handleBarcodeDetected(hit.text, hit.format, { openPreview: false });
      }
    } catch (_e) {
      // Optional enhancement; ignore failures
    }
  }

  async function processLabelImageBlob(blob, filename = "label.jpg") {
    ocrWarningBox.classList.add("hidden");
    ocrStatusBadge.className = "badge badge-review";
    ocrStatusBadge.textContent = "Validating...";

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

    const objUrl = URL.createObjectURL(blob);
    ocrImgPreview.src = objUrl;
    ocrPreviewWrap.classList.remove("hidden");

    await new Promise((resolve) => {
      ocrImgPreview.onload = resolve;
    });

    // Also attempt barcode detection on uploaded photo if no barcode was scanned yet
    await tryDecodeBarcodeFromImageElement(ocrImgPreview);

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
      const extractedText = res && res.data && res.data.text ? res.data.text.trim() : "";
      ocrRawTextarea.value = extractedText;
      ocrStatusBadge.className = extractedText ? "badge badge-verified" : "badge badge-review";
      ocrStatusBadge.textContent = extractedText ? "OCR Complete" : "No Text Found";

      if (!extractedText) {
        ocrWarningBox.textContent = "No readable text detected in the label image. Try a sharper photo or enter details manually.";
        ocrWarningBox.classList.remove("hidden");
      }
      await runParseAndShowPreview();
    } catch (_err) {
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
      processLabelImageBlob(file, file.name);
    }
  });

  async function runParseAndShowPreview(hintPlatform = null, syntheticNotice = null, options = {}) {
    const { scrollToPreview = true } = options;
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
      populatePreviewForm(parsed, syntheticNotice, { scrollToPreview });
    } catch (err) {
      showToast(err.message || "Failed to parse label.", "error");
    }
  }

  btnRunParseOnly.addEventListener("click", () => {
    runParseAndShowPreview();
  });

  document.getElementById("btn-manual-entry").addEventListener("click", () => {
    const manualCode = manualBarcodeInput.value.trim() || currentBarcodeData || "";
    populatePreviewForm(
      {
        platform: "Unknown",
        order_id: "",
        awb_number: manualCode,
        customer_name: "",
        customer_phone: "",
        customer_address: "",
        product_name: "",
        sku: "",
        quantity: 1,
        selling_price: "",
        barcode_data: manualCode,
        missing_fields: ["platform", "order_id", "awb_number", "customer_name"],
        review_reasons: ["Manual order entry mode — please fill and verify all fields."],
      },
      null,
      { scrollToPreview: true }
    );
  });

  function populatePreviewForm(parsed, syntheticNotice = null, options = {}) {
    const { scrollToPreview = true } = options;
    saveSuccessBanner.classList.add("hidden");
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
    document.getElementById("prev-barcode-data").value =
      parsed.barcode_data || manualBarcodeInput.value.trim() || currentBarcodeData || "";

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

    if (scrollToPreview) {
      stepPreview.scrollIntoView({ behavior: "smooth", block: "start" });
    }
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
    duplicateWarningBanner.classList.add("hidden");

    const platform = document.getElementById("prev-platform").value;
    const orderId = document.getElementById("prev-order-id").value.trim() || null;
    const awbNumber = document.getElementById("prev-awb").value.trim() || null;
    const customerName = document.getElementById("prev-customer-name").value.trim() || null;
    const productName = document.getElementById("prev-product-name").value.trim() || null;
    const barcodeData =
      document.getElementById("prev-barcode-data").value.trim() ||
      manualBarcodeInput.value.trim() ||
      currentBarcodeData ||
      null;

    if (!orderId && !awbNumber && !barcodeData && !customerName && !productName) {
      showToast("Please scan a barcode or enter at least an AWB, Order ID, or customer/product detail before saving.", "warning");
      return;
    }

    const qtyRaw = document.getElementById("prev-quantity").value.trim();
    const priceRaw = document.getElementById("prev-price").value.trim();

    let quantity = null;
    if (qtyRaw !== "") {
      const parsedQty = Number(qtyRaw);
      if (!Number.isInteger(parsedQty) || parsedQty < 1 || parsedQty > 10000) {
        showToast("Quantity must be a whole number between 1 and 10000.", "warning");
        return;
      }
      quantity = parsedQty;
    }

    let sellingPrice = null;
    if (priceRaw !== "") {
      const parsedPrice = Number(priceRaw);
      if (Number.isNaN(parsedPrice) || parsedPrice < 0 || parsedPrice > 9999999) {
        showToast("Selling Price must be a valid amount of 0 or more.", "warning");
        return;
      }
      sellingPrice = parsedPrice;
    }

    saveBtn.disabled = true;
    saveBtn.textContent = "Saving...";

    const payload = {
      platform,
      order_id: orderId,
      awb_number: awbNumber,
      customer_name: customerName,
      customer_phone: document.getElementById("prev-customer-phone").value.trim() || null,
      customer_address: document.getElementById("prev-address").value.trim() || null,
      product_name: productName,
      sku: document.getElementById("prev-sku").value.trim() || null,
      quantity,
      selling_price: sellingPrice,
      barcode_data: barcodeData,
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
      saveSuccessBanner.innerHTML = `
        <strong>Order #${saved.id} saved!</strong>
        (${escapeHtml(saved.platform)} • ${escapeHtml(saved.verification_status)} • AWB: ${escapeHtml(saved.awb_number || "—")} • Order ID: ${escapeHtml(saved.order_id || "—")})
        <div class="flex-row mt-2">
          <a href="/orders?highlight=${saved.id}" class="btn btn-sm btn-primary">View in Orders</a>
          <button type="button" class="btn btn-sm btn-outline" onclick="document.getElementById('save-success-banner').classList.add('hidden')">Dismiss</button>
        </div>
      `;
      saveSuccessBanner.classList.remove("hidden");
      window.scrollTo({ top: 0, behavior: "smooth" });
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
    duplicateWarningBanner.classList.add("hidden");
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
    saveSuccessBanner.classList.add("hidden");
    resetScannerWorkflow();
    startCamera();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  document.getElementById("btn-cancel-preview").addEventListener("click", () => {
    currentBarcodeData = "";
    stepPreview.classList.add("hidden");
    duplicateWarningBanner.classList.add("hidden");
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
        btn.addEventListener("click", async () => {
          const sample = data.samples[Number(btn.dataset.sampleIdx)];
          ocrRawTextarea.value = sample.ocr_raw_text;
          ocrStatusBadge.className = "badge badge-review";
          ocrStatusBadge.textContent = "Synthetic OCR";
          await handleBarcodeDetected(sample.barcode_data, "SYNTHETIC", {
            openPreview: true,
            forceRefresh: true,
            syntheticNotice: sample.notice,
          });
        });
      });
    } catch (err) {
      listEl.innerHTML = `<span class="text-muted">${escapeHtml(err.message)}</span>`;
    }
  });
})();
