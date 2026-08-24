// Settings page logic. Loads current config from /api/config, lets the user
// edit every editable key, and POSTs the diff. Mode flips to LIVE require
// a passphrase which the user types into a modal.

const $ = (id) => document.getElementById(id);

const FIELDS = [
  "poll_interval_seconds", "max_position_pct", "max_open_positions",
  "daily_loss_cap_pct", "daily_profit_lock_pct", "lookback_minutes",
  "entry_threshold_cents", "max_entry_price_cents", "max_spread_cents",
  "stop_loss_cents", "take_profit_cents", "max_hold_hours",
  "min_order_usd", "slippage_bps", "min_volume_24hr", "min_liquidity",
  "scan_limit_per_cycle", "tick_size",
];

let currentConfig = {};
let originalMode = "paper";

async function loadConfig() {
  setStatus("loading…");
  try {
    const res = await fetch("/api/config");
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || res.statusText);
    currentConfig = data.config || {};
    originalMode = data.mode || "paper";
    fillFields();
    $("mode-sel").value = originalMode;
    updateModeWarn();
    setStatus("");
  } catch (err) {
    setStatus("load failed: " + err.message, true);
  }
}

function fillFields() {
  for (const key of FIELDS) {
    const el = $(key);
    if (!el) continue;
    el.value = currentConfig[key] ?? "";
  }
}

function collectPatch() {
  const patch = {};
  // Mode
  const modeVal = $("mode-sel").value;
  if (modeVal !== originalMode) patch.mode = modeVal;
  // Numeric fields — only include changed ones
  for (const key of FIELDS) {
    const el = $(key);
    if (!el) continue;
    const raw = el.value.trim();
    if (raw === "") continue;
    const num = Number(raw);
    if (!Number.isFinite(num)) continue;
    if (currentConfig[key] === undefined || num !== currentConfig[key]) {
      patch[key] = num;
    }
  }
  return patch;
}

function updateModeWarn() {
  const row = $("mode-row");
  if ($("mode-sel").value === "live") row.classList.add("live");
  else row.classList.remove("live");
}

function setStatus(msg, isErr = false) {
  const el = $("status");
  el.className = isErr ? "err" : (msg ? "ok" : "");
  el.textContent = msg || "";
}

async function submit(patch, passphrase = "") {
  setStatus("saving…");
  try {
    const res = await fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ patch, passphrase }),
    });
    const data = await res.json();
    if (!res.ok) {
      const detail = (data.details || [data.error]).filter(Boolean).join("; ");
      throw new Error(detail || res.statusText);
    }
    setStatus("✓ saved — bot will restart within ~30s");
    // Refresh from disk so UI shows the new values
    setTimeout(loadConfig, 800);
  } catch (err) {
    setStatus("save failed: " + err.message, true);
  }
}

function openModal() {
  $("modal-err").textContent = "";
  $("passphrase-input").value = "";
  $("modal-bg").classList.add("open");
  setTimeout(() => $("passphrase-input").focus(), 50);
}
function closeModal() { $("modal-bg").classList.remove("open"); }

$("mode-sel").addEventListener("change", updateModeWarn);
$("save-btn").addEventListener("click", () => {
  const patch = collectPatch();
  if (Object.keys(patch).length === 0) {
    setStatus("nothing changed", false);
    return;
  }
  if (patch.mode === "live") {
    openModal();
    return;
  }
  submit(patch);
});
$("reset-btn").addEventListener("click", loadConfig);
$("modal-cancel").addEventListener("click", closeModal);
$("modal-confirm").addEventListener("click", () => {
  const pass = $("passphrase-input").value;
  if (!pass) { $("modal-err").textContent = "passphrase required"; return; }
  closeModal();
  submit(collectPatch(), pass);
});
$("passphrase-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") $("modal-confirm").click();
  else if (e.key === "Escape") closeModal();
});

loadConfig();