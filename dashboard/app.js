const $ = (id) => document.getElementById(id);
let prev = { equity: null, mids: {}, connected: false };

function fmtUsd(v) {
  return (v < 0 ? "-$" : "$") + Math.abs(v).toFixed(2);
}

function animateNumber(el, target, format) {
  const startText = el.dataset.v;
  const from = startText === undefined ? target : parseFloat(startText);
  if (from === target) { el.textContent = format(target); return; }
  el.classList.remove("up", "down");
  void el.offsetWidth;
  el.classList.add(target > from ? "up" : "down");
  const t0 = performance.now();
  const DUR = 450;
  function step(t) {
    const k = Math.min(1, (t - t0) / DUR);
    const eased = 1 - Math.pow(1 - k, 3);
    const v = from + (target - from) * eased;
    el.textContent = format(v);
    if (k < 1) requestAnimationFrame(step);
    else el.dataset.v = String(target);
  }
  requestAnimationFrame(step);
}

function renderCurve(points) {
  const svg = $("curve");
  if (!points || points.length < 2) {
    svg.innerHTML = "";
    return;
  }
  const W = 300, H = 64, PAD = 4;
  const ts = points.map((p) => p.ts);
  const vals = points.map((p) => p.equity);
  let min = Math.min(...vals), max = Math.max(...vals);
  if (max - min < 1e-6) { min -= 0.01; max += 0.01; }
  const tMin = ts[0], tMax = ts[ts.length - 1] || tMin + 1;
  const xy = points.map((p) => {
    const x = ((p.ts - tMin) / (tMax - tMin)) * (W - 2 * PAD) + PAD;
    const y = H - PAD - ((p.equity - min) / (max - min)) * (H - 2 * PAD);
    return [x.toFixed(1), y.toFixed(1)];
  });
  const line = xy.map((p) => p.join(",")).join(" ");
  const area = `${PAD},${H} ${line} ${W - PAD},${H}`;
  const head = xy[xy.length - 1];
  svg.innerHTML =
    `<polygon class="area" points="${area}"></polygon>` +
    `<polyline class="line" points="${line}"></polyline>` +
    `<circle class="head" cx="${head[0]}" cy="${head[1]}" r="3"></circle>`;
}

function renderDay(day) {
  const pct = day.pnl_pct * 100;
  const el = $("daypnl");
  animateNumber(el, pct, (v) => (v >= 0 ? "+" : "") + v.toFixed(2) + "%");
  el.classList.remove("up", "down");
  el.classList.add(pct >= 0 ? "up" : "down");
  const LO = -25, HI = 35, ZERO_AT = ((0 - LO) / (HI - LO)) * 100;
  const clamped = Math.max(LO, Math.min(HI, pct));
  const pos = ((clamped - LO) / (HI - LO)) * 100;
  const fill = $("gauge-fill");
  fill.style.background = pct >= 0 ? "var(--green)" : "var(--red)";
  if (pct >= 0) {
    fill.style.left = ZERO_AT + "%";
    fill.style.width = Math.max(pos - ZERO_AT, 0.5) + "%";
  } else {
    fill.style.left = pos + "%";
    fill.style.width = Math.max(ZERO_AT - pos, 0.5) + "%";
  }
}

function renderPositions(positions) {
  const box = $("positions");
  if (!positions.length) {
    box.className = "empty";
    box.textContent = "no open positions";
    prev.mids = {};
    return;
  }
  box.className = "";
  box.innerHTML = "";
  positions.forEach((p) => {
    const div = document.createElement("div");
    div.className = "pos";
    const midTxt = p.mid === null ? "n/a" : p.mid.toFixed(2);
    const flashCls =
      prev.mids[p.id] === undefined ? "" :
      p.mid > prev.mids[p.id] ? "up" :
      p.mid < prev.mids[p.id] ? "down" : "";
    prev.mids[p.id] = p.mid;
    const pnlCls = p.unrealized >= 0 ? "pnl-pos" : "pnl-neg";
    const held = Math.floor(p.held_seconds / 60);
    div.innerHTML =
      `<div class="q"><div class="name">${esc(p.question)}</div>` +
      `<div class="meta">${p.outcome} · ${p.shares.toFixed(2)} sh @ ${p.avg_price.toFixed(2)} · held ${held}m</div></div>` +
      `<div class="nums"><div class="mid ${flashCls}">${midTxt}</div>` +
      `<div class="${pnlCls}">${p.unrealized >= 0 ? "+" : ""}${p.unrealized.toFixed(2)}</div></div>`;
    box.appendChild(div);
  });
}

function renderTrades(trades) {
  const list = $("trades");
  if (!trades.length) {
    list.className = "empty";
    list.innerHTML = '<li class="empty-msg">no trades yet</li>';
    return;
  }
  list.className = "";
  const sig = JSON.stringify(trades.map((t) => t.ts + t.action));
  if (list.dataset.sig === sig) return;
  list.dataset.sig = sig;
  list.innerHTML = "";
  trades.forEach((t) => {
    const li = document.createElement("li");
    const pnlHtml = t.action === "SELL"
      ? `<span class="${t.pnl >= 0 ? "t-pnl-pos" : "t-pnl-neg"}">${t.pnl >= 0 ? "+" : ""}${Number(t.pnl).toFixed(2)}</span>`
      : `<span class="t-meta">${Number(t.usd).toFixed(2)}$</span>`;
    li.innerHTML =
      `<span class="tag ${t.action.toLowerCase()}">${t.action}</span>` +
      `<span class="t-q">${esc(t.question)}</span>` +
      `<span class="t-meta">${t.outcome} @ ${Number(t.price).toFixed(2)}</span>` +
      pnlHtml +
      `<span class="t-meta">${esc(t.reason)}</span>`;
    list.appendChild(li);
  });
}

function esc(s) {
  return String(s).replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function renderBanner(day) {
  const b = $("banner");
  if (day.halted) {
    b.className = "banner halt";
    b.textContent = "DAILY LOSS HALT - all positions closed, no new entries until tomorrow";
  } else if (day.locked) {
    b.className = "banner lock";
    b.textContent = "PROFIT LOCK - daily target reached, no new entries today";
  } else {
    b.className = "banner hidden";
    b.textContent = "";
  }
}

function apply(state) {
  animateNumber($("equity"), state.equity, fmtUsd);
  animateNumber($("cash"), state.cash, fmtUsd);
  $("poscount").textContent = state.positions.length + " open";
  renderDay(state.day);
  renderPositions(state.positions);
  renderTrades(state.trades);
  renderCurve(state.curve);
  renderBanner(state.day);
  const badge = $("mode-badge");
  badge.textContent = state.mode.toUpperCase();
  badge.className = "badge" + (state.mode === "live" ? " live-mode" : "");
}

function setDot(cls, text) {
  $("dot").className = "dot " + cls;
  $("status-text").textContent = text;
}

function connect() {
  const es = new EventSource("/api/stream");
  es.onopen = () => { setDot("live", "live"); };
  es.onmessage = (e) => {
    try { apply(JSON.parse(e.data)); setDot("live", "live"); }
    catch { setDot("connecting", "parse error"); }
  };
  es.onerror = () => {
    setDot("dead", "reconnecting");
    setTimeout(connect, 3000);
    es.close();
  };
}

connect();
