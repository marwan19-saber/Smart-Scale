const CONFIG = {
  statusPollMs: 400,
  cameraRefreshMs: 250,
  maxHistoryItems: 20,
};

const API = {
  status: "/status",
  manualCapture: "/capture/manual",
  uploadImage: "/predict/image",
  tare: "/scale/tare",
  autoDetect: "/settings/auto-detect",
  models: "/models",
  selectModel: "/models/select",
  snapshot: "/camera/snapshot",
};

const state = {
  feedPaused: false,
  autoDetectEnabled: true,
  activeModel: "",
  availableModels: [],
  latestWeightG: 0,
  lastPredictionEpoch: null,
  history: [],
};

const dom = {
  badgeMqtt: document.getElementById("badge-mqtt"),
  badgeCam: document.getElementById("badge-cam"),
  badgePan: document.getElementById("badge-pan"),
  cameraFeed: document.getElementById("camera-feed"),
  cameraPlaceholder: document.getElementById("camera-placeholder"),
  btnToggleFeed: document.getElementById("btn-toggle-feed"),
  btnManualCapture: document.getElementById("btn-manual-capture"),
  btnUploadImage: document.getElementById("btn-upload-image"),
  uploadImageInput: document.getElementById("upload-image-input"),
  btnAutoDetect: document.getElementById("btn-auto-detect"),
  btnTare: document.getElementById("btn-tare"),
  btnClearHistory: document.getElementById("btn-clear-history"),
  actionMsg: document.getElementById("action-msg"),
  weightValue: document.getElementById("weight-value"),
  modelSelect: document.getElementById("model-select"),
  predLabel: document.getElementById("pred-label"),
  predCalories: document.getElementById("pred-calories"),
  predConf: document.getElementById("pred-conf"),
  predConfBar: document.getElementById("pred-conf-bar"),
  predLatency: document.getElementById("pred-latency"),
  predSource: document.getElementById("pred-source"),
  lastEvent: document.getElementById("last-event"),
  calcUseLive: document.getElementById("calc-use-live"),
  calcItem: document.getElementById("calc-item"),
  calcWeight: document.getElementById("calc-weight"),
  calcResult: document.getElementById("calc-result"),
  historyList: document.getElementById("history-list"),
};

function setBadge(el, ok, textOk, textOff) {
  el.textContent = ok ? textOk : textOff;
  el.className = `badge ${ok ? "badge-ok" : "badge-off"}`;
}

function updateCalorieCalculator() {
  const kcalPer100g = Number(dom.calcItem.value || 0);
  const weight = dom.calcUseLive.checked
    ? Math.max(0, Number(state.latestWeightG || 0))
    : Math.max(0, Number(dom.calcWeight.value || 0));

  if (dom.calcUseLive.checked) {
    dom.calcWeight.value = weight.toFixed(1);
  }

  const totalKcal = (kcalPer100g * weight) / 100;
  dom.calcResult.textContent = `${totalKcal.toFixed(1)} kcal`;
}

function syncModelSelect(models, activeModel) {
  if (!Array.isArray(models) || models.length === 0) return;

  const sameList =
    models.length === state.availableModels.length &&
    models.every((m, i) => m === state.availableModels[i]);

  if (!sameList) {
    state.availableModels = [...models];
    dom.modelSelect.innerHTML = "";
    for (const m of models) {
      const opt = document.createElement("option");
      opt.value = m;
      opt.textContent = m.replace(/\.joblib$/i, "");
      dom.modelSelect.appendChild(opt);
    }
  }

  if (activeModel && dom.modelSelect.value !== activeModel && document.activeElement !== dom.modelSelect) {
    state.activeModel = activeModel;
    dom.modelSelect.value = activeModel;
  }
}

function setAutoDetectUI(enabled) {
  state.autoDetectEnabled = Boolean(enabled);
  dom.btnAutoDetect.textContent = state.autoDetectEnabled ? "Auto Detect: ON" : "Auto Detect: OFF";
  dom.btnAutoDetect.classList.toggle("is-on", state.autoDetectEnabled);
}

function renderStatus(data) {
  setBadge(dom.badgeMqtt, data.mqtt_connected, "MQTT: Connected", "MQTT: Offline");
  setBadge(dom.badgeCam, data.camera_ready, "Camera: Ready", "Camera: Offline");

  if (typeof data.auto_detect_enabled === "boolean") {
    setAutoDetectUI(data.auto_detect_enabled);
  }
  syncModelSelect(data.available_models, data.active_model);

  dom.badgePan.textContent = data.item_present ? "Item Placed" : "Pan Empty";
  dom.badgePan.className = `badge ${data.item_present ? "badge-active" : "badge-idle"}`;

  state.latestWeightG = Number(data.latest_weight_g || 0);
  dom.weightValue.textContent = state.latestWeightG.toFixed(1);
  dom.lastEvent.textContent = data.last_event || "—";
  updateCalorieCalculator();

  const pred = data.last_prediction;
  if (!pred) {
    dom.predLabel.textContent = "—";
    dom.predCalories.textContent = "—";
    dom.predConf.textContent = "—";
    dom.predConfBar.style.width = "0%";
    dom.predLatency.textContent = "—";
    dom.predSource.textContent = "—";
    return;
  }

  const confPct = Math.round(pred.confidence * 100);
  const liveCalories =
    data.current_calories_kcal != null ? data.current_calories_kcal : pred.calories_kcal;
  dom.predLabel.textContent = pred.label;
  dom.predCalories.textContent = liveCalories != null ? `${Number(liveCalories).toFixed(1)} kcal` : "—";
  dom.predConf.textContent = `${confPct}%`;
  dom.predConfBar.style.width = `${confPct}%`;
  dom.predLatency.textContent = `${pred.inference_ms} ms`;
  dom.predSource.textContent = pred.source;

  if (pred.captured_at_epoch !== state.lastPredictionEpoch) {
    state.lastPredictionEpoch = pred.captured_at_epoch;
    pushHistory(pred);
  }
}

function pushHistory(pred) {
  state.history.unshift(pred);
  if (state.history.length > CONFIG.maxHistoryItems) {
    state.history.pop();
  }
  renderHistory();
}

function renderHistory() {
  dom.historyList.innerHTML = "";
  if (state.history.length === 0) {
    const li = document.createElement("li");
    li.className = "empty-row";
    li.textContent = "No items scanned yet.";
    dom.historyList.appendChild(li);
    return;
  }

  for (const item of state.history) {
    const li = document.createElement("li");
    li.className = "history-item";

    const left = document.createElement("span");
    left.textContent = `${item.label} (${Math.round(item.confidence * 100)}%)`;

    const right = document.createElement("span");
    const timeStr = new Date(item.captured_at_epoch * 1000).toLocaleTimeString();
    const calStr = item.calories_kcal != null ? ` · ${Number(item.calories_kcal).toFixed(1)} kcal` : "";
    right.textContent = `${item.weight_g.toFixed(1)} g${calStr} · ${timeStr}`;

    li.append(left, right);
    dom.historyList.appendChild(li);
  }
}

async function pollStatusLoop() {
  try {
    const res = await fetch(API.status, { cache: "no-store" });
    if (res.ok) {
      const data = await res.json();
      renderStatus(data);
    }
  } catch {
    setBadge(dom.badgeMqtt, false, "", "MQTT: Offline");
    setBadge(dom.badgeCam, false, "", "Camera: Offline");
  } finally {
    setTimeout(pollStatusLoop, CONFIG.statusPollMs);
  }
}

function cameraFeedLoop() {
  if (state.feedPaused) {
    setTimeout(cameraFeedLoop, CONFIG.cameraRefreshMs);
    return;
  }

  const loader = new Image();
  loader.onload = () => {
    dom.cameraFeed.src = loader.src;
    dom.cameraFeed.style.display = "block";
    dom.cameraPlaceholder.style.display = "none";
    setTimeout(cameraFeedLoop, CONFIG.cameraRefreshMs);
  };
  loader.onerror = () => {
    dom.cameraFeed.style.display = "none";
    dom.cameraPlaceholder.style.display = "block";
    setTimeout(cameraFeedLoop, 1000);
  };
  loader.src = `${API.snapshot}?t=${Date.now()}`;
}

dom.btnManualCapture.addEventListener("click", async () => {
  dom.btnManualCapture.disabled = true;
  dom.actionMsg.textContent = "Capturing...";
  try {
    const res = await fetch(API.manualCapture, { method: "POST" });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      dom.actionMsg.textContent = err.detail || `Error (${res.status})`;
      return;
    }
    const pred = await res.json();
    const confPct = Math.round(Number(pred.confidence || 0) * 100);
    dom.actionMsg.textContent = `Captured: ${pred.label} (${confPct}%) · ${pred.inference_ms} ms`;
  } catch {
    dom.actionMsg.textContent = "Request failed.";
  } finally {
    dom.btnManualCapture.disabled = false;
  }
});

dom.btnUploadImage.addEventListener("click", () => {
  dom.uploadImageInput.value = "";
  dom.uploadImageInput.click();
});

dom.uploadImageInput.addEventListener("change", async () => {
  const file = dom.uploadImageInput.files && dom.uploadImageInput.files[0];
  if (!file) return;

  dom.btnUploadImage.disabled = true;
  dom.actionMsg.textContent = "Classifying image...";
  try {
    const weight = Math.max(0, Number(state.latestWeightG || 0));
    const formData = new FormData();
    formData.append("file", file);

    const res = await fetch(`${API.uploadImage}?weight_g=${encodeURIComponent(weight.toFixed(2))}`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      dom.actionMsg.textContent = err.detail || `Error (${res.status})`;
      return;
    }

    const data = await res.json();
    const confPct = Math.round(Number(data.confidence || 0) * 100);
    dom.predLabel.textContent = data.label;
    dom.predCalories.textContent =
      data.calories_kcal != null ? `${Number(data.calories_kcal).toFixed(1)} kcal` : "—";
    dom.predConf.textContent = `${confPct}%`;
    dom.predConfBar.style.width = `${confPct}%`;
    dom.predLatency.textContent = `${data.inference_ms} ms`;
    dom.predSource.textContent = "upload";

    const epoch = data.captured_at_epoch || Date.now() / 1000;
    state.lastPredictionEpoch = epoch;
    pushHistory({
      label: data.label,
      confidence: Number(data.confidence || 0),
      weight_g: Number(data.weight_g || 0),
      calories_kcal: data.calories_kcal,
      inference_ms: data.inference_ms,
      source: "manual_ui",
      captured_at_epoch: epoch,
    });

    const calMsg = data.calories_kcal != null ? ` · ${Number(data.calories_kcal).toFixed(1)} kcal` : "";
    dom.actionMsg.textContent = `Uploaded: ${data.label} (${confPct}%)${calMsg}`;
  } catch {
    dom.actionMsg.textContent = "Upload failed.";
  } finally {
    dom.btnUploadImage.disabled = false;
  }
});

dom.btnAutoDetect.addEventListener("click", async () => {
  const next = !state.autoDetectEnabled;
  dom.btnAutoDetect.disabled = true;
  try {
    const res = await fetch(API.autoDetect, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: next }),
    });
    if (!res.ok) {
      dom.actionMsg.textContent = `Error (${res.status})`;
      return;
    }
    const data = await res.json();
    setAutoDetectUI(data.auto_detect_enabled);
    dom.actionMsg.textContent = data.auto_detect_enabled
      ? "Auto detection enabled."
      : "Auto detection paused.";
  } catch {
    dom.actionMsg.textContent = "Request failed.";
  } finally {
    dom.btnAutoDetect.disabled = false;
  }
});

dom.btnTare.addEventListener("click", async () => {
  dom.btnTare.disabled = true;
  dom.actionMsg.textContent = "Taring scale...";
  try {
    const res = await fetch(API.tare, { method: "POST" });
    if (!res.ok) {
      dom.actionMsg.textContent = `Error (${res.status})`;
      return;
    }
    const data = await res.json();
    dom.actionMsg.textContent = data.detail || "Tare done.";
  } catch {
    dom.actionMsg.textContent = "Tare request failed.";
  } finally {
    dom.btnTare.disabled = false;
  }
});

dom.btnToggleFeed.addEventListener("click", () => {
  state.feedPaused = !state.feedPaused;
  dom.btnToggleFeed.textContent = state.feedPaused ? "Resume Feed" : "Pause Feed";
});

dom.modelSelect.addEventListener("change", async () => {
  const chosen = dom.modelSelect.value;
  if (!chosen) return;
  dom.modelSelect.disabled = true;
  dom.actionMsg.textContent = `Loading ${chosen}...`;
  try {
    const res = await fetch(API.selectModel, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model_name: chosen }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      dom.actionMsg.textContent = data.detail || `Failed to load ${chosen}`;
      if (state.activeModel) dom.modelSelect.value = state.activeModel;
      return;
    }
    state.activeModel = data.active_model;
    dom.actionMsg.textContent = `Active model: ${data.active_model}`;
  } catch {
    dom.actionMsg.textContent = "Model switch request failed.";
    if (state.activeModel) dom.modelSelect.value = state.activeModel;
  } finally {
    dom.modelSelect.disabled = false;
  }
});

dom.btnClearHistory.addEventListener("click", () => {
  state.history = [];
  renderHistory();
});

dom.calcUseLive.addEventListener("change", () => {
  dom.calcWeight.disabled = dom.calcUseLive.checked;
  updateCalorieCalculator();
});

dom.calcItem.addEventListener("change", updateCalorieCalculator);
dom.calcWeight.addEventListener("input", updateCalorieCalculator);

updateCalorieCalculator();

pollStatusLoop();
cameraFeedLoop();