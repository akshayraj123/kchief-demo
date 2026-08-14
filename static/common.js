(function sessionGate() {
  try {
    const path = (window.location && window.location.pathname) || "";
    const isLoginPage = path.indexOf("login") !== -1 || path.endsWith("/login.html");
    let hasToken = false;
    try {
      hasToken = !!(typeof localStorage !== "undefined" && localStorage && localStorage.getItem("ams_token"));
    } catch (e) { hasToken = false; }
    if (!isLoginPage && !hasToken) {
      window.location.href = "login.html";
    }
  } catch (e) { }
})();

/* Shared across all pages: top bar, alarm banner, active-alarms sidebar,
   WebSocket connection, and small render helpers. Each page's own script
   calls AMS.init() then AMS.onState(callback) to get page-specific data. */
const AMS = (() => {
  let latest = null;
  const listeners = [];
  let ws;

  // Calibration offsets are computed server-side (see /api/calibration) and
  // arrive on every state broadcast, so every page/tab always shows the
  // same, currently-persisted offset - there is no per-tab client copy to
  // go stale or reset on navigation.
  function getOffset(tag) { return (latest && latest.offsets && latest.offsets[tag]) || 0; }
  function getOffsets() { return (latest && latest.offsets) || {}; }
  async function setOffset(tag, val) {
    const offset = parseFloat(val) || 0;
    try {
      await fetch("/api/calibration", {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ tag, offset }),
      });
    } catch (e) { /* link down - will retry via the next state broadcast */ }
  }

  // Alarm inhibit store (session-only)
  const _inhibited = {};
  function setInhibit(tag, val) { _inhibited[tag] = !!val; }
  function isInhibited(tag) { return !!_inhibited[tag]; }
  function getInhibited() { return _inhibited; }

  const PRIORITY_LABEL = { CRITICAL: "HIGH", WARNING: "MEDIUM", STATUS: "LOW" };
  const PRIORITY_CLASS = { CRITICAL: "sev-high", WARNING: "sev-medium", STATUS: "sev-low" };

  function fmtValue(point) {
    if (point == null || point.value === undefined) return "--";
    if (point.type === "DI" || point.type === "DO") return point.value ? "ON" : "OFF";
    // point.value already includes the server-side calibration offset -
    // every page reads the same calibrated engineering value.
    return `${point.value.toFixed(2).replace(/\.?0+$/, '')} ${point.unit || ""}`.trim();
  }

  function alarmClassFor(tag, alarmsByTag) {
    if (isInhibited(tag)) return "inhibited";
    const a = alarmsByTag[tag];
    if (!a) return "normal";
    if (a.alarm_type === "HH") return "alarm-hh";
    if (a.alarm_type === "LL") return "alarm-ll";
    if (a.alarm_type === "H") return "alarm-h";
    if (a.alarm_type === "L") return "alarm-l";
    if (a.alarm_type === "DIGITAL") return "digital-alarm";
    return "normal";
  }

  function stateLabel(s) {
    return { ACTIVE_UNACK: "UNACK", ACTIVE_ACK: "ACKED", RTN_UNACK: "RTN-UNACK" }[s] || s;
  }

  function sevLabel(priority) { return PRIORITY_LABEL[priority] || priority; }
  function sevClass(priority) { return PRIORITY_CLASS[priority] || ""; }

  function authHeaders(extra) {
    const h = Object.assign({}, extra || {});
    const tok = localStorage.getItem("ams_token");
    if (tok) h["Authorization"] = "Bearer " + tok;
    return h;
  }

  function doLogout() {
    try {
      if (typeof localStorage !== "undefined" && localStorage) {
        localStorage.removeItem("ams_token");
        localStorage.removeItem("ams_role");
        localStorage.removeItem("ams_username");
        localStorage.removeItem("ams_login_ts");
      }
    } catch (e) { }
    window.location.href = "login.html";
  }

  function injectLogoutButton() {
    try {
      const cluster = document.querySelector("#topbar .status-cluster");
      if (!cluster) return;
      let hasToken = false;
      try {
        hasToken = !!(typeof localStorage !== "undefined" && localStorage && localStorage.getItem("ams_token"));
      } catch (e) { hasToken = false; }
      if (!hasToken) return;
      if (cluster.querySelector(".logout-pill")) return;
      const btn = document.createElement("div");
      btn.className = "pill logout-pill";
      btn.textContent = "LOGOUT";
      btn.style.cssText = "background:#e74c3c;color:#fff;font-size:11px;cursor:pointer;font-weight:700;letter-spacing:0.5px;padding:4px 10px;";
      btn.addEventListener("click", doLogout);
      cluster.appendChild(btn);
    } catch (e) { }
  }

  function ackTag(tag) {
    fetch("/api/alarms/ack", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ tag }),
    });
  }
  function ackAll() {
    fetch("/api/alarms/ack_all", {
      method: "POST",
      headers: authHeaders(),
    });
  }
  function silence() {
    fetch("/api/alarms/silence", {
      method: "POST",
      headers: authHeaders(),
    });
  }
  function unsilence() {
    fetch("/api/alarms/unsilence", {
      method: "POST",
      headers: authHeaders(),
    });
  }
  function writeDO(tag, value) {
    fetch("/api/do/write", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ tag, value }),
    });
  }

  function renderAlarmSidebar(msg) {
    const listEl = document.getElementById("alarmList");
    const countEl = document.getElementById("alarmCount");
    if (!listEl) return;

    // Filter out inhibited alarms from sidebar
    const visibleAlarms = msg.alarms.filter(a => !isInhibited(a.tag));
    countEl.textContent = visibleAlarms.length;
    if (visibleAlarms.length === 0) {
      listEl.innerHTML = `<div class="empty-note">No active alarms</div>`;
    } else {
      listEl.innerHTML = "";
      for (const a of visibleAlarms) {
        const div = document.createElement("div");
        div.className = `alarm-item ${a.priority === "CRITICAL" ? "crit" : a.priority === "WARNING" ? "warn" : "low"}`;
        const time = new Date(a.active_ts).toLocaleTimeString("en-GB");
        div.innerHTML = `
          <div class="row1"><span class="tag">${a.tag}</span><span>${time}</span></div>
          <div class="desc">${a.description} &mdash; ${a.alarm_type} (${a.value})</div>
          <div class="row3">
            <span class="sev-chip ${sevClass(a.priority)}">${sevLabel(a.priority)}</span>
            <span class="state-tag state-${a.state}">${stateLabel(a.state)}</span>
            ${a.state !== "ACTIVE_ACK" ? `<button class="ack-btn" data-tag="${a.tag}">ACK</button>` : ""}
          </div>`;
        listEl.appendChild(div);
      }
      listEl.querySelectorAll(".ack-btn").forEach((btn) => {
        btn.addEventListener("click", () => ackTag(btn.dataset.tag));
      });
    }

    const banner = document.getElementById("alarmBanner");
    const bannerText = document.getElementById("alarmBannerText");
    if (!banner) return;
    const unacked = visibleAlarms.filter(a => a.state !== "ACTIVE_ACK");
    if (unacked.length > 0 && !msg.silenced) {
      banner.classList.remove("hidden");
      bannerText.textContent = `\uD83D\uDD14 ${unacked.length} UNACKNOWLEDGED ALARM(S)`;
    } else if (unacked.length > 0 && msg.silenced) {
      banner.classList.remove("hidden");
      bannerText.textContent = `\uD83D\uDD15 ALARM (SILENCED) \u2013 acknowledgement still required`;
    } else {
      banner.classList.add("hidden");
    }
  }

  function renderTopBar(msg) {
    const conn = document.getElementById("connIndicator");
    const overall = document.getElementById("overallStatus");
    if (conn) {
      conn.textContent = `MODBUS LINK: ${msg.io.connected ? "UP" : "DOWN"}`;
      conn.className = "pill " + (msg.io.connected ? "pill-green" : "pill-red");
    }
    if (overall) {
      const visibleAlarms = msg.alarms.filter(a => !isInhibited(a.tag));
      const critical = visibleAlarms.some(a => a.priority === "CRITICAL" && a.state !== "ACTIVE_ACK");
      if (visibleAlarms.length === 0) {
        overall.textContent = "NORMAL";
        overall.className = "pill pill-green";
      } else if (visibleAlarms.some(a => a.state !== "ACTIVE_ACK")) {
        overall.textContent = "ALARM";
        overall.className = "pill " + (critical ? "pill-red" : "pill-amber");
      } else {
        overall.textContent = "ACKED";
        overall.className = "pill pill-amber";
      }
    }
  }

  function pointsByTag(io) {
    const map = {};
    for (const mod of io.modules) {
      for (const p of mod.points) {
        if (p.tag) map[p.tag] = p;
      }
    }
    return map;
  }

  function handleMessage(msg) {
    latest = msg;
    msg.alarmsByTag = {};
    for (const a of msg.alarms) msg.alarmsByTag[a.tag] = a;
    msg.pointsByTag = pointsByTag(msg.io);

    renderTopBar(msg);
    renderAlarmSidebar(msg);
    for (const cb of listeners) cb(msg);
  }

  function connect() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.onmessage = (evt) => {
      const msg = JSON.parse(evt.data);
      if (msg.type === "state") handleMessage(msg);
    };
    ws.onclose = () => {
      const conn = document.getElementById("connIndicator");
      if (conn) {
        conn.textContent = "MODBUS LINK: --";
        conn.className = "pill pill-grey";
      }
      setTimeout(connect, 2000);
    };
    ws.onerror = () => ws.close();
  }

  function tickClock() {
    const clockEl = document.getElementById("clock");
    if (clockEl) clockEl.textContent = new Date().toLocaleTimeString("en-GB");
  }

  // Mark active nav link based on current page
  function markActiveNav() {
    const page = location.pathname.replace(/^\//, "") || "index.html";
    document.querySelectorAll("#mainNav .nav-link").forEach(a => {
      const href = a.getAttribute("href").replace(/^\//, "");
      a.classList.toggle("active", href === page);
    });
  }

  // Navigate on nav-link click (single-page behaviour already handled by href, but keep active state)
  function bindNavLinks() {
    document.querySelectorAll("#mainNav .nav-link").forEach(a => {
      a.addEventListener("click", () => {
        document.querySelectorAll("#mainNav .nav-link").forEach(l => l.classList.remove("active"));
        a.classList.add("active");
      });
    });
  }

  function bindHotkeys() {
    function isF11(e) {
      return e.key === "F11" || e.code === "F11" || e.keyCode === 122;
    }
    function isF12(e) {
      return e.key === "F12" || e.code === "F12" || e.keyCode === 123;
    }
    function killEvent(e) {
      e.stopImmediatePropagation();
      e.stopPropagation();
      e.preventDefault();
      return false;
    }
    function handleKey(e) {
      const tag = (e.target.tagName || "").toLowerCase();
      if (tag === "input" || tag === "select" || tag === "textarea") return;
      if (isF11(e)) { silence(); killEvent(e); return false; }
      if (isF12(e)) { ackAll(); killEvent(e); return false; }
    }
    window.addEventListener("keydown", handleKey, true);
    window.addEventListener("keypress", handleKey, true);
  }

  function init() {
    injectLogoutButton();
    const ackAllBtn = document.getElementById("ackAllBtn");
    const silenceBtn = document.getElementById("silenceBtn");
    if (ackAllBtn) ackAllBtn.addEventListener("click", ackAll);
    if (silenceBtn) silenceBtn.addEventListener("click", silence);
    bindHotkeys();
    markActiveNav();
    bindNavLinks();
    setInterval(tickClock, 1000);
    tickClock();
    connect();
  }

  /* ---------------- Charts & gauges (dependency-free inline SVG) ---------------- */

  function gaugeBar(point) {
    if (!point || point.value === undefined || point.type !== "AI") return "";
    const lim = point.alarm || {};
    const adjVal = point.value; // already calibrated server-side
    const vals = [adjVal, lim.HH, lim.H, lim.L, lim.LL].filter(v => v !== null && v !== undefined);
    if (vals.length === 0) return "";
    let lo = Math.min(...vals), hi = Math.max(...vals);
    const pad = (hi - lo) * 0.25 || Math.abs(hi || 1) * 0.25 || 1;
    lo -= pad; hi += pad;
    const pct = (v) => Math.max(0, Math.min(100, ((v - lo) / (hi - lo)) * 100));
    const cls = point._cls || "normal";
    const markers = [];
    if (lim.LL !== null && lim.LL !== undefined) markers.push(`<div class="gz-mark gz-mark-crit" style="left:${pct(lim.LL)}%"></div>`);
    if (lim.L !== null && lim.L !== undefined) markers.push(`<div class="gz-mark gz-mark-warn" style="left:${pct(lim.L)}%"></div>`);
    if (lim.H !== null && lim.H !== undefined) markers.push(`<div class="gz-mark gz-mark-warn" style="left:${pct(lim.H)}%"></div>`);
    if (lim.HH !== null && lim.HH !== undefined) markers.push(`<div class="gz-mark gz-mark-crit" style="left:${pct(lim.HH)}%"></div>`);
    return `<div class="gauge-bar">
      <div class="gauge-track">
        ${markers.join("")}
        <div class="gauge-fill ${cls}" style="width:${pct(adjVal)}%"></div>
        <div class="gauge-needle" style="left:${pct(adjVal)}%"></div>
      </div>
    </div>`;
  }

  function barChart(data, opts) {
    opts = opts || {};
    const w = opts.width || 260, h = opts.height || 120, padB = 22, padT = 10;
    const max = Math.max(1, ...data.map(d => d.value));
    const bw = (w / data.length) * 0.55;
    const gap = (w / data.length);
    let bars = "", labels = "";
    data.forEach((d, i) => {
      const bh = ((h - padB - padT) * d.value) / max;
      const x = i * gap + (gap - bw) / 2;
      const y = h - padB - bh;
      bars += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" rx="2" fill="${d.color || "#3fa7ff"}"/>`;
      bars += `<text x="${(x + bw/2).toFixed(1)}" y="${(y - 4).toFixed(1)}" text-anchor="middle" font-size="11" font-weight="700" fill="${d.color || "#3fa7ff"}">${d.value}</text>`;
      labels += `<text x="${(x + bw/2).toFixed(1)}" y="${h - 6}" text-anchor="middle" font-size="10" fill="#7e93b0">${d.label}</text>`;
    });
    return `<svg viewBox="0 0 ${w} ${h}" class="ams-chart">${bars}${labels}</svg>`;
  }

  function lineChart(values, opts) {
    opts = opts || {};
    const w = opts.width || 260, h = opts.height || 70, pad = 6;
    if (!values.length) return "";
    const max = Math.max(...values), min = Math.min(...values);
    const range = (max - min) || 1;
    const step = (w - pad * 2) / Math.max(1, values.length - 1);
    const pts = values.map((v, i) => {
      const x = pad + i * step;
      const y = h - pad - ((v - min) / range) * (h - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");
    const color = opts.color || "#3fa7ff";
    return `<svg viewBox="0 0 ${w} ${h}" class="ams-chart">
      <polyline points="${pts}" fill="none" stroke="${color}" stroke-width="2"/>
    </svg>`;
  }

  function svgTankRect(x, y, w, h, lines, cls) {
    const strokeMap = { "alarm-hh": "#e74c3c", "alarm-ll": "#e74c3c", "digital-alarm": "#e74c3c", "alarm-h": "#f5b301", "alarm-l": "#f5b301", normal: "#2ecc71" };
    const fillMap = { "alarm-hh": "#3a1414", "alarm-ll": "#3a1414", "digital-alarm": "#3a1414", "alarm-h": "#3a2c05", "alarm-l": "#3a2c05", normal: "#16283f" };
    const stroke = strokeMap[cls] || "#2a3d55";
    const fill = fillMap[cls] || "#16283f";
    const cx = x + w / 2, cy = y + h / 2;
    const startY = cy - ((lines.length - 1) * 7);
    const textLines = lines.map((t, i) =>
      `<text x="${cx}" y="${(startY + i * 14).toFixed(1)}" text-anchor="middle" font-size="11" font-weight="${i === 0 ? 700 : 400}" fill="${i === 0 ? "#eef4fb" : "#9db2cc"}">${t}</text>`
    ).join("");
    return `<g><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="4" fill="${fill}" stroke="${stroke}" stroke-width="2"/>${textLines}</g>`;
  }

  const ICONS = {
    engine: `<svg viewBox="0 0 48 48"><rect x="6" y="18" width="30" height="16" rx="2"/><rect x="10" y="10" width="6" height="9" rx="1"/><rect x="19" y="10" width="6" height="9" rx="1"/><rect x="28" y="10" width="6" height="9" rx="1"/><circle cx="39" cy="26" r="7"/><circle cx="39" cy="26" r="2.4" class="ico-cut"/></svg>`,
    generator: `<svg viewBox="0 0 48 48"><circle cx="18" cy="24" r="12"/><path d="M14 24a4 4 0 0 1 8 0 4 4 0 0 1-8 0" class="ico-cut"/><rect x="30" y="18" width="12" height="12" rx="2"/><text x="36" y="27" font-size="9" text-anchor="middle" class="ico-cut" font-weight="700">G</text></svg>`,
    boiler: `<svg viewBox="0 0 48 48"><rect x="14" y="8" width="20" height="32" rx="6"/><rect x="19" y="2" width="10" height="8" rx="2"/><path d="M20 40v4M28 40v4" stroke-width="3" fill="none" class="ico-stroke"/></svg>`,
    igg: `<svg viewBox="0 0 48 48"><rect x="8" y="20" width="14" height="18" rx="2"/><circle cx="15" cy="14" r="6"/><path d="M26 30h14M26 24h10M26 36h8" stroke-width="3" fill="none" class="ico-stroke"/></svg>`,
    fire: `<svg viewBox="0 0 48 48"><path d="M24 4c4 8-6 10-6 18a10 10 0 0 0 20 0c0-6-4-8-4-14-4 4-2 8-6 6-3-2 0-6-4-10z"/></svg>`,
    bilge: `<svg viewBox="0 0 48 48"><path d="M6 30q6-8 12 0t12 0 12 0" fill="none" stroke-width="3" class="ico-stroke"/><path d="M6 38q6-8 12 0t12 0 12 0" fill="none" stroke-width="3" class="ico-stroke"/><circle cx="24" cy="14" r="7"/></svg>`,
    door: `<svg viewBox="0 0 48 48"><rect x="10" y="6" width="28" height="36" rx="2" fill="none" stroke-width="3" class="ico-stroke"/><circle cx="31" cy="24" r="2.2"/><circle cx="24" cy="24" r="16" fill="none" stroke-width="2" class="ico-stroke ico-dim"/></svg>`,
    nav: `<svg viewBox="0 0 48 48"><circle cx="24" cy="24" r="18" fill="none" stroke-width="3" class="ico-stroke"/><path d="M24 10l6 16-6-4-6 4z"/></svg>`,
    tank: `<svg viewBox="0 0 48 48"><rect x="10" y="8" width="28" height="32" rx="3" fill="none" stroke-width="3" class="ico-stroke"/><rect x="13" y="24" width="22" height="13"/></svg>`,
    settings: `<svg viewBox="0 0 48 48"><circle cx="24" cy="24" r="7"/><path d="M24 4v6M24 38v6M4 24h6M38 24h6M9.5 9.5l4.2 4.2M34.3 34.3l4.2 4.2M9.5 38.5l4.2-4.2M34.3 13.7l4.2-4.2" stroke-width="3" class="ico-stroke"/></svg>`,
    alarm: `<svg viewBox="0 0 48 48"><path d="M24 4a14 14 0 0 0-14 14v8l-4 8h36l-4-8v-8A14 14 0 0 0 24 4z"/><circle cx="24" cy="40" r="4"/></svg>`,
    pump: `<svg viewBox="0 0 48 48"><circle cx="20" cy="24" r="11"/><path d="M31 24h11M38 18l4 6-4 6" fill="none" stroke-width="3" class="ico-stroke"/></svg>`,
  };
  function icon(name) { return `<span class="mi-icon">${ICONS[name] || ICONS.settings}</span>`; }

  return {
    init,
    onState: (cb) => listeners.push(cb),
    getLatest: () => latest,
    fmtValue,
    alarmClassFor,
    stateLabel,
    sevLabel,
    sevClass,
    ackTag,
    ackAll,
    silence,
    unsilence,
    writeDO,
    gaugeBar,
    barChart,
    lineChart,
    svgTankRect,
    icon,
    setOffset,
    getOffset,
    getOffsets,
    setInhibit,
    isInhibited,
    getInhibited,
  };
})();
