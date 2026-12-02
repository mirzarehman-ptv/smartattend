/* SmartAttend front end. Plain JavaScript, no build step, works offline. */
(() => {
  "use strict";

  // ------------------------------------------------------------ helpers
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const qs = (o) => Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const parseD = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
  const isoD = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const nice = (s) => { const d = parseD(s); return `${d.toLocaleDateString("en-GB", { weekday: "long" })}, ${d.getDate()} ${MONTHS[d.getMonth()]}`; };
  const short = (s) => { const d = parseD(s); return `${d.getDate()} ${MONTHS[d.getMonth()]}`; };
  const hm = (m) => `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m`;
  const initials = (n) => n.split(" ").map((x) => x[0]).slice(0, 2).join("");

  const STATUS = {
    present: { label: "Present", color: "var(--present)" },
    late: { label: "Late", color: "var(--late)" },
    absent: { label: "Not marked", color: "var(--absent)" },
    leave: { label: "Leave", color: "var(--leave)" },
    holiday: { label: "Holiday", color: "var(--holiday)" },
    off: { label: "Off", color: "var(--off)" },
    pending: { label: "Not yet", color: "var(--pending)" },
  };
  const FLAGS = { missing_out: "No punch-out", early_out: "Left early", overtime: "Overtime", extra_day: "Worked on off day", leave_but_present: "Leave + present", half_day: "Half day", on_duty: "On duty", short_leave: "Short leave" };
  const pill = (s) => `<span class="status st-${s}"><span class="dot" style="background:${STATUS[s].color}"></span>${STATUS[s].label}</span>`;

  const I = (p) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
  const ICON = {
    dash: I('<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>'),
    register: I('<path d="M8 6h12M8 12h12M8 18h12"/><path d="M3.5 6h.01M3.5 12h.01M3.5 18h.01"/>'),
    month: I('<rect x="3" y="4.5" width="18" height="16" rx="2"/><path d="M3 9.5h18M8 3v3M16 3v3"/>'),
    people: I('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.4 3.4-5.5 6.5-5.5s5.7 2.1 6.5 5.5"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.8c1.8.8 3 2.6 3.5 5.2"/>'),
    device: I('<rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M9.5 9a3.5 3.5 0 0 1 5 0M8 12.5a6 6 0 0 0 8 0M10.5 17h3"/>'),
    spark: I('<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>'),
    gear: I('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>'),
    moon: I('<path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11z"/>'),
    sun: I('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
    xls: I('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 12l4 5M13 12l-4 5"/>'),
    pdf: I('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>'),
    left: I('<path d="M15 18l-6-6 6-6"/>'),
    right: I('<path d="M9 18l6-6-6-6"/>'),
    x: I('<path d="M6 6l12 12M18 6L6 18"/>'),
    send: I('<path d="M4 12l16-8-6 16-2.5-6.5z"/>'),
    search: I('<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>'),
    edit: I('<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>'),
    leave: I('<path d="M5 20c0-8 5-14 15-15-1 10-7 15-15 15z"/><path d="M5 20l7-7"/>'),
    clock: I('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
    down: I('<path d="M6 9l6 6 6-6"/>'),
    bell: I('<path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15z"/><path d="M10 20a2 2 0 0 0 4 0"/>'),
    lock: I('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>'),
    check: I('<path d="M5 12.5l4.5 4.5L19 7.5"/>'),
    plus: I('<path d="M12 5v14M5 12h14"/>'),
    swap: I('<path d="M7 7h11l-3-3M17 17H6l3 3"/>'),
    clip: I('<path d="M20 11.5l-7.8 7.8a5 5 0 0 1-7.1-7.1L13 4.3a3.3 3.3 0 0 1 4.7 4.7l-7.8 7.8a1.7 1.7 0 0 1-2.4-2.4l7-7"/>').replace('<svg', '<svg width="14" height="14" style="vertical-align:-2px;margin-right:4px"'),
  };

  async function api(path, opts = {}) {
    const r = await fetch(path, { credentials: "same-origin", headers: { "Content-Type": "application/json" }, ...opts });
    if (r.status === 401 && !path.endsWith("/login")) { state.me = null; renderLogin(); throw new Error("signed out"); }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || `Request failed (${r.status})`);
    return j;
  }
  function toast(msg) {
    const t = document.createElement("div");
    t.className = "toast"; t.textContent = msg; document.body.appendChild(t);
    setTimeout(() => t.remove(), 2600);
  }
  function download(url) {
    const a = document.createElement("a"); a.href = url; a.download = ""; document.body.appendChild(a); a.click(); a.remove();
    toast("Preparing download");
  }

  // ------------------------------------------------------------ state & routing
  const state = { me: null, meta: null, insightsCache: {} };
  function route() {
    const h = location.hash.replace(/^#\/?/, "") || "dashboard";
    const [path, query] = h.split("?");
    const params = Object.fromEntries(new URLSearchParams(query || ""));
    const parts = path.split("/");
    return { name: parts[0], id: parts[1], params };
  }
  function go(name, params = {}, id) {
    const q = qs(params);
    location.hash = `#/${name}${id ? "/" + id : ""}${q ? "?" + q : ""}`;
  }
  const setParam = (patch) => { const r = route(); go(r.name, { ...r.params, ...patch }, r.id); };

  // ------------------------------------------------------------ login
  function renderLogin(err = "") {
    const rings = [120, 190, 260, 330, 400].map((r, i) => `<circle cx="320" cy="320" r="${r}" stroke-width="1" opacity="${0.22 - i * 0.035}" stroke-dasharray="${i % 2 ? "2 6" : "none"}"/>`).join("");
    $("#app").innerHTML = `
      <div class="login">
        <section class="login-art">
          <svg class="rings" viewBox="0 0 640 640" aria-hidden="true">${rings}</svg>
          <div class="emblem" role="img" aria-label="PTV Network"></div>
          <h1>Attendance across the PTV network</h1>
          <p>Every station and every ZKTeco device on one screen: who is in, who is running late, which device has gone quiet, and what needs a second look.</p>
        </section>
        <section class="login-form">
          <form id="loginForm" novalidate>
            <h2>Sign in</h2>
            <p class="lead">Use your attendance system account.</p>
            <label class="field">Username<input class="input" name="username" autocomplete="username" required autofocus></label>
            <label class="field">Password<input class="input" name="password" type="password" autocomplete="current-password" required></label>
            <div class="err" role="alert">${esc(err)}</div>
            <button class="btn btn-primary" type="submit">Sign in</button>
            <div class="hint">Demo accounts: <b>admin</b> / admin123 (all stations) and <b>lahore</b> / lahore123 (Lahore only).</div>
          </form>
        </section>
      </div>`;
    $("#loginForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      if (!f.get("username") || !f.get("password")) { $(".err").textContent = "Enter your username and password."; return; }
      try {
        state.me = await api("/api/login", { method: "POST", body: JSON.stringify(Object.fromEntries(f)) });
        await boot();
      } catch (ex) { $(".err").textContent = ex.message; }
    });
  }

  // ------------------------------------------------------------ shell
  const NAV = [
    ["dashboard", "Overview", ICON.dash],
    ["attendance", "Attendance", ICON.search],
    ["monthly", "Monthly", ICON.month],
    ["report", "Station report", ICON.pdf],
    ["employees", "Employees", ICON.people],
    ["requests", "Amendments", ICON.edit],
  ];
  const PLANNING = [
    ["leave", "Leave balances", "Used and remaining leave per person", ICON.leave],
    ["shifts", "Shifts and roster", "Shift timings and monthly rosters", ICON.clock],
    ["holidays", "Gazetted holidays", "Holidays by station", ICON.month],
    ["devices", "Devices", "ZKTeco units and their status", ICON.device],
  ];
  const can = (p) => !!(state.me && state.me.perms.includes(p));
  const isLight = () => document.documentElement.dataset.theme === "light";
  let clockTimer = null, noteTimer = null;
  function renderShell() {
    const m = state.me;
    $("#app").innerHTML = `
      <header class="topbar">
        <a class="brand" href="#/dashboard" aria-label="SmartAttend home"><span class="logo" aria-hidden="true"></span>
          <span><span class="brand-name">SmartAttend</span><span class="brand-sub" style="display:block">PTV Network</span></span></a>
        <span class="brand-sep"></span>
        <nav class="nav" aria-label="Main">
          ${NAV.map(([k, l, ic]) => `<a href="#/${k}" data-nav="${k}" title="${l}">${ic}<span>${l}</span>${k === "requests" ? `<span class="badge" id="reqBadge" hidden></span>` : ""}</a>`).join("")}
          <div class="nav-drop"><button type="button" id="planBtn" data-navgroup="planning" aria-haspopup="true" aria-expanded="false">${ICON.clock}<span>Planning</span>${ICON.down}</button></div>
        </nav>
        <div class="top-right">
          ${m.mode === "demo" ? `<span class="demo-pill" title="Showing sample data. Connect the Biometric database in Settings.">Demo data</span>` : ""}
          <div class="clock" aria-hidden="true"><b id="clk"></b><span id="clkd"></span></div>
          <div class="gsearch" role="search">
            <span class="gs-icon" aria-hidden="true">${ICON.search}</span>
            <input class="input" id="gsIn" type="search" placeholder="Name or PNo" aria-label="Search staff by name or personal number" autocomplete="off" aria-expanded="false" aria-controls="gsPanel">
            <kbd>/</kbd>
          </div>
          <button class="btn ask-btn" type="button" data-ask>${ICON.spark}<span class="ask-label">Ask about attendance</span><kbd>Ctrl K</kbd></button>
          <button class="btn btn-icon btn-ghost bell" type="button" id="bellBtn" aria-label="Notifications">${ICON.bell}<span class="badge" id="bellBadge" hidden></span></button>
          <button class="user-chip" type="button" id="userBtn" aria-haspopup="menu" aria-expanded="false"><span class="av">${esc(initials(m.name || "U"))}</span><span class="nm">${esc(m.name)}<small>${esc(m.role_name)} · ${m.center_name ? esc(m.center_name) : "All stations"}</small></span></button>
        </div>
      </header>
      <div class="page"><div class="page-head"><div><h1 id="title"></h1><div class="lead" id="lead"></div></div><div class="tools" id="tools"></div></div><main id="view" tabindex="-1"></main></div>`;
    $$("[data-ask]").forEach((b) => b.addEventListener("click", (e) => { e.preventDefault(); openAssistant(); }));
    const closeAll = () => { $$(".menu,.drop,.notes").forEach((x) => x.remove()); $$("[aria-expanded]").forEach((x) => x.setAttribute("aria-expanded", "false")); };
    $("#planBtn").onclick = (e) => {
      e.stopPropagation();
      const open = $(".drop"); closeAll(); if (open) return;
      const d = document.createElement("div"); d.className = "drop"; d.setAttribute("role", "menu");
      d.innerHTML = PLANNING.map(([k, l, s, ic]) => `<a role="menuitem" href="#/${k}">${ic}<span>${l}<small>${s}</small></span></a>`).join("");
      $("#planBtn").parentElement.appendChild(d); $("#planBtn").setAttribute("aria-expanded", "true");
      d.querySelector("a").focus(); d.addEventListener("click", closeAll);
    };
    $("#userBtn").onclick = (e) => {
      e.stopPropagation();
      const open = $(".menu"); closeAll(); if (open) return;
      const mn = document.createElement("div"); mn.className = "menu"; mn.setAttribute("role", "menu");
      mn.innerHTML = `${can("users") ? `<a role="menuitem" href="#/users">${ICON.people}Users and roles</a>` : ""}
        ${can("audit") ? `<a role="menuitem" href="#/audit">${ICON.register}Audit log</a>` : ""}
        ${can("settings") ? `<a role="menuitem" href="#/settings">${ICON.gear}Settings</a>` : ""}
        <button role="menuitem" type="button" id="mPw">${ICON.lock}Change password</button>
        <button role="menuitem" type="button" id="mTheme">${isLight() ? ICON.moon : ICON.sun}${isLight() ? "Dark theme" : "Light theme"}</button>
        <button role="menuitem" type="button" id="mOut">${ICON.x}Sign out</button>`;
      document.body.appendChild(mn); $("#userBtn").setAttribute("aria-expanded", "true");
      mn.querySelector("a,button").focus();
      $("#mTheme").onclick = () => {
        const t = isLight() ? "dark" : "light";
        document.documentElement.dataset.theme = t;
        try { localStorage.setItem("sa-theme", t); } catch (er) {}
        closeAll(); render();
      };
      $("#mPw").onclick = () => { closeAll(); passwordModal(); };
      $("#mOut").onclick = async () => { closeAll(); await api("/api/logout", { method: "POST" }); state.me = null; renderLogin(); };
      mn.addEventListener("click", (ev) => ev.target.closest("a") && closeAll());
    };
    $("#bellBtn").onclick = async (e) => {
      e.stopPropagation();
      const open = $(".notes"); closeAll(); if (open) return;
      const n = document.createElement("div"); n.className = "notes"; n.setAttribute("role", "dialog"); n.setAttribute("aria-label", "Notifications");
      document.body.appendChild(n);
      const draw = async () => {
        const list = await api("/api/notifications").catch(() => []);
        setBell(list.length);
        n.innerHTML = `<div class="nh"><b>Notifications</b>${list.length ? `<button class="btn btn-ghost" style="margin-left:auto;height:28px" id="nAll">Mark all read</button>` : ""}</div>
          ${list.length ? list.map((x) => `<div class="ni"><span>${esc(x.msg)}</span><small>${esc(x.from || "")} · ${esc(x.at)}</small><button class="btn btn-icon btn-ghost" data-ack="${x.id}" aria-label="Mark read">${ICON.check}</button></div>`).join("") : `<div class="empty">No new notifications.</div>`}`;
        $$("[data-ack]", n).forEach((b) => b.onclick = async (ev) => { ev.stopPropagation(); await api(`/api/notifications/${b.dataset.ack}/read`, { method: "POST" }); draw(); });
        const all = $("#nAll", n); if (all) all.onclick = async (ev) => { ev.stopPropagation(); await api("/api/notifications/all/read", { method: "POST" }); draw(); };
      };
      n.addEventListener("click", (ev) => ev.stopPropagation());
      draw();
    };
    document.addEventListener("click", (e) => { if (!e.target.closest(".menu,.drop,.notes,.modal-back")) closeAll(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeAll(); });
    wireGlobalSearch();
    const tick = () => {
      const n = new Date(), c = $("#clk"); if (!c) return;
      c.textContent = n.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      $("#clkd").textContent = n.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
    };
    clearInterval(clockTimer); tick(); clockTimer = setInterval(tick, 1000);
    const poll = async () => {
      const list = await api("/api/notifications").catch(() => null); if (list) setBell(list.length);
      const pend = await api("/api/requests?status=pending").catch(() => null);
      if (pend) { const k = pend.rows.filter((x) => x.can_decide).length, b = $("#reqBadge"); if (b) { b.hidden = !k; b.textContent = k; } }
    };
    clearInterval(noteTimer); poll(); noteTimer = setInterval(poll, 60000);
  }
  // ------------------------------------------------------------ search box in the top bar
  function wireGlobalSearch() {
    const inp = $("#gsIn"); if (!inp) return;
    let panel = null, rows = [], sel = -1, t, date = null;
    const pageDate = () => { const r = route(); return r.params.date || (r.name === "employee" ? null : null) || state.meta.latest_date; };
    const close = () => { if (panel) panel.remove(); panel = null; inp.setAttribute("aria-expanded", "false"); };
    const statusLine = (x) => {
      if (x.status === "late") return `<span class="status st-late">Late</span> <b>${x.in}</b> <span class="muted">(${x.late_min} min after ${x.shift_start})</span>${x.out ? ` <span class="muted">· out ${x.out}</span>` : ""}`;
      if (x.status === "present") return `<span class="status st-present">Present</span> <b>${x.in}</b>${x.out ? ` <span class="muted">– ${x.out}</span>` : ` <span class="muted">· no punch-out</span>`}`;
      if (x.status === "absent") return `<span class="status st-absent">Not marked</span> <span class="muted">no punch, no leave</span>`;
      if (x.status === "leave") return `<span class="status st-leave">${esc(x.leave_type || "Leave")}</span>`;
      if (x.status === "holiday") return `<span class="status st-holiday">Holiday</span> <span class="muted">${esc(x.holiday || "")}</span>`;
      return pill(x.status);
    };
    const draw = (data) => {
      if (!panel) {
        panel = document.createElement("div"); panel.className = "gs-panel"; panel.id = "gsPanel"; panel.setAttribute("role", "listbox");
        inp.parentElement.appendChild(panel); inp.setAttribute("aria-expanded", "true");
        panel.addEventListener("mousedown", (e) => { if (!e.target.closest("input")) e.preventDefault(); });
      }
      rows = data.rows; sel = rows.length ? 0 : -1;
      panel.innerHTML = `<div class="gs-head"><span>Attendance on</span><input class="input" type="date" id="gsDate" value="${data.date}" max="${state.meta.today}" aria-label="Date"></div>
        ${rows.length ? rows.map((x, i) => `<button type="button" class="gs-row" role="option" data-i="${i}" aria-selected="${i === sel}">
            <span class="gs-who"><b>${esc(x.name)}</b><small>${x.pno} · ${esc(x.title || "")} · ${esc(x.center_name)} / ${esc(x.dept_name)}</small></span>
            <span class="gs-st">${statusLine(x)}</span></button>`).join("")
          : `<div class="empty" style="padding:18px">No one matches “${esc(inp.value)}”.</div>`}
        ${data.total > rows.length ? `<a class="gs-all" href="#/attendance?${qs({ date: data.date, q: inp.value.trim() })}">See all ${data.total} matches in the daily register</a>` : rows.length ? `<a class="gs-all" href="#/attendance?${qs({ date: data.date, q: inp.value.trim() })}">Open in the daily register</a>` : ""}`;
      $$(".gs-row", panel).forEach((b) => { b.onclick = () => pick(+b.dataset.i); b.onmouseenter = () => mark(+b.dataset.i); });
      $("#gsDate", panel).onchange = (e) => { date = e.target.value; run(); };
      const all = $(".gs-all", panel); if (all) all.onclick = () => { close(); inp.blur(); };
    };
    const mark = (i) => { sel = i; $$(".gs-row", panel).forEach((b, j) => b.setAttribute("aria-selected", j === i)); };
    const pick = (i) => { const x = rows[i]; if (!x) return; const d = date || pageDate(); close(); inp.value = ""; inp.blur(); go("employee", { month: d.slice(0, 7) }, x.pno); };
    const run = async () => {
      const q = inp.value.trim();
      if (!q) { close(); return; }
      const data = await api(`/api/search?${qs({ q, date: date || pageDate() })}`).catch(() => null);
      if (data && inp.value.trim() === q) draw(data);
    };
    inp.addEventListener("input", () => { clearTimeout(t); t = setTimeout(run, 220); });
    inp.addEventListener("focus", () => { date = null; if (inp.value.trim()) run(); });
    inp.addEventListener("blur", () => setTimeout(() => { if (!panel || !panel.contains(document.activeElement)) close(); }, 150));
    inp.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { close(); inp.blur(); }
      else if (e.key === "ArrowDown" && rows.length) { e.preventDefault(); mark(Math.min(rows.length - 1, sel + 1)); }
      else if (e.key === "ArrowUp" && rows.length) { e.preventDefault(); mark(Math.max(0, sel - 1)); }
      else if (e.key === "Enter") { e.preventDefault(); if (sel >= 0 && rows.length) pick(sel); else if (inp.value.trim()) { const q = inp.value.trim(); close(); inp.blur(); go("attendance", { date: date || pageDate(), q }); } }
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !e.target.closest("input,textarea,select") && $("#gsIn")) { e.preventDefault(); $("#gsIn").focus(); }
  });

  function setBell(n) { const b = $("#bellBadge"); if (b) { b.hidden = !n; b.textContent = n > 99 ? "99+" : n; } }

  function stationSelect(val, all = true) {
    if (state.me.center) return "";
    return `<select class="select" id="fCenter" aria-label="Station">${all ? `<option value="">All stations</option>` : ""}${state.meta.centers.map((c) => `<option value="${c.id}" ${String(c.id) === String(val) ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select>`;
  }
  function dateNav(d) {
    return `<button class="btn btn-icon" type="button" id="dPrev" aria-label="Previous day">${ICON.left}</button>
      <input class="input" type="date" id="fDate" value="${d}" max="${state.meta.today}" aria-label="Date">
      <button class="btn btn-icon" type="button" id="dNext" aria-label="Next day" ${d >= state.meta.today ? "disabled" : ""}>${ICON.right}</button>`;
  }
  function wireDateNav(d) {
    const shift = (n) => { const x = parseD(d); x.setDate(x.getDate() + n); setParam({ date: isoD(x), page: "" }); };
    $("#dPrev").onclick = () => shift(-1);
    $("#dNext").onclick = () => shift(1);
    $("#fDate").onchange = (e) => e.target.value && setParam({ date: e.target.value, page: "" });
    const c = $("#fCenter"); if (c) c.onchange = (e) => setParam({ center: e.target.value, dept: "", page: "" });
  }

  // ------------------------------------------------------------ small visuals
  function ring(pct, size = 64, w = 6, color) {
    const r = (size - w) / 2, c = 2 * Math.PI * r, p = pct == null ? 0 : Math.max(0, Math.min(100, pct));
    const col = color || (pct == null ? "#5E7A70" : p >= 90 ? "#66D19E" : p >= 80 ? "#F2B84B" : "#F08A7E");
    return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" aria-hidden="true">
      <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="rgba(255,255,255,.1)" stroke-width="${w}"/>
      <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="${col}" stroke-width="${w}" stroke-linecap="round"
        stroke-dasharray="${(c * p) / 100} ${c}" transform="rotate(-90 ${size / 2} ${size / 2})"/>
      ${size > 40 ? `<text x="50%" y="50%" text-anchor="middle" dominant-baseline="central" fill="#fff" font-size="${size / 4.2}" font-weight="650">${pct == null ? "–" : Math.round(pct) + "%"}</text>` : ""}
    </svg>`;
  }

  function lineChart(el, points, series, opts = {}) {
    // drawn at the container's real width so text stays the same size on any screen
    const W = Math.max(360, Math.round(el.clientWidth || 640)), H = Math.min(opts.h || 210, 420), P = { l: 34, r: 10, t: 10, b: 24 };
    const vals = points.flatMap((p) => series.map((s) => p[s.key])).filter((v) => v != null);
    const lo = opts.min ?? Math.max(0, Math.floor((Math.min(...vals) - 5) / 10) * 10), hi = opts.max ?? 100;
    const x = (i) => P.l + (i * (W - P.l - P.r)) / Math.max(1, points.length - 1);
    const y = (v) => P.t + (H - P.t - P.b) * (1 - (v - lo) / (hi - lo || 1));
    const ticks = [lo, lo + (hi - lo) / 2, hi];
    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opts.label || "Chart")}">`;
    ticks.forEach((t) => { svg += `<line class="grid" x1="${P.l}" x2="${W - P.r}" y1="${y(t)}" y2="${y(t)}"/><text class="axis" x="${P.l - 6}" y="${y(t)}" text-anchor="end" dominant-baseline="central">${Math.round(t)}%</text>`; });
    points.forEach((p, i) => { if (i % Math.ceil(points.length / 6) === 0 || i === points.length - 1) svg += `<text class="axis" x="${x(i)}" y="${H - 6}" text-anchor="middle">${short(p.date)}</text>`; });
    series.forEach((s) => {
      let d = "", pen = false;
      points.forEach((p, i) => { const v = p[s.key]; if (v == null) { pen = false; return; } d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; pen = true; });
      if (s.area) {
        const firstI = points.findIndex((p) => p[s.key] != null);
        let a = `M${x(firstI)},${y(lo)}`; points.forEach((p, i) => { if (p[s.key] != null) a += `L${x(i).toFixed(1)},${y(p[s.key]).toFixed(1)}`; });
        const lastI = points.length - 1 - [...points].reverse().findIndex((p) => p[s.key] != null);
        a += `L${x(lastI)},${y(lo)}Z`;
        svg += `<path d="${a}" fill="${s.color}" opacity=".08"/>`;
      }
      svg += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round" ${s.dash ? 'stroke-dasharray="4 4"' : ""}/>`;
    });
    svg += `<line id="hov" x1="0" x2="0" y1="${P.t}" y2="${H - P.b}" stroke="var(--faint)" stroke-dasharray="2 3" opacity="0"/>`;
    svg += `<rect x="${P.l}" y="0" width="${W - P.l - P.r}" height="${H}" fill="transparent" id="hit"/></svg>`;
    el.innerHTML = `<div class="chart">${svg}<div class="tip" hidden></div></div>`;
    const sv = $("svg", el), tip = $(".tip", el), hov = $("#hov", el);
    $("#hit", el).addEventListener("mousemove", (ev) => {
      const b = sv.getBoundingClientRect(), sx = ((ev.clientX - b.left) / b.width) * W;
      const i = Math.max(0, Math.min(points.length - 1, Math.round(((sx - P.l) / (W - P.l - P.r)) * (points.length - 1))));
      const p = points[i];
      hov.setAttribute("x1", x(i)); hov.setAttribute("x2", x(i)); hov.setAttribute("opacity", 1);
      tip.hidden = false;
      tip.style.left = `${(x(i) / W) * 100}%`; tip.style.top = `${(y(p[series[0].key] ?? lo) / H) * 100}%`;
      tip.innerHTML = `<b>${nice(p.date)}</b><br>${series.map((s) => `${s.name}: ${p[s.key] == null ? "no work day" : p[s.key] + "%"}`).join("<br>")}`;
    });
    $("#hit", el).addEventListener("mouseleave", () => { tip.hidden = true; hov.setAttribute("opacity", 0); });
  }

  function table(cols, rows, { onRow, sortKey, sortDir, onSort } = {}) {
    return `<div class="table-wrap"><table class="data"><thead><tr>${cols.map((c) => `<th class="${c.num ? "num" : ""}" scope="col" ${c.sort ? `aria-sort="${sortKey === c.sort ? (sortDir > 0 ? "ascending" : "descending") : "none"}"` : ""}>${c.sort && onSort ? `<button type="button" data-sort="${c.sort}">${esc(c.label)}${sortKey === c.sort ? (sortDir > 0 ? " ▲" : " ▼") : ""}</button>` : esc(c.label)}</th>`).join("")}</tr></thead>
      <tbody>${rows.length ? rows.map((r, i) => `<tr ${onRow ? `class="click" tabindex="0" data-i="${i}"` : ""}>${cols.map((c) => `<td class="${c.num ? "num" : ""} ${c.cls || ""}">${c.html ? c.html(r) : esc(r[c.key])}</td>`).join("")}</tr>`).join("") : `<tr><td colspan="${cols.length}" class="empty">Nothing matches these filters. Try another date or clear the search.</td></tr>`}</tbody></table></div>`;
  }
  function wireTable(el, rows, onRow, onSort) {
    if (onRow) $$("tr.click", el).forEach((tr) => {
      const f = () => onRow(rows[+tr.dataset.i]);
      tr.addEventListener("click", f); tr.addEventListener("keydown", (e) => e.key === "Enter" && f());
    });
    if (onSort) $$("[data-sort]", el).forEach((b) => b.addEventListener("click", () => onSort(b.dataset.sort)));
  }

  // ------------------------------------------------------------ views
  function setTitle(t, tools = "", lead = "") {
    $("#title").textContent = t; $("#tools").innerHTML = tools; $("#lead").innerHTML = lead;
    document.title = `${t} | SmartAttend`;
  }
  const loading = () => { $("#view").innerHTML = `<div class="loading">Loading…</div>`; };

  // Station coordinates (longitude, latitude). Unknown station names are listed under the map.
  const PLACES = {
    islamabad: [73.05, 33.68], rawalpindi: [73.06, 33.6], lahore: [74.34, 31.55], karachi: [67.01, 24.86], peshawar: [71.58, 34.01],
    quetta: [67.0, 30.18], multan: [71.52, 30.16], faisalabad: [73.08, 31.42], hyderabad: [68.37, 25.4], abbottabad: [73.21, 34.15],
    muzaffarabad: [73.47, 34.37], gilgit: [74.31, 35.92], sukkur: [68.86, 27.71], skardu: [75.63, 35.3], sialkot: [74.53, 32.49],
    gujranwala: [74.19, 32.16], bahawalpur: [71.68, 29.4], sargodha: [72.67, 32.08], sahiwal: [73.1, 30.66], larkana: [68.21, 27.56],
    nawabshah: [68.41, 26.24], mirpur: [73.75, 33.15], "d.i. khan": [70.9, 31.83], "dera ismail khan": [70.9, 31.83], bannu: [70.6, 32.99],
    mardan: [72.04, 34.2], swat: [72.36, 34.77], mingora: [72.36, 34.77], chitral: [71.79, 35.85], gwadar: [62.33, 25.13], turbat: [63.05, 26.0],
    khuzdar: [66.61, 27.81], zhob: [69.45, 31.34], "dera ghazi khan": [70.63, 30.05], "d.g. khan": [70.63, 30.05], mithi: [69.8, 24.74],
    jhelum: [73.73, 32.93], ajk: [73.47, 34.37], kashmir: [73.47, 34.37], "azad kashmir": [73.47, 34.37], murree: [73.39, 33.9], kohat: [71.44, 33.58], mansehra: [73.2, 34.33], gujrat: [74.08, 32.57],
  };
  const cityOf = (name) => { const n = String(name).toLowerCase(); const k = Object.keys(PLACES).sort((a, b) => b.length - a.length).find((p) => n.includes(p)); return k ? ({ ajk: "Azad Kashmir", kashmir: "Azad Kashmir" }[k] || k.replace(/\b\w/g, (c) => c.toUpperCase())) : name; };
  const placeOf = (name) => { const n = String(name).toLowerCase(); const k = Object.keys(PLACES).sort((a, b) => b.length - a.length).find((p) => n.includes(p)); return k ? PLACES[k] : null; };
  const rateColor = (r) => r == null ? "var(--off)" : r >= 90 ? "var(--present)" : r >= 80 ? "var(--late)" : "var(--absent)";

  function networkMap(el, stations) {
    // the map fills the panel's width at about 520 px tall, whatever the screen size
    const H = 480, W = Math.max(700, Math.round((el.clientWidth || 900) * H / 520)), P = 34, K = 0.866;
    // group stations that share a city into one node with satellites
    const groups = new Map(), unplaced = [];
    stations.forEach((st) => {
      const hit = placeOf(st.name);
      if (!hit) { unplaced.push(st); return; }
      const key = hit.join(",");
      if (!groups.has(key)) groups.set(key, { coord: hit, city: cityOf(st.name), stations: [] });
      groups.get(key).stations.push(st);
    });
    const nodes = [...groups.values()].map((g) => {
      const sum = (k) => g.stations.reduce((a, s) => a + (s[k] || 0), 0);
      const agg = { present: sum("present"), late: sum("late"), absent: sum("absent"), leave: sum("leave"), expected: sum("expected"), staff: sum("staff") };
      agg.rate = agg.expected ? +((100 * (agg.present + agg.late)) / agg.expected).toFixed(1) : null;
      const multi = g.stations.length > 1;
      const core = 8 + Math.min(8, Math.sqrt(agg.staff || 1) / (multi ? 2.2 : 1.4));
      return { ...g, ...agg, multi, offline: g.stations.some((s) => s.offline), core, r: multi ? core + 26 : core + 5,
        name: multi ? g.city : g.stations[0].name, hq: g.stations.some((s) => /headquarter|head office|\bhq\b/i.test(s.name)) };
    });
    const lons = nodes.map((n) => n.coord[0]), lats = nodes.map((n) => n.coord[1]);
    const LON0 = Math.min(...lons, 72) - 1.8, LON1 = Math.max(...lons, 72) + 1.8, LAT0 = Math.min(...lats, 30) - 1.2, LAT1 = Math.max(...lats, 30) + 1.2;
    const sc = Math.min((W - 2 * P) / ((LON1 - LON0) * K), (H - 2 * P) / (LAT1 - LAT0));
    const ox = (W - (LON1 - LON0) * K * sc) / 2, oy = (H - (LAT1 - LAT0) * sc) / 2;
    const proj = ([lo, la]) => [ox + (lo - LON0) * K * sc, oy + (LAT1 - la) * sc];
    nodes.forEach((n) => { [n.tx, n.ty] = proj(n.coord); n.x = n.tx; n.y = n.ty; });
    for (let it = 0; it < 150; it++) for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j], dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 0.01, min = a.r + b.r + 18;
      if (d < min) { const push = (min - d) / 2, ux = dx / d, uy = dy / d; a.x -= ux * push; a.y -= uy * push; b.x += ux * push; b.y += uy * push; }
    }
    nodes.forEach((n) => { n.x = Math.max(n.r + 8, Math.min(W - n.r - 8, n.x)); n.y = Math.max(n.r + 8, Math.min(H - n.r - 8, n.y)); });
    const hq = nodes.find((n) => n.hq) || [...nodes].sort((a, b) => b.staff - a.staff)[0];
    // labels: try right, left, above, below
    const boxes = nodes.map((p) => ({ x: p.x - p.r, y: p.y - p.r, w: 2 * p.r, h: 2 * p.r }));
    const hit = (b) => boxes.some((o) => b.x < o.x + o.w && b.x + b.w > o.x && b.y < o.y + o.h && b.y + b.h > o.y) || b.x < 0 || b.x + b.w > W || b.y < 0 || b.y + b.h > H;
    nodes.forEach((p) => {
      const w = Math.max(p.name.length * 8, 90), h = 32, g = p.r + 8;
      const tries = [[p.x + g, p.y - h / 2, "start"], [p.x - g - w, p.y - h / 2, "end"], [p.x - w / 2, p.y - g - h, "middle"], [p.x - w / 2, p.y + g, "middle"]];
      const pick = tries.find(([x, y]) => !hit({ x, y, w, h })) || tries[0];
      boxes.push({ x: pick[0], y: pick[1], w, h });
      p.lx = pick[2] === "start" ? pick[0] : pick[2] === "end" ? pick[0] + w : pick[0] + w / 2; p.ly = pick[1] + 12; p.anchor = pick[2];
    });
    const arc = (x, y, R, frac, col, w = 3) => { const C = 2 * Math.PI * R; return `<circle cx="${x}" cy="${y}" r="${R}" fill="none" stroke="${col}" stroke-width="${w}" stroke-linecap="round" stroke-dasharray="${(C * frac).toFixed(1)} ${C.toFixed(1)}" transform="rotate(-90 ${x} ${y})"/>`; };
    const colOf = (o) => o.offline && !o.multi ? "var(--absent)" : rateColor(o.rate);
    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Map of stations coloured by attendance">
      <defs><pattern id="dots" width="14" height="14" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="var(--line)"/></pattern>
        <radialGradient id="hqGlow"><stop offset="0" stop-color="var(--bronze)" stop-opacity=".32"/><stop offset="1" stop-color="var(--bronze)" stop-opacity="0"/></radialGradient></defs>
      <rect width="${W}" height="${H}" fill="url(#dots)" opacity=".7"/>`;
    for (let lo = Math.ceil(LON0); lo <= LON1; lo++) { const [x] = proj([lo, LAT0]); svg += `<line class="grid-line" x1="${x}" x2="${x}" y1="${oy}" y2="${H - oy}" opacity=".5"/>`; }
    for (let la = Math.ceil(LAT0); la <= LAT1; la++) { const [, y] = proj([LON0, la]); svg += `<line class="grid-line" x1="${ox}" x2="${W - ox}" y1="${y}" y2="${y}" opacity=".5"/>`; }
    if (hq) {
      svg += `<circle cx="${hq.x}" cy="${hq.y}" r="${hq.r + 60}" fill="url(#hqGlow)"/>`;
      nodes.forEach((p) => {
        if (p === hq) return;
        const mx = (p.x + hq.x) / 2, my = (p.y + hq.y) / 2, dx = p.x - hq.x, dy = p.y - hq.y, len = Math.hypot(dx, dy) || 1;
        const cx = mx - (dy / len) * len * 0.16, cy = my + (dx / len) * len * 0.16;
        svg += `<path class="link draw ${p.offline ? "off" : ""}" d="M${hq.x.toFixed(1)},${hq.y.toFixed(1)} Q${cx.toFixed(1)},${cy.toFixed(1)} ${p.x.toFixed(1)},${p.y.toFixed(1)}"/>`;
      });
    }
    const sats = [];
    nodes.forEach((p, i) => {
      const col = colOf(p);
      if (Math.hypot(p.x - p.tx, p.y - p.ty) > 4) svg += `<line x1="${p.tx}" y1="${p.ty}" x2="${p.x}" y2="${p.y}" stroke="var(--faint)" stroke-width="1" stroke-dasharray="2 3"/><circle cx="${p.tx}" cy="${p.ty}" r="2.5" fill="var(--faint)"/>`;
      svg += `<g class="node" tabindex="0" role="button" data-n="${i}" aria-label="${esc(p.name)}: ${p.rate ?? "no"} percent attendance${p.multi ? `, ${p.stations.length} stations` : ""}">
        <circle class="halo" cx="${p.x}" cy="${p.y}" r="${p.multi ? p.r + 6 : p.r + 9}" fill="${col}"/>
        ${p.offline && !p.multi ? `<circle class="pulse" cx="${p.x}" cy="${p.y}" r="${p.core}" fill="none" stroke="var(--absent)" stroke-width="2"/>` : ""}
        ${p.multi ? `<circle cx="${p.x}" cy="${p.y}" r="${p.core + 17}" fill="none" stroke="var(--line)" stroke-dasharray="2 4"/>` : ""}
        <circle class="ring-bg" cx="${p.x}" cy="${p.y}" r="${p.core + 5}" stroke-width="3"/>
        ${arc(p.x, p.y, p.core + 5, p.rate == null ? 0 : p.rate / 100, col)}
        <circle class="core" cx="${p.x}" cy="${p.y}" r="${p.core - 2}" fill="${col}"/>
        ${p.multi ? `<text x="${p.x}" y="${p.y}" text-anchor="middle" dominant-baseline="central" style="font:700 12px var(--font-display);fill:var(--bg)">${p.stations.length}</text>` : ""}
      </g>`;
      if (p.multi) p.stations.forEach((st, k) => {
        const ang = -Math.PI / 2 + (2 * Math.PI * k) / p.stations.length, R = p.core + 17;
        const sx = p.x + R * Math.cos(ang), sy = p.y + R * Math.sin(ang), sc2 = st.offline ? "var(--absent)" : rateColor(st.rate);
        sats.push(st);
        svg += `<g class="node sat" tabindex="0" role="button" data-s="${sats.length - 1}" aria-label="${esc(st.name)}: ${st.offline ? "device not sending data" : (st.rate ?? "no") + " percent attendance"}">
          ${st.offline ? `<circle class="pulse" cx="${sx}" cy="${sy}" r="6" fill="none" stroke="var(--absent)" stroke-width="2"/>` : ""}
          <circle cx="${sx}" cy="${sy}" r="7.5" fill="${sc2}" stroke="var(--panel)" stroke-width="2.5"/></g>`;
      });
      svg += `<text class="lbl" x="${p.lx}" y="${p.ly}" text-anchor="${p.anchor}">${esc(p.name)}${p === hq ? ` <tspan class="hq">HQ</tspan>` : ""}</text>
        <text class="lbl-sub" x="${p.lx}" y="${p.ly + 15}" text-anchor="${p.anchor}">${p.offline && !p.multi ? "No signal" : p.rate == null ? "Off duty" : `${p.rate}% · ${p.present + p.late}/${p.expected}`}${p.multi ? ` · ${p.stations.length} stations` : ""}</text>`;
    });
    svg += `</svg>`;
    const clusters = nodes.filter((n) => n.multi).sort((a, b) => b.stations.length - a.stations.length);
    const side = clusters.length ? `<div class="clusters">${clusters.map((n) => `<div class="cluster"><div class="ch"><b>${esc(n.name)}</b><span>${n.rate ?? "–"}%</span></div>
      ${n.stations.map((st) => `<button type="button" data-center="${st.id}"><span class="dot" style="background:${st.offline ? "var(--absent)" : rateColor(st.rate)}"></span><span class="sn">${esc(st.name.replace(new RegExp("\\s*" + n.name + "$", "i"), "") || st.name)}</span><span class="sr">${st.offline ? "Silent" : (st.rate ?? "–") + "%"}</span></button>`).join("")}</div>`).join("")}</div>` : "";
    el.innerHTML = svg + side + `<div class="map-tip" hidden></div>` + (unplaced.length ? `<div class="unplaced">${unplaced.map((u) => `<button class="chip" type="button" data-center="${u.id}"><span class="dot" style="background:${u.offline ? "var(--absent)" : rateColor(u.rate)}"></span>${esc(u.name)}<span class="n">${u.rate ?? "–"}%</span></button>`).join("")}</div>` : "");
    const tip = $(".map-tip", el), sv = $("svg", el);
    const place = (x, y) => { const b = sv.getBoundingClientRect(), eb = el.getBoundingClientRect(); tip.style.left = `${b.left - eb.left + (x / W) * b.width}px`; tip.style.top = `${b.top - eb.top + (y / H) * b.height}px`; };
    const stationTip = (p) => `<b>${esc(p.name)}</b>${p.offline ? ` <span class="live-pill" style="margin-left:6px"><i></i>Device silent</span>` : ""}
        <div class="row" style="margin-top:6px"><span>Attendance</span><span>${p.rate ?? "–"}%</span></div>
        <div class="row"><span>In / on duty</span><span>${p.present + p.late} / ${p.expected}</span></div>
        <div class="row"><span>Late</span><span>${p.late}</span></div><div class="row"><span>Absent</span><span>${p.absent}</span></div>
        <div class="row"><span>On leave</span><span>${p.leave}</span></div>`;
    const showNode = (g) => {
      const p = nodes[+g.dataset.n];
      tip.innerHTML = p.multi ? `<b>${esc(p.name)}</b> <span class="muted">${p.stations.length} stations · ${p.rate ?? "–"}%</span>
        ${p.stations.map((s) => `<div class="row" style="margin-top:5px"><span><span class="dot" style="background:${s.offline ? "var(--absent)" : rateColor(s.rate)};margin-right:6px"></span>${esc(s.name)}</span><span>${s.offline ? "Silent" : (s.rate ?? "–") + "%"}</span></div>`).join("")}
        <div class="muted" style="margin-top:6px;font-size:11.5px">Select a small dot to open that station</div>` : stationTip({ ...p.stations[0], offline: p.offline });
      tip.hidden = false; place(p.x, p.y - p.r - 4);
    };
    const showSat = (g) => {
      const st = sats[+g.dataset.s], c = $("circle:last-child", g);
      tip.innerHTML = stationTip(st); tip.hidden = false; place(+c.getAttribute("cx"), +c.getAttribute("cy") - 12);
    };
    const openC = (id) => go("attendance", { date: el.dataset.date, center: id });
    $$(".node", el).forEach((g) => {
      const isSat = g.classList.contains("sat"), show = () => (isSat ? showSat(g) : showNode(g));
      g.addEventListener("mouseenter", show); g.addEventListener("focus", show);
      g.addEventListener("mouseleave", () => tip.hidden = true); g.addEventListener("blur", () => tip.hidden = true);
      const act = () => { if (isSat) openC(sats[+g.dataset.s].id); else { const p = nodes[+g.dataset.n]; if (!p.multi) openC(p.stations[0].id); else show(); } };
      g.addEventListener("click", act); g.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), act()));
    });
    $$("[data-center]", el).forEach((b) => b.onclick = () => openC(b.dataset.center));
  }

  function countUp(node, to, decimals = 0) {
    if (to == null) { node.textContent = "–"; return; }
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { node.textContent = to.toFixed(decimals); return; }
    const t0 = performance.now(), dur = 900;
    const step = (t) => { const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3); node.textContent = (to * e).toFixed(decimals); if (k < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  }

  const INSIGHT_ICON = {
    device: I('<rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M9 9l6 6M15 9l-6 6"/>'),
    proxy: I('<circle cx="8" cy="9" r="3"/><circle cx="16" cy="9" r="3"/><path d="M3 20c.6-3 2.6-5 5-5s4.4 2 5 5M11 20c.6-3 2.6-5 5-5s4.4 2 5 5"/>'),
    absence_spike: I('<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>'),
    chronic_late: I('<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2.5M9 2h6"/>'),
    missing_out: I('<path d="M10 17l5-5-5-5M15 12H3M21 4v16"/>'),
    overtime: I('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
    manual: I('<path d="M4 20h4L19 9l-4-4L4 16z"/>'),
  };
  let dashTimer = null;

  async function viewDashboard(r, silent) {
    const d = r.params.date || state.meta.latest_date, center = state.me.center || r.params.center || "";
    const isToday = d === state.meta.today;
    setTitle(center && !state.me.center ? (state.meta.centers.find((c) => String(c.id) === String(center))?.name || "Station") + " overview" : state.me.center ? `${state.me.center_name} overview` : "Network overview",
      dateNav(d) + stationSelect(center),
      `${nice(d)} ${isToday ? `<span class="live-pill" style="margin-left:6px"><i></i>Live</span>` : d === state.meta.latest_date ? `<span class="tag" style="margin-left:6px">Latest day with data</span>` : ""}`);
    wireDateNav(d);
    if (!silent) loading();
    const data = await api(`/api/dashboard?${qs({ date: d, center })}`);
    const c = data.counts, exp = data.expected || 1, segs = ["present", "late", "leave", "absent"];
    const work = data.trend.filter((p) => p.expected > 0);
    const prev = work.length > 1 && work[work.length - 1].date === d ? work[work.length - 2] : null;
    const delta = prev && data.rate != null ? +(data.rate - prev.rate).toFixed(1) : null;
    const devOff = (s) => (s.devices || []).some((x) => x.status === "offline");
    const stations = data.stations.map((s) => ({ ...s, offline: devOff(s) }));
    const ranked = [...stations].sort((a, b) => (b.rate ?? -1) - (a.rate ?? -1));
    const multi = stations.length > 1;
    $("#view").innerHTML = `
      <div class="stack">
        <section class="panel hero" style="${multi ? "" : "grid-template-columns:360px 1fr"}">
          <div class="hero-left">
            <div>
              <div class="big"><span id="bigRate">0</span><small>%</small></div>
              <div class="big-cap">of on-duty staff came in${delta != null ? `<span class="delta ${delta >= 0 ? "up" : "down"}" title="Compared with ${short(prev.date)}">${delta >= 0 ? "+" : ""}${delta} pts</span>` : ""}</div>
            </div>
            <div class="breakdown">${segs.map((k) => `<button type="button" data-status="${k}"><span class="dot" style="background:${STATUS[k].color}"></span><span class="lbl">${STATUS[k].label}</span><b class="cnt" data-to="${c[k]}">0</b><span class="bar"><span style="width:0;background:${STATUS[k].color}" data-w="${(100 * c[k]) / exp}"></span></span></button>`).join("")}</div>
            ${data.pending_approvals ? `<a class="mini-stat" href="#/requests" style="display:block;border:1px solid var(--late);color:var(--text)"><b style="color:var(--late)">${data.pending_approvals}</b><span>amendment${data.pending_approvals > 1 ? "s" : ""} waiting for your approval</span></a>` : ""}
            <div class="hero-foot">
              <div class="mini-stat"><b>${data.staff}</b><span>staff · ${c.off + c.holiday} off duty${c.pending ? `, ${c.pending} due` : ""}</span></div>
              <div class="mini-stat ${data.devices.offline ? "alert" : ""}"><b>${data.devices.total - data.devices.offline}/${data.devices.total}</b><span>devices reporting</span></div>
            </div>
          </div>
          ${multi ? `<div class="map" id="map" data-date="${d}">
            <div class="map-head"><h2>PTV network</h2><span class="sub">Ring shows attendance · select a station to open its register</span>
              <div class="map-legend"><span><span class="dot" style="background:var(--present)"></span>90%+</span><span><span class="dot" style="background:var(--late)"></span>80–90%</span><span><span class="dot" style="background:var(--absent)"></span>Under 80% or silent</span></div></div>
            <div id="mapBody" data-date="${d}" style="position:relative"></div></div>`
          : `<div class="map"><div class="map-head"><h2>Last 30 days</h2><div class="map-legend chart-legend"><span><i style="background:var(--present)"></i>Attendance</span><span><i style="background:var(--late)"></i>Late arrivals</span></div></div><div id="trend" style="margin-top:14px"></div></div>`}
        </section>

        ${multi ? `<div class="grid-2">
          <section class="panel"><div class="panel-head"><h2>Station ranking</h2><span class="sub">by attendance on ${short(d)}</span></div>
            <div class="panel-body"><ol class="rank">${ranked.map((s, i) => `<li><button type="button" data-center="${s.id}">
              <span class="pos">${String(i + 1).padStart(2, "0")}</span>
              <span class="nm"><span class="dot" style="background:${s.offline ? "var(--absent)" : rateColor(s.rate)}"></span><span title="${esc(s.name)}">${esc(s.name)}</span></span>
              <span class="track" aria-hidden="true">${segs.map((k) => s[k] ? `<span style="width:${(100 * s[k]) / (s.expected || 1)}%;background:${STATUS[k].color}"></span>` : "").join("")}</span>
              <span class="pct" style="color:${s.offline ? "var(--absent)" : "inherit"}">${s.rate == null ? "–" : s.rate + "%"}</span>
              <span class="meta">${s.offline ? "Device silent" : `${s.present + s.late}/${s.expected} in · ${s.late} late`}</span></button></li>`).join("")}</ol></div></section>
          <section class="panel"><div class="panel-head"><h2>Last 30 days</h2>
            <div class="right chart-legend"><span><i style="background:var(--present)"></i>Attendance</span><span><i style="background:var(--late)"></i>Late arrivals</span></div></div>
            <div class="panel-body" id="trend"></div></section>
        </div>` : ""}

        <div class="grid-3">
          <section class="panel"><div class="panel-head"><h2>Needs attention</h2><span class="sub">Found by pattern analysis</span></div>
            <div class="panel-body" id="insights"><div class="skel" style="height:14px;width:70%"></div><div class="skel" style="height:14px;width:90%;margin-top:12px"></div><div class="skel" style="height:14px;width:60%;margin-top:12px"></div></div></section>
          <section class="panel"><div class="panel-head"><h2>Latest arrivals</h2><span class="sub">past grace time</span>
            <a class="right" href="#/attendance?${qs({ date: d, center, status: "late" })}">All ${c.late} late</a></div>
            <div class="panel-body">${data.late.length ? `<ul class="feed">${data.late.map((x) => `<li><span class="tm">${x.in}</span><a class="who" href="#/employee/${x.pno}">${esc(x.name)}<small>${esc(x.center)} · shift ${x.shift_start}</small></a><span class="status st-late">+${x.late_min}m</span></li>`).join("")}</ul>` : `<div class="empty">Nobody arrived late.</div>`}</div></section>
          <section class="panel"><div class="panel-head"><h2>Recent punches</h2><span class="sub">${short(d)}</span></div>
            <div class="panel-body">${data.recent.length ? `<ul class="feed">${data.recent.map((x) => `<li><span class="tm">${x.time}</span><a class="who" href="#/employee/${x.pno}">${esc(x.name)}<small>${esc(x.center)}</small></a><span class="tag">${x.manual ? "Manual" : esc(x.device)}</span></li>`).join("")}</ul>` : `<div class="empty">No punches recorded for this day.</div>`}</div></section>
        </div>
      </div>`;
    countUp($("#bigRate"), data.rate, data.rate != null && data.rate % 1 ? 1 : 0);
    $$(".cnt").forEach((n) => countUp(n, +n.dataset.to));
    requestAnimationFrame(() => $$("[data-w]").forEach((b) => b.style.width = b.dataset.w + "%"));
    $$("[data-status]").forEach((b) => b.onclick = () => go("attendance", { date: d, center, status: b.dataset.status }));
    $$(".rank [data-center]").forEach((b) => b.onclick = () => go("attendance", { date: d, center: b.dataset.center }));
    if (multi) networkMap($("#mapBody"), stations);
    lineChart($("#trend"), work, [
      { key: "rate", name: "Attendance", color: "var(--present)", area: true },
      { key: "late_rate", name: "Late arrivals", color: "var(--late)", dash: true },
    ], { min: 0, max: 100, h: multi ? Math.max(260, ranked.length * 44 - 40) : 330, label: "Attendance and late arrival rate over the last 30 days" });
    const key = `${d}|${center}`;
    const ins = (!silent && state.insightsCache[key]) || await api(`/api/insights?${qs({ date: d, center })}`).catch(() => []);
    state.insightsCache[key] = ins;
    const box = $("#insights"); if (!box) return;
    box.innerHTML = ins.length ? ins.slice(0, 5).map((i) => `<div class="insight"><span class="ic sev-${i.severity}" title="${i.severity} priority">${INSIGHT_ICON[i.kind] || ICON.spark}</span><div><div class="t">${esc(i.title)}</div><div class="d">${esc(i.detail)}</div>${i.link ? `<a href="${esc(i.link)}">Open</a>` : ""}</div></div>`).join("")
      : `<div class="empty">No unusual patterns in the last 30 days.</div>`;
    clearTimeout(dashTimer);
    if (isToday) dashTimer = setTimeout(() => { if (route().name === "dashboard" && $("#bigRate")) viewDashboard(route(), true); }, 120000);
  }
  // ------------------------------------------------------------ shared UI pieces
  const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const BEHAVIOUR = { leave: "Leave (counts toward balance)", absent: "Marks absent", off: "No duty that day", overtime: "All worked time is overtime",
    halfday: "Half day", duty: "On official duty (present)", times: "Corrected in/out times", short_leave: "Short leave (2 hours)" };
  const REQ_STATUS = { pending: ["Waiting for approval", "late"], applied: ["Applied", "present"], rejected: ["Rejected", "absent"], undone: ["Undone", "off"] };

  function modal(title, body, { wide = false, foot = "" } = {}) {
    const back = document.createElement("div"); back.className = "modal-back";
    back.innerHTML = `<div class="modal ${wide ? "wide" : ""}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <div class="modal-head"><h2>${esc(title)}</h2><button class="btn btn-icon btn-ghost" style="margin-left:auto" type="button" data-x aria-label="Close">${ICON.x}</button></div>
      <div class="modal-body">${body}</div>${foot ? `<div class="modal-foot">${foot}</div>` : ""}</div>`;
    document.body.appendChild(back);
    const onKey = (e) => e.key === "Escape" && close();
    const close = () => { back.remove(); document.removeEventListener("keydown", onKey); };
    document.addEventListener("keydown", onKey);
    back.addEventListener("mousedown", (e) => { if (e.target === back) close(); });
    $("[data-x]", back).onclick = close;
    setTimeout(() => { const f = $(".modal-body input:not([type=hidden]),.modal-body select,.modal-body textarea", back); if (f) f.focus(); }, 30);
    const err = (m) => {
      let e = $(".form-err", back);
      if (!e) { e = document.createElement("div"); e.className = "form-err"; e.setAttribute("role", "alert"); $(".modal-body", back).prepend(e); }
      e.textContent = m; e.scrollIntoView({ block: "nearest" });
    };
    return { el: back, close, err };
  }
  function confirmBox(title, text, okLabel, danger) {
    return new Promise((res) => {
      const m = modal(title, `<p style="margin:0">${text}</p>`, { foot: `<button class="btn" type="button" data-no>Cancel</button><button class="btn ${danger ? "" : "btn-primary"}" type="button" data-yes style="${danger ? "color:var(--absent);border-color:var(--absent)" : ""}">${esc(okLabel)}</button>` });
      $("[data-no]", m.el).onclick = () => { m.close(); res(false); };
      $("[data-yes]", m.el).onclick = () => { m.close(); res(true); };
    });
  }
  async function apiForm(path, fd) {
    const r = await fetch(path, { method: "POST", body: fd, credentials: "same-origin" });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || `Request failed (${r.status})`);
    return j;
  }
  const post = (path, body, method = "POST") => api(path, { method, body: JSON.stringify(body) });

  function deptOptions(sel, { roots = true, station = null } = {}) {
    const by = {};
    state.meta.departments.filter((d) => !station || String(d.station) === String(station)).forEach((d) => (by[d.station_name] = by[d.station_name] || []).push(d));
    return Object.entries(by).map(([s, list]) => `<optgroup label="${esc(s)}">${list.filter((d) => roots || !d.root).map((d) =>
      `<option value="${d.id}" ${String(d.id) === String(sel) ? "selected" : ""}>${esc(d.root ? s + " (station level)" : d.name)}</option>`).join("")}</optgroup>`).join("");
  }
  const ttOptions = (sel, blank) => (blank ? `<option value="">${esc(blank)}</option>` : "") + state.meta.timetables.map((t) => `<option value="${t.id}" ${String(t.id) === String(sel) ? "selected" : ""}>${esc(t.name)}</option>`).join("");
  const dayOptions = (sel, blank = "None") => `<option value="">${blank}</option>` + WEEKDAYS.map((w, i) => `<option value="${i}" ${String(i) === String(sel) ? "selected" : ""}>${w}</option>`).join("");

  function empPicker(el, onPick, initial) {
    const draw = (emp) => {
      onPick(emp || null);
      if (emp) {
        el.innerHTML = `<div class="picked"><div><b>${esc(emp.name)}</b><small>${emp.pno} · ${esc(emp.title || "")} · ${esc(emp.center_name)} / ${esc(emp.dept_name)}</small></div><button type="button" class="btn btn-ghost" data-change>Change</button></div>`;
        $("[data-change]", el).onclick = () => draw(null);
        return;
      }
      el.innerHTML = `<div class="picker"><input class="input" placeholder="Type a name or PNo" aria-label="Employee" style="width:100%" autocomplete="off"><div class="list" hidden></div></div>`;
      const inp = $("input", el), list = $(".list", el); let t;
      inp.oninput = () => {
        clearTimeout(t); const q = inp.value.trim();
        if (q.length < 2) { list.hidden = true; return; }
        t = setTimeout(async () => {
          const r = await api(`/api/employees?${qs({ q, size: 12 })}`);
          list.innerHTML = r.rows.length ? r.rows.map((x, i) => `<button type="button" data-i="${i}">${esc(x.name)}<small>${x.pno} · ${esc(x.title)} · ${esc(x.center_name)} / ${esc(x.dept_name)}</small></button>`).join("") : `<div class="empty" style="padding:12px">No one found.</div>`;
          list.hidden = false;
          $$("button", list).forEach((b) => b.onclick = () => draw(r.rows[+b.dataset.i]));
        }, 250);
      };
    };
    draw(initial || null);
  }

  function pager(d) {
    if (d.total <= d.size) return d.total ? `<div class="pager">${d.total} ${d.total === 1 ? "person" : "people"}</div>` : "";
    const a = (d.page - 1) * d.size + 1, b = Math.min(d.total, d.page * d.size), last = Math.ceil(d.total / d.size);
    return `<div class="pager">Showing ${a}–${b} of ${d.total}
      <button class="btn btn-icon" type="button" data-page="${d.page - 1}" aria-label="Previous page" ${d.page <= 1 ? "disabled" : ""}>${ICON.left}</button>
      <span>Page ${d.page} of ${last}</span>
      <button class="btn btn-icon" type="button" data-page="${d.page + 1}" aria-label="Next page" ${d.page >= last ? "disabled" : ""}>${ICON.right}</button></div>`;
  }
  const wirePager = (el) => $$("[data-page]", el).forEach((b) => b.onclick = () => { setParam({ page: b.dataset.page }); window.scrollTo(0, 0); });
  const readonlyNote = () => state.me.writes ? "" : `<div class="readonly-note">Changes are switched off, so this page is read-only. ${can("settings") ? `Switch them on in <a href="#/settings">Settings</a> once the database structure check passes.` : "Ask an administrator to switch them on."}</div>`;

  function passwordModal() {
    const m = modal("Change your password", `
      <p class="hint-line" style="margin:0">This changes your SmartAttend password only. Your password in the old attendance software stays the same.</p>
      <label class="field">New password<input class="input" type="password" id="pw1" minlength="8" autocomplete="new-password"></label>
      <label class="field">Type it again<input class="input" type="password" id="pw2" autocomplete="new-password"></label>`,
      { foot: `<button class="btn" type="button" data-x2>Cancel</button><button class="btn btn-primary" type="button" id="pwSave">Change password</button>` });
    $("[data-x2]", m.el).onclick = m.close;
    $("#pwSave", m.el).onclick = async () => {
      const a = $("#pw1", m.el).value, b = $("#pw2", m.el).value;
      if (a.length < 8) return m.err("Use at least 8 characters.");
      if (a !== b) return m.err("The two passwords don't match.");
      try { await post("/api/password", { new_password: a }); m.close(); toast("Password changed"); } catch (e) { m.err(e.message); }
    };
  }

  // ------------------------------------------------------------ amendment form
  function amendModal({ emp = null, date = null, onDone } = {}) {
    const leaveCodes = state.meta.codes.filter((c) => c.behaviour === "leave"), other = state.meta.codes.filter((c) => c.behaviour !== "leave");
    const today = date || state.meta.latest_date;
    const direct = can("amend"), requestOnly = !direct && can("request");
    const m = modal("New amendment", `
      <div class="field">Employee<div id="aEmp"></div></div>
      <label class="field">What to record<select class="select" id="aKind">
        <option value="punch">Missing punch (forgot to punch in or out)</option>
        <optgroup label="Leave">${leaveCodes.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</optgroup>
        <optgroup label="Other">${other.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</optgroup></select></label>
      <div class="hint-line" id="aBal"></div>
      <div class="row2"><label class="field" id="fromL">Date<input class="input" type="date" id="aFrom" value="${today}" max="${state.meta.today.slice(0, 4)}-12-31"></label>
        <label class="field" id="toL">Until (last day)<input class="input" type="date" id="aTo" value="${today}"></label></div>
      <div class="row2" id="aTimes"><label class="field">In time<input class="input" type="time" id="aIn"></label><label class="field">Out time<input class="input" type="time" id="aOut"></label></div>
      <label class="field">Reason<textarea class="input" id="aReason" maxlength="400" placeholder="e.g. Device was not working at the gate"></textarea></label>
      ${direct ? `<label class="field">Approved by (department head)<input class="input" id="aBy" maxlength="120" placeholder="Name of the person who approved"></label>` : ""}
      <label class="field">Attach the signed form or certificate (optional, 5 MB each)<input class="input" type="file" id="aFiles" multiple accept=".pdf,.jpg,.jpeg,.png,.doc,.docx" style="padding-top:6px"></label>`,
      { foot: `<button class="btn" type="button" data-x2>Cancel</button>
        ${can("request") || requestOnly ? `<button class="btn ${direct ? "" : "btn-primary"}" type="button" id="aSend">Send for approval</button>` : ""}
        ${direct ? `<button class="btn btn-primary" type="button" id="aSave">Save amendment</button>` : ""}` });
    $("[data-x2]", m.el).onclick = m.close;
    let picked = null;
    const kindSel = $("#aKind", m.el);
    const sync = async () => {
      const k = kindSel.value, code = state.meta.codes.find((c) => String(c.id) === k);
      const isPunch = k === "punch", needTimes = isPunch || (code && (code.behaviour === "times" || code.behaviour === "duty"));
      $("#toL", m.el).style.display = isPunch ? "none" : "";
      $("#fromL", m.el).firstChild.textContent = isPunch ? "Date" : "From";
      $("#aTimes", m.el).style.display = needTimes ? "" : "none";
      const bal = $("#aBal", m.el); bal.textContent = ""; bal.className = "hint-line";
      if (picked && code && code.behaviour === "leave") {
        const r = await api(`/api/leave-balances?${qs({ q: picked.pno, size: 5, year: $("#aFrom", m.el).value.slice(0, 4) })}`).catch(() => null);
        const row = r && r.rows.find((x) => x.pno === picked.pno);
        if (row) {
          const used = row.used[String(code.id)] || 0, q = r.quotas[String(code.id)];
          bal.textContent = q != null ? `${picked.name} has used ${used} of ${q} ${code.name} days this year. ${Math.max(0, q - used)} left.` : `${picked.name} has used ${used} ${code.name} days this year.`;
          if (q != null && used >= q) bal.className = "hint-line warn";
        }
      }
    };
    empPicker($("#aEmp", m.el), (e) => { picked = e; sync(); }, emp);
    kindSel.onchange = sync; $("#aFrom", m.el).onchange = () => { if ($("#aTo", m.el).value < $("#aFrom", m.el).value) $("#aTo", m.el).value = $("#aFrom", m.el).value; sync(); };
    sync();
    const submit = async (applyNow) => {
      if (!picked) return m.err("Choose an employee.");
      const k = kindSel.value, fd = new FormData();
      fd.append("pno", picked.pno); fd.append("kind", k === "punch" ? "punch" : "code");
      if (k !== "punch") fd.append("code", k);
      fd.append("date_from", $("#aFrom", m.el).value); fd.append("date_to", k === "punch" ? $("#aFrom", m.el).value : $("#aTo", m.el).value);
      fd.append("in_time", $("#aIn", m.el).value); fd.append("out_time", $("#aOut", m.el).value);
      fd.append("reason", $("#aReason", m.el).value);
      if ($("#aBy", m.el)) fd.append("approved_by", $("#aBy", m.el).value);
      if (applyNow) fd.append("apply_now", "1");
      for (const f of $("#aFiles", m.el).files) { if (f.size > 5 * 1024 * 1024) return m.err(`${f.name} is larger than 5 MB.`); fd.append("files", f); }
      try {
        const r = await apiForm("/api/requests", fd);
        m.close(); toast(r.status === "applied" ? "Amendment saved" : "Sent for approval");
        onDone ? onDone(r) : render();
      } catch (e) { m.err(e.message); }
    };
    if ($("#aSave", m.el)) $("#aSave", m.el).onclick = () => submit(true);
    if ($("#aSend", m.el)) $("#aSend", m.el).onclick = () => submit(false);
  }

  // ------------------------------------------------------------ attendance search
  const PRESETS = ["09:00", "09:15", "09:30", "10:00"];
  const LATE_BY = [[15, "15 min"], [30, "30 min"], [60, "1 hour"], [120, "2 hours"]];
  const EARLY_BY = [[30, "30 min"], [60, "1 hour"], [120, "2 hours"]];
  const mlabel = (m) => m >= 60 && m % 60 === 0 ? `${m / 60} hour${m > 60 ? "s" : ""}` : m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`;
  async function viewAttendance(r) {
    const p = r.params, d = p.date || state.meta.latest_date, to = p.to && p.to !== d ? p.to : "", center = state.me.center || p.center || "";
    const range = !!to;
    setTitle("Attendance search", `${can("amend") || can("request") ? `<button class="btn" type="button" id="addAm">${ICON.plus} Amendment</button>` : ""}
      <button class="btn" type="button" id="xX">${ICON.xls} Excel</button><button class="btn" type="button" id="xP">${ICON.pdf} PDF</button>`, range ? `${short(d)} to ${short(to)}` : nice(d));
    const filt = { date: d, to, center, dept: p.dept, tt: p.tt, status: p.status, q: p.q, after: p.after, before: p.before, sort: p.sort, manual: p.manual, late_by: p.late_by, early_by: p.early_by };
    const anyFilter = p.q || p.after || p.before || p.status || p.dept || p.tt || to || p.late_by || p.early_by;
    $("#view").innerHTML = `
      <section class="panel filters" aria-label="Search and filters">
        <div class="frow">
          <label class="field grow2">Name or personal number (PNo)
            <span class="searchbox">${ICON.search}<input class="input" id="fQ" placeholder="e.g. Shahid or 10001" value="${esc(p.q || "")}" autocomplete="off"></span></label>
          <div class="field">Date
            <span class="datepair"><button class="btn btn-icon" type="button" id="dPrev" aria-label="Previous day" ${range ? "disabled" : ""}>${ICON.left}</button>
            <input class="input" type="date" id="fDate" value="${d}" max="${state.meta.today}" aria-label="Date or first day">
            <button class="btn btn-icon" type="button" id="dNext" aria-label="Next day" ${range || d >= state.meta.today ? "disabled" : ""}>${ICON.right}</button></span></div>
          <label class="field">Until (for several days)<input class="input" type="date" id="fTo" value="${to}" min="${d}" max="${state.meta.today}"></label>
          ${state.me.center ? "" : `<label class="field">Station<select class="select" id="fCenter"><option value="">All stations</option>${state.meta.centers.map((c) => `<option value="${c.id}" ${String(c.id) === String(center) ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>`}
          <label class="field">Department<select class="select" id="fDept"><option value="">All departments</option>${deptOptions(p.dept, { station: center || null })}</select></label>
          <label class="field">Shift<select class="select" id="fTt">${ttOptions(p.tt, "All shifts")}</select></label>
        </div>
        <div class="frow byshift">
          <div class="field">Late by at least <small class="muted">— counted from each person's own shift start</small>
            <span class="timepick">${LATE_BY.map(([m, l]) => `<button class="chip" type="button" data-lateby="${m}" aria-pressed="${p.late_by === String(m)}">${l}</button>`).join("")}
              <input class="input mins" type="number" min="1" max="720" id="fLateBy" placeholder="min" aria-label="Late by, custom minutes" value="${LATE_BY.some(([m]) => String(m) === p.late_by) ? "" : esc(p.late_by || "")}"></span></div>
          <div class="field">Left early by at least <small class="muted">— before own shift end</small>
            <span class="timepick">${EARLY_BY.map(([m, l]) => `<button class="chip" type="button" data-earlyby="${m}" aria-pressed="${p.early_by === String(m)}">${l}</button>`).join("")}
              <input class="input mins" type="number" min="1" max="720" id="fEarlyBy" placeholder="min" aria-label="Left early by, custom minutes" value="${EARLY_BY.some(([m]) => String(m) === p.early_by) ? "" : esc(p.early_by || "")}"></span></div>
        </div>
        <div class="frow">
          <div class="field">Came in after (clock time)
            <span class="timepick"><input class="input" type="time" id="fAfter" value="${esc(p.after || "")}">
              ${PRESETS.map((t) => `<button class="chip sm" type="button" data-after="${t}" aria-pressed="${p.after === t}">${t}</button>`).join("")}</span></div>
          <label class="field">Left before<input class="input" type="time" id="fBefore" value="${esc(p.before || "")}"></label>
          <label class="field">Order<select class="select" id="fSort">${[["name", "Name"], ["in_desc", "Latest arrival first"], ["in_asc", "Earliest arrival first"], ["late", "Most late first"], ["early", "Left earliest (vs shift end)"], ["out_asc", "Left earliest (clock time)"], ["date", "Date"]].map(([v, l]) => `<option value="${v}" ${(p.sort || "name") === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
          <span class="grow"></span>
          ${anyFilter ? `<button class="btn btn-ghost" type="button" id="fClear">${ICON.x} Clear filters</button>` : ""}
        </div>
        <div class="chips" role="group" aria-label="Show" id="chips"></div>
      </section>
      <section class="panel" id="reg" style="margin-top:14px"><div class="loading">Searching…</div></section>`;
    // wiring
    const set = (patch) => setParam({ ...patch, page: "" });
    let t; $("#fQ").oninput = (e) => { clearTimeout(t); t = setTimeout(() => set({ q: e.target.value.trim() }), 450); };
    $("#fQ").onkeydown = (e) => { if (e.key === "Enter") { clearTimeout(t); set({ q: e.target.value.trim() }); } };
    if (p.q) { const i = $("#fQ"); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }
    const shift = (n) => { const x = parseD(d); x.setDate(x.getDate() + n); set({ date: isoD(x) }); };
    $("#dPrev").onclick = () => shift(-1); $("#dNext").onclick = () => shift(1);
    $("#fDate").onchange = (e) => e.target.value && set({ date: e.target.value, to: to && to < e.target.value ? "" : to });
    $("#fTo").onchange = (e) => set({ to: e.target.value });
    if ($("#fCenter")) $("#fCenter").onchange = (e) => set({ center: e.target.value, dept: "" });
    $("#fDept").onchange = (e) => set({ dept: e.target.value });
    $("#fTt").onchange = (e) => set({ tt: e.target.value });
    $("#fAfter").onchange = (e) => set({ after: e.target.value });
    $$("[data-after]").forEach((b) => b.onclick = () => set({ after: p.after === b.dataset.after ? "" : b.dataset.after }));
    $("#fBefore").onchange = (e) => set({ before: e.target.value });
    $$("[data-lateby]").forEach((b) => b.onclick = () => set({ late_by: p.late_by === b.dataset.lateby ? "" : b.dataset.lateby, sort: p.late_by === b.dataset.lateby ? p.sort : "late" }));
    $$("[data-earlyby]").forEach((b) => b.onclick = () => set({ early_by: p.early_by === b.dataset.earlyby ? "" : b.dataset.earlyby, sort: p.early_by === b.dataset.earlyby ? p.sort : "early" }));
    const minsIn = (id, key, srt) => { const i = $(id); i.onchange = () => { const v = String(parseInt(i.value, 10) || ""); set({ [key]: v, sort: v ? srt : p.sort }); }; i.onkeydown = (e) => e.key === "Enter" && i.onchange(); };
    minsIn("#fLateBy", "late_by", "late"); minsIn("#fEarlyBy", "early_by", "early");
    $("#fSort").onchange = (e) => set({ sort: e.target.value });
    if ($("#fClear")) $("#fClear").onclick = () => go("attendance", { date: d, center: p.center });
    const exportQ = qs(filt);
    $("#xX").onclick = () => download(`/api/export/attendance.xlsx?${exportQ}`);
    $("#xP").onclick = () => download(`/api/export/attendance.pdf?${exportQ}`);
    if ($("#addAm")) $("#addAm").onclick = () => amendModal({ date: d });
    const data = await api(`/api/attendance?${qs({ ...filt, page: p.page })}`);
    const cnt = data.counts;
    const chipList = [["", "Everyone", null, "all"], ["present", "On time", "var(--present)"], ["late", "Late (by shift)", "var(--late)"], ["absent", "Attendance not marked", "var(--absent)"],
      ["leave", "Leave", "var(--leave)"], ["off", "Off", "var(--off)"], ["missing_out", "No punch-out", "var(--late)"], ["issues", "Needs a look", null]];
    $("#chips").innerHTML = chipList.map(([k, l, col, ck]) => `<button class="chip" type="button" data-chip="${k}" aria-pressed="${(p.status || "") === k}">${col ? `<span class="dot" style="background:${col}"></span>` : ""}${l}<span class="n">${cnt[ck || k] || 0}</span></button>`).join("");
    $$("[data-chip]").forEach((b) => b.onclick = () => set({ status: b.dataset.chip }));
    const who = [p.q ? `matching “${esc(p.q)}”` : "",
      p.late_by ? `came ${mlabel(+p.late_by)} or more after their own shift start` : "",
      p.early_by ? `left ${mlabel(+p.early_by)} or more before their own shift end` : "", p.after ? `came in after ${p.after}` : "", p.before ? `left before ${p.before}` : ""].filter(Boolean).join(", ");
    const cols = [
      ...(range ? [{ label: "Date", html: (x) => `<span style="white-space:nowrap">${short(x.date)} <small class="muted">${DOW[(parseD(x.date).getDay() + 6) % 7]}</small></span>` }] : []),
      { label: "Employee", cls: "name", html: (x) => `<b>${esc(x.name)}</b><small>${x.pno} · ${esc(x.title)}</small>` },
      { label: "Station / department", html: (x) => `${esc(x.center_name)}<br><small class="muted">${esc(x.dept_name)}</small>` },
      { label: "Shift", html: (x) => `<span class="muted">${x.shift_start}–${x.shift_end}</span>` },
      { label: "In", num: true, html: (x) => x.in ? `<b style="${x.status === "late" ? "color:var(--late)" : ""}">${x.in}</b>` : "<span class='muted'>–</span>" },
      { label: "Out", num: true, html: (x) => x.out || "<span class='muted'>–</span>" },
      { label: "Status", html: (x) => pill(x.status) + (x.leave_type && x.status === "leave" ? ` <small class="muted">${esc(x.leave_type)}</small>` : "") + (x.holiday ? ` <small class="muted">${esc(x.holiday)}</small>` : "") },
      { label: "Late by", num: true, html: (x) => x.late_by_min > 0 && x.in ? `<span style="color:var(--late);font-weight:600">${mlabel(x.late_by_min)}</span>` : "" },
      ...(p.early_by ? [{ label: "Left early by", num: true, html: (x) => x.early_by_min > 0 ? `<span style="color:var(--late);font-weight:600">${mlabel(x.early_by_min)}</span>` : "" }] : []),
      { label: "Overtime", num: true, html: (x) => x.ot_min ? hm(x.ot_min) : "" },
      { label: "Notes", html: (x) => [...x.flags.filter((f) => f !== "overtime").map((f) => `<span class="flag ${f === "missing_out" || f === "leave_but_present" ? "warn" : ""}">${FLAGS[f] || f}</span>`), x.notes ? `<span class="flag">${esc(x.notes)}</span>` : ""].filter(Boolean).join(", ") + (x.manual ? ` <span class="tag">Manual</span>` : "") },
    ];
    $("#reg").innerHTML = `<div class="result-head"><b>${data.total}</b> ${data.total === 1 ? "record" : "records"}${who ? ` · ${who}` : ""}${p.status ? ` · ${esc((chipList.find((c) => c[0] === p.status) || [])[1] || "")}` : ""}</div>`
      + (data.total ? table(cols, data.rows, { onRow: true }) : `<div class="empty">No one matches. ${p.q ? `Check the spelling or personal number, or ` : ""}<a href="#" id="clr2">clear the filters</a>.</div>`) + pager(data);
    wireTable($("#reg"), data.rows, (x) => go("employee", { month: x.date.slice(0, 7) }, x.pno));
    wirePager($("#reg"));
    if ($("#clr2")) $("#clr2").onclick = (e) => { e.preventDefault(); go("attendance", { date: d }); };
  }

  // ------------------------------------------------------------ station report (HR sheet layout)
  const CAT_LABEL = { auto: "Automatic", none: "No colour (all fine)", notmark: "Red: attendance not marked", missing: "Orange: data missing",
    checkout: "Salmon: check-out not marked", late: "Yellow: late arrival / early departure", leave: "Green: on leave", blank: "Blue: biometric attachment blank" };
  const monthEnd = (ym) => { const [y, m] = ym.split("-").map(Number); return `${ym}-${String(new Date(y, m, 0).getDate()).padStart(2, "0")}`; };
  async function viewReport(r) {
    const p = r.params, latest = state.meta.latest_date;
    const lm = parseD(latest); lm.setDate(1); lm.setMonth(lm.getMonth() - 1);
    const fromM = p.from || isoD(lm).slice(0, 7), toM = p.to || latest.slice(0, 7);
    const center = state.me.center || p.center || "";
    setTitle("Station report", `<label class="inl">From <input class="input" type="month" id="fFrom" value="${fromM}" max="${state.meta.today.slice(0, 7)}"></label>
      <label class="inl">to <input class="input" type="month" id="fTo" value="${toM}" min="${fromM}" max="${state.meta.today.slice(0, 7)}"></label>${stationSelect(center, false)}
      <button class="btn" type="button" id="xX">${ICON.xls} Excel</button><button class="btn btn-primary" type="button" id="xP">${ICON.pdf} PDF</button>`,
      "The HR biometric sheet for one station: one table per department, coloured by the colour code");
    const sel = $("#fCenter");
    const cur = center || (sel ? sel.value : "");
    if (sel && !center) sel.value = cur;
    $("#fFrom").onchange = (e) => e.target.value && setParam({ from: e.target.value, to: toM < e.target.value ? e.target.value : toM });
    $("#fTo").onchange = (e) => e.target.value && setParam({ to: e.target.value });
    if (sel) sel.onchange = (e) => setParam({ center: e.target.value });
    const q = qs({ center: cur, from: `${fromM}-01`, to: monthEnd(toM), dept: p.dept });
    $("#xX").onclick = () => download(`/api/export/station-report.xlsx?${q}`);
    $("#xP").onclick = () => download(`/api/export/station-report.pdf?${q}`);
    loading();
    const data = await api(`/api/station-report?${q}`);
    const cnt = {}; data.sections.forEach((s) => s.rows.forEach((x) => { cnt[x.cat] = (cnt[x.cat] || 0) + 1; }));
    const th = data.thresholds;
    $("#lead").innerHTML = `${esc(data.center_name)} · ${short(data.from)} to ${short(data.to)}${data.to < monthEnd(toM) && data.to === data.latest ? " (latest data)" : ""} · ${data.total} staff in ${data.sections.length} departments`;
    const swatch = (k) => `<span class="sw" style="background:#${data.categories[k][1]}"></span>`;
    $("#view").innerHTML = `
      <div class="toolbar">
        <select class="select" id="fDept" aria-label="Department"><option value="">All departments</option>${deptOptions(p.dept, { station: cur || null })}</select>
        <span class="grow"></span>
        <span class="muted rep-legend">${["notmark", "checkout", "leave", "late", "missing", "blank"].map((k) => `${swatch(k)}${esc(data.categories[k][0])} <b>${cnt[k] || 0}</b>`).join("")}</span>
      </div>
      <p class="muted rep-help">Red when attendance is not marked on ${th.notmark_min}+ days · salmon for ${th.checkout_min}+ days without check-out · green for ${th.leave_row_min}+ leave days · name in yellow for ${th.late_min_days}+ late arrivals or early departures.
        ${data.can_edit ? "Click a row to change its colour or remark (for example Biometric Attachment Blank), or to mark someone as contractual or PBE. Your changes go into the Excel and PDF." : ""}</p>
      <div class="sheet" id="sheet">${data.sections.map((s, si) => `
        <h3>${esc(s.title)}</h3>
        <table><thead><tr><th>NAME</th><th>P.NO</th><th>Designation</th>${s.months.map((m) => `<th>${esc(m.label)} (${m.days})</th>`).join("")}
          <th class="hco">Check out<br>Not Mark</th><th class="hco">Attendance<br>Not Mark</th><th class="hlv">On Leave</th><th>Remarks</th></tr></thead>
        <tbody>${s.rows.map((x, ri) => {
          const v = [x.name, x.pno, x.title, ...x.months.map((m, i) => (m === null || x.month_missing[i]) ? "" : m), x.checkout || "", x.notmark || "", x.leave || "", x.remark];
          return `<tr data-s="${si}" data-r="${ri}" ${data.can_edit ? `tabindex="0" role="button" aria-label="Edit ${esc(x.name)}"` : ""}>${v.map((c, i) => `<td class="${i > 2 ? "b" : ""} ${i === 1 || (i > 2 && i < v.length - 1) ? "n" : ""}" style="background:#${x.styles[i][0]};color:#${x.styles[i][1]}">${esc(String(c))}${i === v.length - 1 && x.edited ? ` <span class="ed" title="Changed by hand">✎</span>` : ""}</td>`).join("")}</tr>`;
        }).join("")}</tbody></table>`).join("") || `<div class="empty">No staff in this station.</div>`}</div>`;
    $("#fDept").onchange = (e) => setParam({ dept: e.target.value });
    if (!data.can_edit) return;
    const edit = (x) => {
      const m = modal(`${x.name} · ${x.pno}`, `
        <p class="muted" style="margin-top:0">${x.months.map((v, i) => `${esc(data.sections[0].months[i] ? data.sections[0].months[i].label : "")}: ${v ?? "–"}`).join(" · ")} · not marked ${x.notmark ?? "–"} · no check-out ${x.checkout ?? "–"} · leave ${x.leave ?? "–"} · late ${x.late_days} days${x.late_days ? ` (avg ${x.avg_late} min)` : ""} · left early ${x.early_days} days</p>
        <label class="field">Row colour<select class="select" id="rCat">${data.choices.map((k) => `<option value="${k}" ${(x.edited ? x.cat : "auto") === k ? "selected" : ""}>${CAT_LABEL[k]}${k === "auto" ? ` (${CAT_LABEL[x.auto_cat]})` : ""}</option>`).join("")}</select></label>
        <label class="field">Remarks<textarea class="input" id="rRem" rows="2">${esc(x.remark)}</textarea></label>
        <div class="muted" style="font-size:12px;margin:-4px 0 10px">Automatic remark: ${esc(x.auto_remark || "(none)")} <button class="btn btn-ghost sm" type="button" id="rAuto">Use automatic</button></div>
        ${data.can_type ? `<label class="field">Employment type (always)<select class="select" id="rType">${[["regular", "Regular"], ["contract", "Contractual (grey name)"], ["pbe", "PBE (pink P.NO)"]].map(([k, l]) => `<option value="${k}" ${x.type === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>` : ""}`,
      { foot: `<button class="btn" type="button" id="rReset">Back to automatic</button><span class="grow"></span><button class="btn" type="button" data-x2>Cancel</button><button class="btn btn-primary" type="button" id="rSave">Save</button>` });
      let useAuto = false;
      $("#rAuto", m.el).onclick = () => { $("#rRem", m.el).value = x.auto_remark; useAuto = true; };
      $("#rRem", m.el).oninput = () => { useAuto = false; };
      $("[data-x2]", m.el).onclick = m.close;
      const post = async (cat, remark) => {
        await api("/api/station-report/row", { method: "POST", body: JSON.stringify({ period: data.period, pno: x.pno, cat, remark }) });
        if (data.can_type && $("#rType", m.el) && $("#rType", m.el).value !== x.type)
          await api("/api/employee-type", { method: "POST", body: JSON.stringify({ pno: x.pno, type: $("#rType", m.el).value }) });
      };
      $("#rReset", m.el).onclick = async () => { try { await post("auto", null); m.close(); toast("Back to automatic"); render(); } catch (e) { m.err(e.message); } };
      $("#rSave", m.el).onclick = async () => {
        const rem = $("#rRem", m.el).value.trim();
        try { await post($("#rCat", m.el).value, useAuto || rem === x.auto_remark ? null : rem); m.close(); toast("Saved"); render(); } catch (e) { m.err(e.message); }
      };
    };
    $$("#sheet tr[data-r]").forEach((tr) => {
      const x = data.sections[+tr.dataset.s].rows[+tr.dataset.r];
      tr.onclick = () => edit(x);
      tr.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); edit(x); } };
    });
  }

  // ------------------------------------------------------------ SOP leave deduction
  async function viewSop(r) {
    const p = r.params, month = p.month || state.meta.latest_date.slice(0, 7), center = state.me.center || p.center || "";
    setTitle("Leave deduction (SOP)", `<input class="input" type="month" id="fMonth" value="${month}" max="${state.meta.today.slice(0, 7)}" aria-label="Month">` + stationSelect(center)
      + `<button class="btn" type="button" id="xX">${ICON.xls} Excel</button><button class="btn" type="button" id="xP">${ICON.pdf} PDF</button>`);
    $("#fMonth").onchange = (e) => e.target.value && setParam({ month: e.target.value, page: "" });
    const c = $("#fCenter"); if (c) c.onchange = (e) => setParam({ center: e.target.value, dept: "", page: "" });
    const exportQ = qs({ month, center, dept: p.dept, q: p.q });
    $("#xX").onclick = () => download(`/api/export/sop.xlsx?${exportQ}`);
    $("#xP").onclick = () => download(`/api/export/sop.pdf?${exportQ}`);
    loading();
    const data = await api(`/api/sop?${qs({ month, center, dept: p.dept, q: p.q, sort: p.sort, only: p.all ? "" : "1", page: p.page })}`);
    const rl = data.rules, t = data.totals;
    $("#lead").innerHTML = `${short(data.from)} to ${short(data.to)} · <b style="color:var(--text)">${t.leave_debit_total}</b> days of leave to debit · ${t.single_punch_days} days without check-out · ${t.absent_sop} absences under the SOP`;
    $("#view").innerHTML = `
      <div class="toolbar">
        <select class="select" id="fDept" aria-label="Department"><option value="">All departments</option>${deptOptions(p.dept, { station: center || null })}</select>
        <input class="input" id="fQ" placeholder="Search name or PNo" value="${esc(p.q || "")}" aria-label="Search">
        <label class="check" style="margin:0"><input type="checkbox" id="fAll" ${p.all ? "checked" : ""}> Show everyone</label>
        <span class="grow"></span>
        <select class="select" id="fSort" aria-label="Order">${[["debit", "Most leave to debit"], ["short", "Most short hours"], ["single", "Most days without check-out"], ["absent", "Most absences"], ["name", "Name"]].map(([v, l]) => `<option value="${v}" ${(p.sort || "debit") === v ? "selected" : ""}>${l}</option>`).join("")}</select>
      </div>
      <p class="muted rep-help">Late arrivals and early leaving are added up for the month. ${rl.extra_offsets_short ? "Extra hours worked beyond office timings are taken off. " : ""}Every ${rl.hours_per_leave} hours short is 1 earned leave (${rl.hours_per_leave_shift} hours for shift staff); the rest carries as hours.
        ${rl.short_leaves_free} short leaves a month cover up to ${rl.short_leave_minutes} minutes each; every further short leave is 1 day. ${rl.single_punch_is_absent ? "A day without check-in or check-out is an absence." : ""}</p>
      <section class="panel" id="sopT"></section>`;
    $("#fDept").onchange = (e) => setParam({ dept: e.target.value, page: "" });
    $("#fSort").onchange = (e) => setParam({ sort: e.target.value, page: "" });
    $("#fAll").onchange = (e) => setParam({ all: e.target.checked ? "1" : "", page: "" });
    let tq; $("#fQ").oninput = (e) => { clearTimeout(tq); tq = setTimeout(() => setParam({ q: e.target.value, page: "" }), 350); };
    const n = (v, warn) => v ? `<span style="${warn ? "color:var(--late);font-weight:600" : ""}">${v}</span>` : `<span class="muted">–</span>`;
    const cols = [
      { label: "Employee", cls: "name", html: (x) => `<b>${esc(x.name)}</b><small>${x.pno} · ${esc(x.title)}</small>` },
      { label: "Station / department", html: (x) => `${esc(x.center_name)}<br><small class="muted">${esc(x.dept_name)}</small>` },
      { label: "Staff", html: (x) => `${x.staff_type}<br><small class="muted">${x.hours_per_leave} h = 1 leave</small>` },
      { label: "Late", num: true, html: (x) => x.late_min ? `${hm(x.late_min)}<br><small class="muted">${x.late_days} day${x.late_days === 1 ? "" : "s"}</small>` : n(0) },
      { label: "Left early", num: true, html: (x) => x.early_min ? `${hm(x.early_min)}<br><small class="muted">${x.early_days} day${x.early_days === 1 ? "" : "s"}</small>` : n(0) },
      { label: "Extra worked", num: true, html: (x) => x.offset_min ? `−${hm(x.offset_min)}` : n(0) },
      { label: "Net short", num: true, html: (x) => x.net_short_min ? `<b>${hm(x.net_short_min)}</b>` : n(0) },
      { label: "Earned leave", num: true, html: (x) => n(x.el_deduct, true) },
      { label: "Short leaves", num: true, html: (x) => x.short_leaves ? `${x.short_leaves}${x.short_leaves_over ? ` <small style="color:var(--late)">(+${x.short_leaves_over} day)</small>` : ""}` : n(0) },
      { label: "Leave to debit", num: true, html: (x) => x.leave_debit_total ? `<b style="color:var(--late)">${x.leave_debit_total} day${x.leave_debit_total > 1 ? "s" : ""}</b>` : n(0) },
      { label: "Carried", num: true, html: (x) => x.carry_min ? hm(x.carry_min) : n(0) },
      { label: "No check-out", num: true, html: (x) => n(x.single_punch_days, true) },
      { label: "Absent (SOP)", num: true, html: (x) => n(x.absent_sop, x.absent_sop > 0) },
    ];
    $("#sopT").innerHTML = data.total ? table(cols, data.rows, { onRow: true }) + pager(data) : `<div class="empty">Nobody is short this month${p.all ? "" : `. <a href="#" id="showAll">Show everyone</a>`}.</div>`;
    wireTable($("#sopT"), data.rows, (x) => go("employee", { month }, x.pno));
    wirePager($("#sopT"));
    if ($("#showAll")) $("#showAll").onclick = (e) => { e.preventDefault(); setParam({ all: "1" }); };
  }

  // ------------------------------------------------------------ monthly
  const DAYCODE = { p: "present", l: "late", a: "absent", v: "leave", h: "holiday", o: "off", n: "pending" };
  async function viewMonthly(r) {
    const p = r.params, month = p.month || state.meta.latest_date.slice(0, 7), center = state.me.center || p.center || "";
    setTitle("Monthly summary", `<input class="input" type="month" id="fMonth" value="${month}" max="${state.meta.today.slice(0, 7)}" aria-label="Month">` + stationSelect(center));
    $("#fMonth").onchange = (e) => e.target.value && setParam({ month: e.target.value, page: "" });
    const c = $("#fCenter"); if (c) c.onchange = (e) => setParam({ center: e.target.value, dept: "", page: "" });
    loading();
    const sortKey = p.sort || "name", dir = p.dir || (sortKey === "name" ? "asc" : "desc");
    const data = await api(`/api/monthly?${qs({ month, center, dept: p.dept, q: p.q, sort: sortKey, dir, page: p.page })}`);
    const tot = data.totals;
    const exportQ = qs({ month, center, dept: p.dept, q: p.q });
    $("#lead").innerHTML = `${short(data.from)} to ${short(data.to)} · ${data.total} staff · attendance <b style="color:var(--text)">${tot.working_days ? ((100 * (tot.present + tot.late)) / tot.working_days).toFixed(1) : "–"}%</b> · ${tot.late} late arrivals · ${tot.absent} absences · ${hm(tot.ot_min)} overtime`;
    $("#view").innerHTML = `
      <div class="toolbar">
        <select class="select" id="fDept" aria-label="Department"><option value="">All departments</option>${deptOptions(p.dept, { station: center || null })}</select>
        <input class="input" id="fQ" placeholder="Search name or PNo" value="${esc(p.q || "")}" aria-label="Search">
        <span class="grow"></span>
        <a class="btn" href="#/sop?${qs({ month, center })}">${ICON.leave} Leave deduction (SOP)</a>
        <button class="btn" type="button" id="xPay" title="Overtime = time worked beyond the shift's hours">${ICON.xls} Overtime for payroll</button>
        <button class="btn" type="button" id="xX">${ICON.xls} Excel</button>
        <button class="btn" type="button" id="xP">${ICON.pdf} PDF</button>
      </div>
      <section class="panel" id="mon"></section>`;
    $("#fDept").onchange = (e) => setParam({ dept: e.target.value, page: "" });
    let t; $("#fQ").oninput = (e) => { clearTimeout(t); t = setTimeout(() => setParam({ q: e.target.value, page: "" }), 350); };
    $("#xX").onclick = () => download(`/api/export/monthly.xlsx?${exportQ}`);
    $("#xP").onclick = () => download(`/api/export/monthly.pdf?${exportQ}`);
    $("#xPay").onclick = () => download(`/api/export/payroll.xlsx?${exportQ}`);
    const cols = [
      { label: "Employee", sort: "name", cls: "name", html: (x) => `<b>${esc(x.name)}</b><small>${x.pno} · ${esc(x.center_name)} · ${esc(x.dept_name)}</small>` },
      { label: "Day by day", html: (x) => `<div class="heat" aria-hidden="true">${[...x.days].map((s) => `<i class="h-${DAYCODE[s]}"></i>`).join("")}</div>` },
      { label: "Attendance", sort: "rate", num: true, html: (x) => x.attendance_rate == null ? "–" : `<div class="bar-cell">${x.attendance_rate}%<span class="track"><span style="width:${x.attendance_rate}%;background:${x.attendance_rate >= 90 ? "var(--present)" : x.attendance_rate >= 80 ? "var(--late)" : "var(--absent)"}"></span></span></div>` },
      { label: "Late", sort: "late", num: true, html: (x) => x.late ? `${x.late} <small class="muted">(${hm(x.late_min)})</small>` : "0" },
      { label: "Absent", sort: "absent", num: true, html: (x) => x.absent ? `<b style="color:var(--absent)">${x.absent}</b>` : "0" },
      { label: "Leave", sort: "leave", num: true, html: (x) => x.leave ? `<span title="${esc(Object.entries(x.leave_by_type).map(([k, v]) => `${k}: ${v}`).join(", "))}">${x.leave}</span>` : "0" },
      { label: "Worked", sort: "worked", num: true, html: (x) => x.worked_min ? hm(x.worked_min) : "" },
      { label: "Overtime", sort: "ot", num: true, html: (x) => x.ot_min ? hm(x.ot_min) : "" },
      { label: "No punch-out", sort: "missing", num: true, html: (x) => x.missing_out || "" },
    ];
    $("#mon").innerHTML = table(cols, data.rows, { onRow: true, sortKey, sortDir: dir === "asc" ? 1 : -1, onSort: true }) + pager(data);
    wireTable($("#mon"), data.rows, (x) => go("employee", { month }, x.pno), (k) => setParam({ sort: k, dir: sortKey === k ? (dir === "asc" ? "desc" : "asc") : (k === "name" ? "asc" : "desc"), page: "" }));
    wirePager($("#mon"));
  }

  // ------------------------------------------------------------ employees
  async function viewEmployees(r) {
    const p = r.params, center = state.me.center || p.center || "";
    setTitle("Employees", stationSelect(center), `${state.meta.employee_count} staff on record`);
    const c = $("#fCenter"); if (c) c.onchange = (e) => setParam({ center: e.target.value, dept: "", page: "" });
    loading();
    const data = await api(`/api/employees?${qs({ center, dept: p.dept, q: p.q, page: p.page })}`);
    const edit = can("employees") && state.me.writes;
    $("#view").innerHTML = `
      <div class="toolbar">
        <select class="select" id="fDept" aria-label="Department"><option value="">All departments</option>${deptOptions(p.dept, { station: center || null })}</select>
        <input class="input" id="fQ" placeholder="Search name, PNo or designation" value="${esc(p.q || "")}" aria-label="Search" style="min-width:260px">
        <span class="grow"></span>
        ${edit ? `<button class="btn" type="button" id="trSel" disabled>${ICON.swap} Transfer selected</button><button class="btn btn-primary" type="button" id="addEmp">${ICON.plus} Add employee</button>` : ""}
      </div>
      <section class="panel" id="emp"></section>
      <p class="muted" style="font-size:12.5px">Attendance figures cover the 30 days up to ${short(data.as_of)}.</p>`;
    $("#fDept").onchange = (e) => setParam({ dept: e.target.value, page: "" });
    let t; $("#fQ").oninput = (e) => { clearTimeout(t); t = setTimeout(() => setParam({ q: e.target.value, page: "" }), 350); };
    const sel = new Set();
    const cols = [
      ...(edit ? [{ label: "", html: (x) => `<input type="checkbox" data-sel="${x.pno}" aria-label="Select ${esc(x.name)}" style="accent-color:var(--bronze)">` }] : []),
      { label: "PNo", key: "pno" },
      { label: "Name", cls: "name", html: (x) => `<b>${esc(x.name)}</b><small>${esc(x.title)}</small>` },
      { label: "Station", key: "center_name" }, { label: "Department", key: "dept_name" },
      { label: "Shift", html: (x) => `<span class="muted">${esc(x.shift)}</span>` },
      { label: `On ${short(data.as_of)}`, html: (x) => pill(x.today) },
      { label: "Attendance (30 days)", num: true, html: (x) => x.rate_30d == null ? "–" : `${x.rate_30d}%` },
      { label: "Late days", num: true, key: "late_30d" },
    ];
    $("#emp").innerHTML = table(cols, data.rows, { onRow: true }) + pager(data);
    wireTable($("#emp"), data.rows, (x) => go("employee", {}, x.pno));
    wirePager($("#emp"));
    $$("[data-sel]").forEach((cb) => { cb.addEventListener("click", (e) => e.stopPropagation()); cb.onchange = () => { cb.checked ? sel.add(+cb.dataset.sel) : sel.delete(+cb.dataset.sel); $("#trSel").disabled = !sel.size; $("#trSel").lastChild.textContent = sel.size ? ` Transfer ${sel.size} selected` : " Transfer selected"; }; });
    if (edit) {
      $("#addEmp").onclick = () => employeeModal(null);
      $("#trSel").onclick = () => transferModal([...sel]);
    }
  }

  function employeeModal(emp) {
    const isNew = !emp;
    const m = modal(isNew ? "Add employee" : `Edit ${emp.name}`, `
      <div class="row2"><label class="field">Personal number (PNo)<input class="input" id="ePno" inputmode="numeric" value="${isNew ? "" : emp.pno}" ${isNew ? "" : "disabled"}></label>
        <label class="field">Designation<input class="input" id="eTitle" value="${esc(isNew ? "" : emp.title)}"></label></div>
      <label class="field">Full name<input class="input" id="eName" value="${esc(isNew ? "" : emp.name)}"></label>
      ${isNew ? `<label class="field">Department<select class="select" id="eDept"><option value="">Choose…</option>${deptOptions(null, { station: state.me.center || null })}</select></label>` : ""}
      <label class="field">Usual shift<select class="select" id="eTt">${ttOptions(isNew ? "" : emp.tt, "Use the department's shift")}</select></label>
      ${isNew ? `<p class="hint-line" style="margin:0">The PNo must match the ID enrolled on the ZKTeco device, or their punches won't be linked.</p>` : ""}`,
      { foot: `<button class="btn" type="button" data-x2>Cancel</button><button class="btn btn-primary" type="button" id="eSave">${isNew ? "Add employee" : "Save changes"}</button>` });
    $("[data-x2]", m.el).onclick = m.close;
    $("#eSave", m.el).onclick = async () => {
      const body = { pno: $("#ePno", m.el).value.trim(), name: $("#eName", m.el).value, title: $("#eTitle", m.el).value, tt: $("#eTt", m.el).value };
      if (isNew) body.dept = $("#eDept", m.el).value;
      try {
        if (isNew) await post("/api/employees", body); else await post(`/api/employees/${emp.pno}`, body, "PUT");
        m.close(); toast(isNew ? "Employee added" : "Changes saved"); state.meta = await api("/api/meta"); render();
      } catch (e) { m.err(e.message); }
    };
  }
  function transferModal(pnos, label) {
    const m = modal("Transfer", `
      <p style="margin:0">${label ? esc(label) : `${pnos.length} employee${pnos.length > 1 ? "s" : ""}`} will move to the department you choose. Their past attendance stays as it is.</p>
      <label class="field">New department<select class="select" id="tDept"><option value="">Choose…</option>${deptOptions(null)}</select></label>
      <p class="hint-line" style="margin:0">Administrators of both stations get a notification.</p>`,
      { foot: `<button class="btn" type="button" data-x2>Cancel</button><button class="btn btn-primary" type="button" id="tSave">Transfer</button>` });
    $("[data-x2]", m.el).onclick = m.close;
    $("#tSave", m.el).onclick = async () => {
      try { await post("/api/transfer", { pnos, dept: $("#tDept", m.el).value }); m.close(); toast("Transferred"); state.meta = await api("/api/meta"); render(); }
      catch (e) { m.err(e.message); }
    };
  }

  async function viewEmployee(r) {
    const pno = r.id, month = r.params.month || state.meta.latest_date.slice(0, 7);
    setTitle("Employee profile", `<button class="btn btn-icon" id="mPrev" aria-label="Previous month">${ICON.left}</button><input class="input" type="month" id="fMonth" value="${month}" max="${state.meta.today.slice(0, 7)}" aria-label="Month"><button class="btn btn-icon" id="mNext" aria-label="Next month" ${month >= state.meta.today.slice(0, 7) ? "disabled" : ""}>${ICON.right}</button>`);
    const mshift = (n) => { const [y, m] = month.split("-").map(Number); const d = new Date(y, m - 1 + n, 1); setParam({ month: isoD(d).slice(0, 7) }); };
    $("#mPrev").onclick = () => mshift(-1); $("#mNext").onclick = () => mshift(1);
    $("#fMonth").onchange = (e) => e.target.value && setParam({ month: e.target.value });
    loading();
    let data;
    try { data = await api(`/api/employee/${pno}?month=${month}`); }
    catch (e) { $("#view").innerHTML = `<div class="empty">${esc(e.message)} <a href="#/employees">Back to employees</a></div>`; return; }
    const e = data.employee, s = data.summary, s90 = data.summary_90d;
    const first = parseD(data.from), lead = (first.getDay() + 6) % 7;
    const wk = data.weekday_late, wkMax = Math.max(10, ...wk.filter((v) => v != null));
    const w = state.me.writes, amend = w && (can("amend") || can("request")), editE = w && can("employees");
    $("#view").innerHTML = `
      <div class="stack">
        <section class="panel">
          <div class="profile"><div class="avatar">${esc(initials(e.name))}</div>
            <div><h2>${esc(e.name)}</h2><div class="meta">${e.pno} · ${esc(e.title)} · ${esc(e.dept_name)}, ${esc(e.center_name)}</div><div class="meta">Shift this month: ${esc(data.shift?.name || "")}</div></div>
            <div class="right">
              ${amend ? `<button class="btn btn-primary" id="eAm">${ICON.plus} Amendment</button>` : ""}
              ${editE ? `<button class="btn" id="eEdit">${ICON.edit} Edit</button><button class="btn" id="eTr">${ICON.swap} Transfer</button>` : ""}
              <button class="btn" id="xX">${ICON.xls} Excel</button><button class="btn" id="xP">${ICON.pdf} PDF</button></div></div>
          <div class="stats">
            <div><b>${s.attendance_rate ?? "–"}${s.attendance_rate != null ? "%" : ""}</b><span>attendance</span></div>
            <div><b>${s.present + s.late}</b><span>days present</span></div>
            <div><b style="color:var(--late)">${s.late}</b><span>days late (${hm(s.late_min)})</span></div>
            <div><b style="color:var(--absent)">${s.absent}</b><span>days absent</span></div>
            <div><b style="color:var(--leave)">${s.leave}</b><span>days on leave</span></div>
            <div><b>${hm(s.ot_min)}</b><span>overtime</span></div>
          </div>
        </section>
        <div class="grid-2">
          <section class="panel"><div class="panel-head"><h2>${MONTHS[first.getMonth()]} ${first.getFullYear()}</h2>${amend ? `<span class="sub">Select a day to add an amendment for it</span>` : ""}</div><div class="panel-body">
            <div class="cal">${DOW.map((x) => `<div class="dow">${x}</div>`).join("")}${"<div class='day blank'></div>".repeat(lead)}
              ${data.days.map((x) => `<div class="day ${x.status}" ${amend ? `role="button" tabindex="0" data-day="${x.date}" style="cursor:pointer"` : ""} title="${STATUS[x.status].label}${x.flags.length ? " · " + x.flags.map((f) => FLAGS[f] || f).join(", ") : ""}${x.notes ? " · " + esc(x.notes) : ""}"><div class="dn">${parseD(x.date).getDate()}${x.manual || x.notes ? "<span title='Amended'>✎</span>" : ""}</div><div class="s">${x.status === "late" ? `+${x.late_min}m` : x.status === "leave" ? esc(x.leave_type || "Leave") : x.status === "holiday" ? "Holiday" : STATUS[x.status].label}</div><div class="tm">${x.in ? `${x.in}–${x.out || "?"}` : ""}</div></div>`).join("")}
            </div></div></section>
          <div class="stack">
            <section class="panel"><div class="panel-head"><h2>Leave in ${data.year}</h2></div><div class="panel-body">
              <div class="kv-grid">${data.balances.map((b) => `<div class="bal"><b>${b.used}${b.quota != null ? `<small style="font-size:13px;color:var(--muted)"> / ${b.quota}</small>` : ""}</b><span>${esc(b.name)}${b.quota != null ? ` · ${Math.max(0, b.quota - b.used)} left` : ""}</span>${b.quota != null ? `<div class="meter"><i style="width:${Math.min(100, (100 * b.used) / b.quota)}%;${b.used >= b.quota ? "background:var(--absent)" : ""}"></i></div>` : ""}</div>`).join("") || `<span class="muted">No leave types found.</span>`}</div>
            </div></section>
            <section class="panel"><div class="panel-head"><h2>Habits</h2><span class="sub">Last 90 days</span></div><div class="panel-body">
              <dl class="kv">
                <dt>Usual arrival</dt><dd>${data.typical_arrival || "–"} <span class="muted">(shift starts ${data.shift?.start || "–"})</span></dd>
                <dt>Attendance</dt><dd>${s90.attendance_rate ?? "–"}%</dd>
                <dt>Late arrivals</dt><dd>${s90.late} days</dd>
                <dt>Forgot to punch out</dt><dd>${s90.missing_out} days</dd>
                <dt>Overtime</dt><dd>${hm(s90.ot_min)}</dd>
              </dl>
              <h3 style="font-size:13.5px;margin:20px 0 8px">How often late, by weekday</h3>
              <div class="wk">${wk.map((v, i) => `<div><span>${v == null ? "" : v + "%"}</span><i style="height:${v == null ? 0 : Math.max(2, (v / wkMax) * 80)}px;${v == null ? "background:transparent" : ""}"></i><span>${DOW[i]}</span></div>`).join("")}</div>
            </div></section>
          </div>
        </div>
        ${data.requests.length ? `<section class="panel"><div class="panel-head"><h2>Amendments</h2><a class="right" href="#/requests?pno=${e.pno}">See all</a></div>${requestTable(data.requests, true)}</section>` : ""}
      </div>`;
    const empObj = { pno: e.pno, name: e.name, title: e.title, center_name: e.center_name, dept_name: e.dept_name, tt: data.default_shift };
    $("#xX").onclick = () => download(`/api/export/employee/${pno}.xlsx?month=${month}`);
    $("#xP").onclick = () => download(`/api/export/employee/${pno}.pdf?month=${month}`);
    if ($("#eAm")) $("#eAm").onclick = () => amendModal({ emp: empObj });
    if ($("#eEdit")) $("#eEdit").onclick = () => employeeModal(empObj);
    if ($("#eTr")) $("#eTr").onclick = () => transferModal([e.pno], `${e.name} (${e.dept_name}, ${e.center_name})`);
    $$("[data-day]").forEach((d) => { const f = () => amendModal({ emp: empObj, date: d.dataset.day }); d.onclick = f; d.onkeydown = (ev) => (ev.key === "Enter" || ev.key === " ") && (ev.preventDefault(), f()); });
    wireRequestActions($("#view"));
  }

  // ------------------------------------------------------------ amendments
  function requestTable(rows, compact) {
    if (!rows.length) return `<div class="empty">No amendments here.</div>`;
    return `<div class="table-wrap"><table class="data"><thead><tr>${compact ? "" : "<th>Employee</th>"}<th>What</th><th>Reason</th><th>Entered by</th><th>Status</th><th>Files</th><th></th></tr></thead><tbody>
      ${rows.map((x) => `<tr>
        ${compact ? "" : `<td class="name"><a href="#/employee/${x.pno}"><b>${esc(x.name)}</b></a><small>${x.pno} · ${esc(x.station)}</small></td>`}
        <td><b>${esc(x.code_name || "")}</b><br><small class="muted">${short(x.from)}${x.to !== x.from ? " – " + short(x.to) : ""}${x.in || x.out ? ` · ${x.in || ""}${x.out ? "–" + x.out : ""}` : ""}</small></td>
        <td style="max-width:280px">${esc(x.reason || "")}${x.approved_by ? `<br><small class="muted">Approved by ${esc(x.approved_by)}</small>` : ""}${x.note ? `<br><small class="muted">Note: ${esc(x.note)}</small>` : ""}</td>
        <td><small>${esc(x.requested_by)}<br><span class="muted">${esc(x.requested_at)}</span>${x.days_late ? `<br><span class="flag warn" title="SOP: a forgotten punch is reported the next day through the Head of Department">Reported ${x.days_late} working day${x.days_late > 1 ? "s" : ""} late</span>` : ""}${x.decided_by && x.status !== "applied" || (x.decided_by && x.decided_by !== x.requested_by) ? `<br><span class="muted">Decided: ${esc(x.decided_by)}</span>` : ""}</small></td>
        <td><span class="status st-${REQ_STATUS[x.status][1]}">${REQ_STATUS[x.status][0]}</span></td>
        <td>${x.files.map((f) => `<a href="/api/files/${f.id}" download>${ICON.clip}${esc(f.name)}</a>`).join("<br>")}</td>
        <td style="white-space:nowrap">${x.can_decide && state.me.writes ? `<button class="btn" data-approve="${x.id}">${ICON.check} Approve</button> <button class="btn" data-reject="${x.id}">Reject</button>` : ""}
          ${x.can_undo && state.me.writes ? `<button class="btn" data-undo="${x.id}" data-what="${esc(x.what)}">Undo</button>` : ""}</td>
      </tr>`).join("")}</tbody></table></div>`;
  }
  function wireRequestActions(root) {
    $$("[data-approve]", root).forEach((b) => b.onclick = async () => {
      try { await post(`/api/requests/${b.dataset.approve}/decide`, { approve: true }); toast("Approved and applied"); render(); } catch (e) { toast(e.message); }
    });
    $$("[data-reject]", root).forEach((b) => b.onclick = () => {
      const m = modal("Reject amendment", `<label class="field">Reason for rejecting (sent to the person who asked)<textarea class="input" id="rNote" maxlength="300"></textarea></label>`,
        { foot: `<button class="btn" type="button" data-x2>Cancel</button><button class="btn btn-primary" type="button" id="rOk">Reject</button>` });
      $("[data-x2]", m.el).onclick = m.close;
      $("#rOk", m.el).onclick = async () => { try { await post(`/api/requests/${b.dataset.reject}/decide`, { approve: false, note: $("#rNote", m.el).value }); m.close(); toast("Rejected"); render(); } catch (e) { m.err(e.message); } };
    });
    $$("[data-undo]", root).forEach((b) => b.onclick = async () => {
      if (!(await confirmBox("Undo amendment", `This removes what was written for: <b>${esc(b.dataset.what)}</b>. The record of it stays in the audit log.`, "Undo amendment", true))) return;
      try { await post(`/api/requests/${b.dataset.undo}/undo`, {}); toast("Amendment undone"); render(); } catch (e) { toast(e.message); }
    });
  }
  async function viewRequests(r) {
    const p = r.params, st = p.status ?? "pending";
    setTitle("Amendments", (can("amend") || can("request")) && state.me.writes ? `<button class="btn btn-primary" id="newAm">${ICON.plus} New amendment</button>` : "",
      "Leave, missing punches and other day codes. They are written the same way the old software writes them.");
    if ($("#newAm")) $("#newAm").onclick = () => amendModal();
    loading();
    const data = await api(`/api/requests?${qs({ pno: p.pno })}`);
    if (!data.ready) { $("#view").innerHTML = `<div class="readonly-note">The SmartAttend tables are not in the database yet. ${can("settings") ? `Create them from <a href="#/settings">Settings</a>.` : "Ask an administrator."}</div>`; return; }
    const cnt = (k) => data.rows.filter((x) => !k || x.status === k).length;
    const tabs = [["pending", "Waiting for approval"], ["applied", "Applied"], ["rejected", "Rejected"], ["undone", "Undone"], ["", "All"]];
    const rows = data.rows.filter((x) => !st || x.status === st);
    $("#view").innerHTML = `${readonlyNote()}
      <div class="tabs" role="tablist">${tabs.map(([k, l]) => `<button role="tab" type="button" data-tab="${k}" aria-selected="${st === k}">${l}<span class="badge ${k === "pending" && cnt("pending") ? "" : "soft"}">${cnt(k)}</span></button>`).join("")}</div>
      ${p.pno ? `<p class="muted">Showing one employee. <a href="#/requests">Show everyone</a></p>` : ""}
      <section class="panel" id="reqs">${requestTable(rows)}</section>`;
    $$("[data-tab]").forEach((b) => b.onclick = () => setParam({ status: b.dataset.tab }));
    wireRequestActions($("#reqs"));
  }

  // ------------------------------------------------------------ leave balances
  async function viewLeave(r) {
    const p = r.params, center = state.me.center || p.center || "", year = p.year || state.meta.latest_date.slice(0, 4);
    const years = [0, 1, 2].map((i) => String(+state.meta.today.slice(0, 4) - i));
    setTitle("Leave balances", `<select class="select" id="fYear" aria-label="Year">${years.map((y) => `<option ${y === year ? "selected" : ""}>${y}</option>`).join("")}</select>` + stationSelect(center),
      "Counted from the leave recorded for each person, the same way the old software checks the casual leave limit.");
    $("#fYear").onchange = (e) => setParam({ year: e.target.value, page: "" });
    const c = $("#fCenter"); if (c) c.onchange = (e) => setParam({ center: e.target.value, page: "" });
    loading();
    const data = await api(`/api/leave-balances?${qs({ year, center, q: p.q, page: p.page, sort: p.sort })}`);
    $("#view").innerHTML = `
      <div class="toolbar"><input class="input" id="fQ" placeholder="Search name or PNo" value="${esc(p.q || "")}" aria-label="Search" style="min-width:260px"><span class="grow"></span>
        ${can("settings") ? `<a class="btn" href="#/settings">${ICON.gear} Leave limits</a>` : ""}</div>
      <section class="panel" id="lv"></section>`;
    let t; $("#fQ").oninput = (e) => { clearTimeout(t); t = setTimeout(() => setParam({ q: e.target.value, page: "" }), 350); };
    const cols = [
      { label: "Employee", cls: "name", html: (x) => `<b>${esc(x.name)}</b><small>${x.pno} · ${esc(x.title)}</small>` },
      { label: "Station / department", html: (x) => `${esc(x.center_name)}<br><small class="muted">${esc(x.dept_name)}</small>` },
      ...data.codes.map((cd) => ({ label: cd.name + (data.quotas[cd.id] != null ? ` (of ${data.quotas[cd.id]})` : ""), sort: String(cd.id), num: true, html: (x) => {
        const u = x.used[String(cd.id)] || 0, q = data.quotas[String(cd.id)];
        return q != null ? `<div class="bar-cell">${u}<span class="track"><span style="width:${Math.min(100, (100 * u) / q)}%;background:${u >= q ? "var(--absent)" : u >= q * .75 ? "var(--late)" : "var(--leave)"}"></span></span></div>` : (u || "");
      } })),
    ];
    $("#lv").innerHTML = table(cols, data.rows, { onRow: true, sortKey: p.sort, sortDir: -1, onSort: true }) + pager(data);
    wireTable($("#lv"), data.rows, (x) => go("employee", {}, x.pno), (k) => setParam({ sort: k, page: "" }));
    wirePager($("#lv"));
  }

  // ------------------------------------------------------------ shifts and roster
  async function viewShifts(r) {
    const p = r.params, month = p.month || state.meta.latest_date.slice(0, 7);
    const edit = can("shifts") && state.me.writes;
    setTitle("Shifts and roster", edit ? `<button class="btn btn-primary" id="addTt">${ICON.plus} Add shift</button>` : "",
      "Shift timings, and which shift each person or department works in a month.");
    loading();
    const tts = await api("/api/timetables");
    const dayList = (t) => t.offdays.length ? t.offdays.map((d) => WEEKDAYS[d].slice(0, 3)).join(", ") : "None";
    const cols = [
      { label: "Shift", cls: "name", html: (t) => `<b>${esc(t.name)}</b>` },
      { label: "Hours", html: (t) => `${t.start}–${t.end}` },
      { label: "Late after", num: true, html: (t) => `${t.late} min` },
      { label: "Early leave before end", num: true, html: (t) => `${t.early} min` },
      { label: "Weekly off", html: (t) => dayList(t) },
      { label: "Half day", html: (t) => t.halfday != null && t.hd_start ? `${WEEKDAYS[t.halfday]} ${t.hd_start}–${t.hd_end}` : "<span class='muted'>None</span>" },
      { label: "Staff", num: true, key: "employees" },
      ...(edit ? [{ label: "", html: (t) => `<button class="btn" data-edit-tt="${t.id}">${ICON.edit} Edit</button>` }] : []),
    ];
    $("#view").innerHTML = `${readonlyNote()}
      <section class="panel"><div class="panel-head"><h2>Shifts</h2></div><div class="panel-body" style="padding:8px 0 0">${table(cols, tts)}</div></section>
      <section class="panel" style="margin-top:16px"><div class="panel-head"><h2>Monthly roster</h2><span class="sub">Choose a department to see and change its shifts for a month</span></div>
        <div class="panel-body"><div class="toolbar">
          <input class="input" type="month" id="rMonth" value="${month}" aria-label="Month">
          <select class="select" id="rDept" aria-label="Department" style="min-width:280px"><option value="">Choose a department…</option>${deptOptions(p.dept, { station: state.me.center || null })}</select>
        </div><div id="roster"></div></div></section>`;
    $$("[data-edit-tt]").forEach((b) => b.onclick = () => ttModal(tts.find((t) => String(t.id) === b.dataset.editTt)));
    if ($("#addTt")) $("#addTt").onclick = () => ttModal(null);
    $("#rMonth").onchange = (e) => setParam({ month: e.target.value });
    $("#rDept").onchange = (e) => setParam({ dept: e.target.value });
    if (!p.dept) return;
    const ro = await api(`/api/roster?${qs({ month, dept: p.dept })}`);
    const sel = new Set();
    $("#roster").innerHTML = `
      ${edit ? `<div class="toolbar" style="background:var(--panel-2);border:1px solid var(--line-2);border-radius:10px;padding:10px 12px">
        <span>Whole department in ${MONTHS[+month.slice(5) - 1]}:</span><select class="select" id="rDeptTt">${ttOptions(ro.dept_tt, "Each person's usual shift")}</select><button class="btn" id="rDeptSave">Apply</button>
        <span class="grow"></span><span id="rSelLbl" class="muted">Select people below to give them a shift for this month</span>
        <select class="select" id="rTt" disabled>${ttOptions("", "Back to usual shift")}</select><button class="btn btn-primary" id="rApply" disabled>Apply to selected</button></div>` : ""}
      ${table([
        ...(edit ? [{ label: "", html: (x) => `<input type="checkbox" data-rsel="${x.pno}" aria-label="Select ${esc(x.name)}" style="accent-color:var(--bronze)">` }] : []),
        { label: "Employee", cls: "name", html: (x) => `<b>${esc(x.name)}</b><small>${x.pno} · ${esc(x.title)}</small>` },
        { label: "Usual shift", html: (x) => `<span class="muted">${esc(x.default_name)}</span>` },
        { label: `Shift in ${MONTHS[+month.slice(5) - 1]}`, html: (x) => `<b>${esc(x.effective)}</b>${x.month_tt ? ` <span class="tag">Roster</span>` : ro.dept_tt ? ` <span class="tag">Department</span>` : ""}` },
      ], ro.rows)}`;
    if (!edit) return;
    $$("[data-rsel]").forEach((cb) => cb.onchange = () => {
      cb.checked ? sel.add(+cb.dataset.rsel) : sel.delete(+cb.dataset.rsel);
      $("#rTt").disabled = $("#rApply").disabled = !sel.size; $("#rSelLbl").textContent = sel.size ? `${sel.size} selected` : "Select people below to give them a shift for this month";
    });
    $("#rApply").onclick = async () => { try { await post("/api/roster", { month, pnos: [...sel], tt: $("#rTt").value || "default" }); toast("Roster saved"); render(); } catch (e) { toast(e.message); } };
    $("#rDeptSave").onclick = async () => { try { await post("/api/roster", { month, dept: p.dept, tt: $("#rDeptTt").value || "default" }); toast("Department shift saved"); render(); } catch (e) { toast(e.message); } };
  }
  function ttModal(t) {
    const m = modal(t ? `Edit ${t.name}` : "Add shift", `
      <label class="field">Name<input class="input" id="tName" value="${esc(t ? t.name : "")}" placeholder="e.g. Morning (08:00-16:00)"></label>
      <div class="row2"><label class="field">Starts<input class="input" type="time" id="tStart" value="${t ? t.start : "09:00"}"></label><label class="field">Ends<input class="input" type="time" id="tEnd" value="${t ? t.end : "17:00"}"></label></div>
      <div class="row2"><label class="field">Late after (minutes)<input class="input" type="number" min="0" id="tLate" value="${t ? t.late : 15}"></label><label class="field">Left early if before end by (minutes)<input class="input" type="number" min="0" id="tEarly" value="${t ? t.early : 15}"></label></div>
      <div class="row2"><label class="field">Weekly off<select class="select" id="tOff1">${dayOptions(t ? t.offdays[0] : 5)}</select></label><label class="field">Second weekly off<select class="select" id="tOff2">${dayOptions(t ? t.offdays[1] : 6)}</select></label></div>
      <label class="field">Half day<select class="select" id="tHd">${dayOptions(t ? t.halfday : "", "No half day")}</select></label>
      <div class="row2"><label class="field">Half day starts<input class="input" type="time" id="tHs" value="${t && t.hd_start ? t.hd_start : ""}"></label><label class="field">Half day ends<input class="input" type="time" id="tHe" value="${t && t.hd_end ? t.hd_end : ""}"></label></div>
      ${t && t.employees ? `<p class="hint-line warn" style="margin:0">${t.employees} people use this shift. Changes apply to their attendance from now on and when past days are worked out again.</p>` : ""}`,
      { foot: `<button class="btn" type="button" data-x2>Cancel</button><button class="btn btn-primary" type="button" id="tSave">${t ? "Save changes" : "Add shift"}</button>` });
    $("[data-x2]", m.el).onclick = m.close;
    $("#tSave", m.el).onclick = async () => {
      const v = (id) => $(id, m.el).value;
      try {
        await post("/api/timetables", { id: t && t.id, name: v("#tName"), start: v("#tStart"), end: v("#tEnd"), late: v("#tLate"), early: v("#tEarly"),
          offdays: [v("#tOff1"), v("#tOff2")].filter((x) => x !== ""), halfday: v("#tHd"), hd_start: v("#tHs"), hd_end: v("#tHe") });
        m.close(); toast("Shift saved"); state.meta = await api("/api/meta"); render();
      } catch (e) { m.err(e.message); }
    };
  }

  // ------------------------------------------------------------ holidays
  async function viewHolidays(r) {
    const p = r.params, year = p.year || state.meta.today.slice(0, 4);
    const years = [-1, 0, 1].map((i) => String(+state.meta.today.slice(0, 4) + i));
    const edit = can("holidays") && state.me.writes;
    setTitle("Gazetted holidays", `<select class="select" id="fYear" aria-label="Year">${years.map((y) => `<option ${y === year ? "selected" : ""}>${y}</option>`).join("")}</select>${edit ? `<button class="btn btn-primary" id="addH">${ICON.plus} Add holiday</button>` : ""}`,
      "Staff who work on a double-pay holiday get their hours counted twice in the payroll export.");
    $("#fYear").onchange = (e) => setParam({ year: e.target.value });
    loading();
    const data = await api(`/api/holidays?year=${year}`);
    const cols = [
      { label: "Date", html: (h) => `<b>${nice(h.date)}</b>` },
      { label: "Holiday", key: "name" },
      { label: "Stations", html: (h) => h.all ? "All stations" : esc(h.station_names.join(", ")) },
      { label: "Double pay", html: (h) => h.double ? `<span class="status st-present">Yes</span>` : `<span class="muted">No</span>` },
      ...(edit ? [{ label: "", html: (h) => `<button class="btn" data-eh="${h.id}">${ICON.edit} Edit</button> <button class="btn" data-dh="${h.id}">Delete</button>` }] : []),
    ];
    $("#view").innerHTML = `${readonlyNote()}<section class="panel">${table(cols, data.rows)}</section>`;
    if ($("#addH")) $("#addH").onclick = () => holidayModal(null);
    $$("[data-eh]").forEach((b) => b.onclick = () => holidayModal(data.rows.find((h) => String(h.id) === b.dataset.eh)));
    $$("[data-dh]").forEach((b) => b.onclick = async () => {
      const h = data.rows.find((x) => String(x.id) === b.dataset.dh);
      if (!(await confirmBox("Delete holiday", `Delete <b>${esc(h.name)}</b> on ${nice(h.date)}? That day becomes a normal working day for attendance.`, "Delete holiday", true))) return;
      try { await api(`/api/holidays/${h.id}`, { method: "DELETE" }); toast("Holiday deleted"); render(); } catch (e) { toast(e.message); }
    });
  }
  function holidayModal(h) {
    const m = modal(h ? "Edit holiday" : "Add holiday", `
      <div class="row2"><label class="field">Date<input class="input" type="date" id="hDate" value="${h ? h.date : ""}"></label><label class="field">Name<input class="input" id="hName" value="${esc(h ? h.name : "")}" placeholder="e.g. Quaid-e-Azam Day"></label></div>
      <label class="check"><input type="checkbox" id="hDouble" ${h && h.double ? "checked" : ""}> Double pay for anyone who works that day</label>
      <label class="check"><input type="checkbox" id="hAll" ${!h || h.all ? "checked" : ""}> All stations</label>
      <div id="hSt" style="display:${!h || h.all ? "none" : "grid"};grid-template-columns:1fr 1fr;gap:6px">${state.meta.centers.map((c) => `<label class="check"><input type="checkbox" value="${c.id}" ${h && h.stations.includes(c.id) ? "checked" : ""}> ${esc(c.name)}</label>`).join("")}</div>`,
      { foot: `<button class="btn" type="button" data-x2>Cancel</button><button class="btn btn-primary" type="button" id="hSave">${h ? "Save changes" : "Add holiday"}</button>` });
    $("[data-x2]", m.el).onclick = m.close;
    $("#hAll", m.el).onchange = (e) => $("#hSt", m.el).style.display = e.target.checked ? "none" : "grid";
    $("#hSave", m.el).onclick = async () => {
      const stations = $$("#hSt input:checked", m.el).map((x) => +x.value);
      if (!$("#hAll", m.el).checked && !stations.length) return m.err("Tick at least one station, or All stations.");
      try {
        await post("/api/holidays", { id: h && h.id, date: $("#hDate", m.el).value, name: $("#hName", m.el).value, double: $("#hDouble", m.el).checked, all: $("#hAll", m.el).checked, stations });
        m.close(); toast("Holiday saved"); render();
      } catch (e) { m.err(e.message); }
    };
  }

  // ------------------------------------------------------------ users and roles
  async function viewUsers(r) {
    const tab = r.params.tab || "users";
    setTitle("Users and roles", "", "Users are shared with the old software: changes here show up there too.");
    loading();
    const [u, rl] = await Promise.all([api("/api/users"), api("/api/roles")]);
    const w = state.me.writes;
    $("#view").innerHTML = `${readonlyNote()}<div class="tabs" role="tablist"><button role="tab" type="button" data-tab="users" aria-selected="${tab === "users"}">Users<span class="badge soft">${u.rows.length}</span></button><button role="tab" type="button" data-tab="roles" aria-selected="${tab === "roles"}">Roles and permissions</button></div><div id="uBody"></div>`;
    $$("[data-tab]").forEach((b) => b.onclick = () => setParam({ tab: b.dataset.tab }));
    if (tab === "users") {
      $("#uBody").innerHTML = `${w ? `<div class="toolbar"><span class="grow"></span><button class="btn btn-primary" id="addU">${ICON.plus} Add user</button></div>` : ""}<section class="panel">${table([
        { label: "User", cls: "name", html: (x) => `<b>${esc(x.name || x.login)}</b><small>${esc(x.login)}</small>` },
        { label: "Role", key: "role_name" }, { label: "Station", key: "center_name" },
        { label: "Approves for", html: (x) => x.dept_names.length ? `<small>${esc(x.dept_names.join(", "))}</small>` : "<span class='muted'>–</span>" },
        { label: "Status", html: (x) => x.enabled ? `<span class="status st-present">Active</span>` : `<span class="status st-off">Switched off</span>` },
        ...(w ? [{ label: "", html: (x) => `<button class="btn" data-eu="${x.id}">${ICON.edit} Edit</button>` }] : []),
      ], u.rows)}</section>`;
      if ($("#addU")) $("#addU").onclick = () => userModal(null, u);
      $$("[data-eu]").forEach((b) => b.onclick = () => userModal(u.rows.find((x) => String(x.id) === b.dataset.eu), u));
    } else {
      const P = rl.permissions;
      $("#uBody").innerHTML = `<section class="panel"><div class="table-wrap"><table class="data matrix"><thead><tr><th>Role</th>${Object.values(P).map((l) => `<th style="white-space:normal;min-width:90px">${esc(l)}</th>`).join("")}</tr></thead>
        <tbody>${rl.roles.map((ro) => `<tr><td><b>${esc(ro.name)}</b></td>${Object.keys(P).map((k) => `<td><input type="checkbox" data-role="${ro.id}" data-perm="${k}" ${ro.perms.includes(k) ? "checked" : ""} ${w ? "" : "disabled"} aria-label="${esc(ro.name)}: ${esc(P[k])}"></td>`).join("")}</tr>`).join("")}</tbody></table></div>
        ${w ? `<div class="pager" style="justify-content:space-between"><span><input class="input" id="newRole" placeholder="New role name" style="width:220px"> <button class="btn" id="addRole">${ICON.plus} Add role</button></span><button class="btn btn-primary" id="saveRoles">Save permissions</button></div>` : ""}</section>
        <p class="muted" style="font-size:12.5px">Department heads approve amendments only for the departments ticked on their user. Without "See every station", a user sees only their own station.</p>`;
      if (!w) return;
      $("#saveRoles").onclick = async () => {
        try {
          for (const ro of rl.roles) await post("/api/roles", { id: ro.id, perms: $$(`[data-role="${ro.id}"]:checked`).map((x) => x.dataset.perm) });
          toast("Permissions saved"); render();
        } catch (e) { toast(e.message); }
      };
      $("#addRole").onclick = async () => { const n = $("#newRole").value.trim(); if (!n) return; try { await post("/api/roles", { name: n, perms: ["request"] }); toast("Role added"); render(); } catch (e) { toast(e.message); } };
    }
  }
  function userModal(x, u) {
    const isNew = !x;
    const m = modal(isNew ? "Add user" : `Edit ${x.name || x.login}`, `
      <div class="row2"><label class="field">Username<input class="input" id="uLogin" value="${esc(x ? x.login : "")}" autocomplete="off"></label><label class="field">Full name<input class="input" id="uName" value="${esc(x ? x.name : "")}"></label></div>
      <div class="row2"><label class="field">Role<select class="select" id="uRole">${isNew ? `<option value="" selected disabled>Choose a role</option>` : ""}${u.roles.map((r) => `<option value="${r.id}" ${x && x.role === r.id ? "selected" : ""}>${esc(r.name)}${r.all ? " (sees every station)" : ""}</option>`).join("")}</select></label>
        <label class="field">Station<select class="select" id="uCenter">${state.meta.center_rows.map((c) => `<option value="${c.id}" ${x && x.center === c.id ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label></div>
      ${u.channels.length ? `<label class="field">Channel<select class="select" id="uChannel">${u.channels.map((c) => `<option value="${c.id}" ${x && x.channel === c.id ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>` : ""}
      <p class="hint-line" id="uScope" style="margin:-6px 0 12px"></p>
      <label class="field">Approves amendments for (department heads)<select class="select" id="uDepts" multiple size="6">${deptOptions(null)}</select></label>
      <p class="hint-line" style="margin:-8px 0 0">Hold Ctrl to choose more than one department.</p>
      <label class="check"><input type="checkbox" id="uEnabled" ${!x || x.enabled ? "checked" : ""}> Account is active</label>
      <div class="row2"><label class="field">${isNew ? "Password" : "New password (leave empty to keep)"}<input class="input" type="password" id="uPw" autocomplete="new-password"></label><label class="field">Type it again<input class="input" type="password" id="uPw2" autocomplete="new-password"></label></div>
      <label class="check"><input type="checkbox" id="uLegacy"> Also use this password in the old AttendanceReport software. The old software needs it stored as plain text, so only tick this while both programs are in use.</label>`,
      { wide: true, foot: `<button class="btn" type="button" data-x2>Cancel</button><button class="btn btn-primary" type="button" id="uSave">${isNew ? "Add user" : "Save changes"}</button>` });
    if (x) $$("#uDepts option", m.el).forEach((o) => o.selected = x.depts.includes(+o.value));
    const scopeHint = () => {
      const r = u.roles.find((ro) => String(ro.id) === $("#uRole", m.el).value), st = $("#uCenter", m.el);
      $("#uScope", m.el).innerHTML = !r ? "" : r.all ? `<b>Sees every station.</b> Give this role only to people who need all of PTV.`
        : `Sees only <b>${esc(st.options[st.selectedIndex] ? st.options[st.selectedIndex].text : "")}</b> staff.`;
    };
    $("#uRole", m.el).onchange = scopeHint; $("#uCenter", m.el).onchange = scopeHint; scopeHint();
    $("[data-x2]", m.el).onclick = m.close;
    $("#uSave", m.el).onclick = async () => {
      const v = (id) => $(id, m.el) ? $(id, m.el).value : "";
      if (!v("#uRole")) return m.err("Choose a role. Only roles marked \u201csees every station\u201d can see other stations.");
      if (v("#uPw") !== v("#uPw2")) return m.err("The two passwords don't match.");
      try {
        await post("/api/users", { id: x && x.id, login: v("#uLogin"), name: v("#uName"), role: v("#uRole"), center: v("#uCenter"), channel: v("#uChannel") || 1,
          depts: $$("#uDepts option", m.el).filter((o) => o.selected).map((o) => +o.value), enabled: $("#uEnabled", m.el).checked,
          password: v("#uPw"), legacy_password: $("#uLegacy", m.el).checked });
        m.close(); toast(isNew ? "User added" : "User saved"); render();
      } catch (e) { m.err(e.message); }
    };
  }

  // ------------------------------------------------------------ audit log
  async function viewAudit(r) {
    const p = r.params;
    setTitle("Audit log", "", "Every change made through SmartAttend: who, when and what. Entries can't be edited or deleted.");
    loading();
    const data = await api(`/api/audit?${qs({ q: p.q, from: p.from, to: p.to })}`);
    if (!data.ready) { $("#view").innerHTML = `<div class="readonly-note">The audit log table is not in the database yet. Create the SmartAttend tables from Settings.</div>`; return; }
    const det = (d) => {
      if (!d) return "";
      if (d.what) return esc(d.what) + (d.approved_by ? ` · approved by ${esc(d.approved_by)}` : "") + (d.note ? ` · ${esc(d.note)}` : "");
      if (d.from && d.to) return `${esc(d.name || "")}: ${esc(d.from)} → ${esc(d.to)}`;
      return `<span class="json">${esc(JSON.stringify(d, null, 1).replace(/[{}"]/g, "").trim())}</span>`;
    };
    $("#view").innerHTML = `<div class="toolbar"><input class="input" id="fQ" placeholder="Search" value="${esc(p.q || "")}" aria-label="Search" style="min-width:260px">
        <label class="field" style="flex-direction:row;align-items:center;gap:6px">From<input class="input" type="date" id="fFrom" value="${esc(p.from || "")}"></label>
        <label class="field" style="flex-direction:row;align-items:center;gap:6px">To<input class="input" type="date" id="fTo" value="${esc(p.to || "")}"></label></div>
      <section class="panel">${table([
        { label: "When", html: (x) => `<span style="white-space:nowrap">${esc(x.LogTime.slice(0, 16))}</span>` },
        { label: "Who", key: "UserName" },
        { label: "What happened", html: (x) => `<b>${esc(x.Action[0].toUpperCase() + x.Action.slice(1))}</b>` },
        { label: "Details", html: (x) => det(x.Details) },
      ], data.rows)}</section>`;
    let t; $("#fQ").oninput = (e) => { clearTimeout(t); t = setTimeout(() => setParam({ q: e.target.value }), 350); };
    $("#fFrom").onchange = (e) => setParam({ from: e.target.value }); $("#fTo").onchange = (e) => setParam({ to: e.target.value });
  }

  async function viewDevices() {
    setTitle("Devices", "", "ZKTeco units across all stations");
    loading();
    const devs = await api("/api/devices");
    const off = devs.filter((d) => d.status === "offline").length;
    const cols = [
      { label: "Station", key: "center_name" },
      { label: "Device", html: (d) => `<b>${esc(d.serial)}</b><br><small class="muted">Machine ${esc(d.sensor)}</small>` },
      { label: "Status", html: (d) => d.status === "online" ? `<span class="status st-present"><span class="dot" style="background:var(--present)"></span>Reporting</span>` : `<span class="status st-absent"><span class="dot" style="background:var(--absent)"></span>Silent ${Math.round(d.hours_silent)} h</span>` },
      { label: "Last punch", key: "last_punch" },
      { label: "Punches, last 14 days", html: (d) => { const m = Math.max(1, ...d.last_14_days); return `<div class="spark" aria-label="${d.last_14_days.join(", ")}">${d.last_14_days.map((v, i) => `<i class="${i === 13 ? "today" : v ? "" : "zero"}" style="height:${Math.max(2, (v / m) * 26)}px" title="${i === 13 ? "Today" : (13 - i) + " days ago"}: ${v}"></i>`).join("")}</div>`; } },
      { label: "Last 24 h", num: true, key: "punches_24h" },
      { label: "Last 7 days", num: true, key: "punches_7d" },
    ];
    $("#view").innerHTML = `
      <div class="toolbar"><div class="muted">${devs.length} devices. ${off ? `<b style="color:var(--absent)">${off} not sending data.</b> Check power and network at the station, then the PBAServer sync service.` : "All devices sent data in the last 24 hours."}</div></div>
      <section class="panel" id="dev"></section>`;
    $("#dev").innerHTML = table(cols, devs);
  }

  // ------------------------------------------------------------ settings
  async function viewSettings() {
    setTitle("Settings", "", `SmartAttend ${esc(state.meta.version || "")} for PTV`);
    if (!can("settings")) { $("#view").innerHTML = `<div class="empty">Only administrators can change settings.</div>`; return; }
    loading();
    const s = await api("/api/settings");
    let mode = s.mode;
    const leaveCodes = state.meta.codes.filter((c) => c.behaviour === "leave");
    const sa = s.sa_tables || {}, saReady = Object.values(sa).length && Object.values(sa).every(Boolean);
    $("#view").innerHTML = `
      <div class="stack" style="max-width:900px">
        <section class="panel"><div class="panel-head"><h2>Database</h2><span class="sub">Where attendance data is read from</span></div><div class="panel-body">
          <div class="seg" role="group" aria-label="Data source"><button type="button" data-mode="demo">Demo data</button><button type="button" data-mode="sqlserver">SQL Server (Biometric)</button></div>
          <div id="ssBox" style="margin-top:16px"></div>
          <div id="dbNote" style="margin-top:14px"></div>
          <div style="display:flex;gap:8px;margin-top:16px;flex-wrap:wrap"><button class="btn" id="test">Test connection</button><button class="btn" id="schemaBtn">Check database structure</button><button class="btn btn-primary" id="save">Save and reconnect</button></div>
          <div id="schemaBox"></div>
        </div></section>

        <section class="panel"><div class="panel-head"><h2>Making changes</h2><span class="sub">Amendments, shifts, holidays, employees and users</span></div><div class="panel-body">
          <label class="check"><input type="checkbox" id="allowW" ${s.allow_writes ? "checked" : ""}> Allow SmartAttend to write to the database</label>
          <p class="hint-line">SmartAttend writes leave, missing punches, rosters, holidays, employees and users in the same tables and format as the old software, so both programs show the same thing. Switch this on after the structure check shows everything matches.</p>
          <div class="note ${saReady ? "ok" : "bad"}">${saReady ? "SmartAttend's own tables (amendments, attachments, audit log, permissions) are in the database." : `SmartAttend's own tables are missing: ${Object.entries(sa).filter(([, v]) => !v).map(([k]) => k).join(", ") || "connect first"}.`}</div>
          ${saReady ? "" : `<button class="btn" id="mkTables" style="margin-top:10px">Create SmartAttend tables</button><p class="hint-line">If this fails, ask IT to run <b>sql/smartattend-tables.sql</b> on the server.</p>`}
        </div></section>

        <section class="panel"><div class="panel-head"><h2>Overtime</h2><span class="sub">Used on screens and in the payroll export</span></div><div class="panel-body">
          <p class="hint-line" style="margin-top:0">Overtime is the time worked beyond the shift's hours that day. On a weekly off or holiday all worked time counts.</p>
          <div class="form-grid">
            <label class="field">Count overtime from (minutes)<input class="input" type="number" min="0" id="otThr" value="${s.overtime.threshold_min}"></label>
            <label class="field">Round overtime down to<select class="select" id="otRnd">${[[0, "Exact minutes"], [15, "15 minutes"], [30, "30 minutes"], [60, "Whole hours"]].map(([v, l]) => `<option value="${v}" ${+s.overtime.round_to_min === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
          </div>
        </div></section>

        <section class="panel"><div class="panel-head"><h2>Leave limits per year</h2></div><div class="panel-body">
          <div class="form-grid">${leaveCodes.map((c) => `<label class="field">${esc(c.name)}<input class="input" type="number" min="0" data-quota="${c.id}" value="${s.leave_quota[c.id] ?? (state.meta.quotas[c.id] ?? "")}" placeholder="No limit"></label>`).join("")}</div>
          <p class="hint-line">Leave beyond the limit can't be entered, as in the old software (which stops casual leave at 21).</p>
        </div></section>

        <section class="panel"><div class="panel-head"><h2>Day codes</h2><span class="sub">What each entry in the Leaves list means</span></div><div class="panel-body" style="padding-top:6px">
          <p class="hint-line">SmartAttend guessed these from the names. Correct any that are wrong.</p>
          ${table([{ label: "Code", html: (c) => `<b>${c.id}</b>` }, { label: "Name", key: "name" },
            { label: "Meaning", html: (c) => `<select class="select" data-beh="${c.id}">${Object.entries(BEHAVIOUR).map(([k, l]) => `<option value="${k}" ${(s.code_behaviour[c.id] || c.behaviour) === k ? "selected" : ""}>${l}</option>`).join("")}</select>` }], state.meta.codes)}
          <label class="field" style="margin-top:14px;max-width:420px">How weekly off days are numbered in TimeTable<select class="select" id="offConv"><option value="sun1" ${s.offday_convention === "sun1" ? "selected" : ""}>1 = Sunday … 7 = Saturday</option><option value="mon0" ${s.offday_convention === "mon0" ? "selected" : ""}>0 = Monday … 6 = Sunday</option></select></label>
        </div></section>

        <section class="panel"><div class="panel-head"><h2>iPhone and phones</h2><span class="sub">Open SmartAttend on a phone connected to the office Wi-Fi</span></div><div class="panel-body">
          <label class="check"><input type="checkbox" id="phoneOn" ${s.phone.enabled ? "checked" : ""}> Let phones on the office network open SmartAttend from this computer</label>
          ${s.phone.restart_needed ? `<div class="note">Close SmartAttend and open it again to ${s.phone.enabled ? "switch phone access on" : "switch phone access off"}. If Windows asks about the firewall, choose <b>Allow</b>.</div>` : ""}
          ${s.phone.live ? (s.phone.urls.length ? `<p style="margin:10px 0 4px">On the iPhone, open Safari and type:</p>${s.phone.urls.map((u) => `<div class="phone-url">${esc(u)}</div>`).join("")}
            <p class="hint-line">Then tap Share → <b>Add to Home Screen</b>. SmartAttend gets its own PTV icon and opens full screen. Sign in with the same username and password. This computer must stay on with SmartAttend open.</p>`
            : `<div class="note bad">Phone access is on, but this computer is not connected to a network.</div>`) : ""}
          <p class="hint-line">Each person sees only what their own account allows. After 5 wrong passwords a phone has to wait 5 minutes.</p>
        </div></section>

        <section class="panel"><div class="panel-head"><h2>Biometric SOP</h2><span class="sub">Office Orders HPP/271/190 and HPP/271/2171, Circulars of 2017 and 2024</span></div><div class="panel-body">
          <div class="form-grid">
            <label class="field">Short hours that make 1 earned leave (general staff)<input class="input" type="number" min="1" id="sopH" value="${s.sop.hours_per_leave}"></label>
            <label class="field">Short hours that make 1 earned leave (shift staff)<input class="input" type="number" min="1" id="sopHS" value="${s.sop.hours_per_leave_shift}"></label>
            <label class="field">Short leaves allowed a month<input class="input" type="number" min="0" id="sopSL" value="${s.sop.short_leaves_free}"></label>
            <label class="field">Minutes covered by one short leave<input class="input" type="number" min="0" id="sopSLM" value="${s.sop.short_leave_minutes}"></label>
          </div>
          <label class="check"><input type="checkbox" id="sopSingle" ${s.sop.single_punch_is_absent ? "checked" : ""}> A day without check-in or check-out counts as absence</label>
          <label class="check"><input type="checkbox" id="sopOff" ${s.sop.extra_offsets_short ? "checked" : ""}> Hours worked beyond office timings are set against late arrival and early leaving</label>
          <p class="hint-line">Used by Monthly → Leave deduction (SOP). The 15-minute grace comes from each shift's InThreshold in TimeTable. Shift staff are people who mostly work a shift starting outside 07:00–11:00 or shorter than 7 hours. A day code named "Short leave" is treated as a short leave.</p>
        </div></section>

        <section class="panel"><div class="panel-head"><h2>Assistant and devices</h2></div><div class="panel-body">
          <p class="muted" style="margin-top:0">Without a key, the assistant uses its built-in English and Roman Urdu understanding and works offline. With a Claude API key it understands more freely worded questions. Only the question text is sent, never employee data.</p>
          <div class="form-grid">
            <label class="field">Claude API key<input class="input" id="aiKey" type="password" placeholder="${s.ai.has_key ? "Key saved. Type to replace." : "sk-ant-…"}"></label>
            <label class="field">Model<input class="input" id="aiModel" value="${esc(s.ai.model || "")}"></label>
            <label class="field">Mark a device silent after (hours)<input class="input" id="offH" type="number" min="1" value="${s.device_offline_hours}"></label>
          </div>
        </div></section>
        <div><button class="btn btn-primary" id="save2">Save settings</button></div>
      </div>`;
    const drawSS = () => {
      $$("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.mode === mode));
      $("#ssBox").innerHTML = mode === "sqlserver" ? `
        <div class="form-grid">
          <label class="field">Server<input class="input" id="ssServer" placeholder="192.168.27.31" value="${esc(s.sqlserver.server)}"></label>
          <label class="field">Database<input class="input" id="ssDb" value="${esc(s.sqlserver.database)}"></label>
          <label class="field">Username<input class="input" id="ssUser" value="${esc(s.sqlserver.user)}" autocomplete="off"></label>
          <label class="field">Password<input class="input" id="ssPw" type="password" value="${esc(s.sqlserver.password)}" autocomplete="off"></label>
          <label class="field full">ODBC driver<select class="select" id="ssDrv">${[["auto", "Automatic (newest installed)"], ["SQL Server", "SQL Server (built into Windows, used by the old software)"], ["ODBC Driver 17 for SQL Server", "ODBC Driver 17 for SQL Server"], ["ODBC Driver 18 for SQL Server", "ODBC Driver 18 for SQL Server"]].map(([v, l]) => `<option value="${v}" ${s.sqlserver.driver === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
          <label class="full check"><input type="checkbox" id="ssTrusted" ${s.sqlserver.trusted ? "checked" : ""}> Use Windows sign-in instead of username and password</label>
        </div>
        <p class="muted" style="font-size:12.5px">The old AttendanceReport software connects to 192.168.27.31. For a named instance write 192.168.27.31\\INSTANCE.</p>`
        : `<p class="muted" style="margin:0">Sample data for the 13 PTV stations. Use this to try the software before connecting the live database.</p>`;
    };
    drawSS();
    $$("[data-mode]").forEach((b) => b.onclick = () => { mode = b.dataset.mode; drawSS(); $("#dbNote").innerHTML = ""; $("#schemaBox").innerHTML = ""; });
    const body = () => ({
      mode, device_offline_hours: +$("#offH").value || 24, allow_writes: $("#allowW").checked,
      sqlserver: mode === "sqlserver" ? { server: $("#ssServer").value, database: $("#ssDb").value, user: $("#ssUser").value, password: $("#ssPw").value, driver: $("#ssDrv").value, trusted: $("#ssTrusted").checked } : {},
      ai: { anthropic_api_key: $("#aiKey").value || null, model: $("#aiModel").value },
      overtime: { threshold_min: $("#otThr").value, round_to_min: $("#otRnd").value },
      leave_quota: Object.fromEntries($$("[data-quota]").map((i) => [i.dataset.quota, i.value])),
      code_behaviour: Object.fromEntries($$("[data-beh]").map((i) => [i.dataset.beh, i.value])),
      offday_convention: $("#offConv").value, phone_access: $("#phoneOn").checked,
      sop: { hours_per_leave: $("#sopH").value, hours_per_leave_shift: $("#sopHS").value, short_leaves_free: $("#sopSL").value,
        short_leave_minutes: $("#sopSLM").value, single_punch_is_absent: $("#sopSingle").checked, extra_offsets_short: $("#sopOff").checked },
    });
    $("#test").onclick = async () => {
      $("#dbNote").innerHTML = `<div class="note">Connecting…</div>`;
      const r = await post("/api/settings/test", body());
      $("#dbNote").innerHTML = `<div class="note ${r.ok ? "ok" : "bad"}">${esc(r.message)}</div>`;
    };
    $("#schemaBtn").onclick = async () => {
      $("#schemaBox").innerHTML = `<div class="note" style="margin-top:14px">Reading the database structure…</div>`;
      const r = await post("/api/settings/schema", body());
      if (!r.ok) { $("#schemaBox").innerHTML = `<div class="note bad" style="margin-top:14px">${esc(r.message)}</div>`; return; }
      const rows = r.report.map((t) => {
        const miss = t.columns.filter((c) => !c.found);
        const req = !t.found ? t.note === "required" : miss.some((c) => c.note === "required");
        const st = !t.found ? `<span class="status st-${req ? "absent" : "late"}">Table not found</span>` : miss.length ? `<span class="status st-${req ? "absent" : "late"}">${miss.length} column${miss.length > 1 ? "s" : ""} not found</span>` : `<span class="status st-present">Matches</span>`;
        const det = !t.found ? (t.note === "required" ? "SmartAttend needs this table." : `Optional: without it ${esc(t.note)}.`)
          : miss.map((c) => `<b>${esc(c.column)}</b>${c.suggest ? ` (maybe ${c.suggest.map(esc).join(" or ")})` : ""}${c.note && c.note !== "required" ? `: optional, ${esc(c.note)}` : ""}`).join("<br>");
        return `<tr><td><b>${esc(t.table)}</b></td><td>${st}</td><td class="muted" style="font-size:12.5px">${det}</td></tr>`;
      }).join("");
      $("#schemaBox").innerHTML = `
        <div class="note ${r.missing ? "bad" : "ok"}" style="margin-top:14px">${r.missing ? `Found ${r.tables} tables. ${r.missing} required name${r.missing > 1 ? "s" : ""} differ from what SmartAttend expects. Download the report and send it, and the names will be matched.` : `Found ${r.tables} tables. Everything SmartAttend needs is there.`}</div>
        <div class="table-wrap" style="margin-top:10px;border:1px solid var(--line)"><table class="data"><thead><tr><th>Table</th><th>Result</th><th>Details</th></tr></thead><tbody>${rows}</tbody></table></div>
        <button class="btn" id="schemaDl" style="margin-top:10px">${ICON.pdf} Download structure report</button>
        <p class="muted" style="font-size:12.5px;margin:6px 0 0">The report lists table and column names, and the names of stations, departments, shifts and leave types. It contains no staff, attendance or password data.</p>`;
      $("#schemaDl").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([r.text], { type: "text/plain" })); a.download = "biometric-structure.txt"; document.body.appendChild(a); a.click(); a.remove(); };
    };
    if ($("#mkTables")) $("#mkTables").onclick = async () => { const r = await post("/api/settings/create-tables", body()); toast(r.message); if (r.ok) render(); };
    const save = async () => { await post("/api/settings", body()); toast("Settings saved"); state.insightsCache = {}; await boot(); };
    $("#save").onclick = save; $("#save2").onclick = save;
  }

  // ------------------------------------------------------------ assistant
  const SUGGEST = ["Aaj kaun late aaya?", "Is mahine sab se zyada late kaun aaya?", "Konsi device offline hai?", "Who is absent in Karachi today?", "Overtime top 10 last month", "Koi ajeeb pattern?"];
  const chatLog = [];
  function openAssistant(prefill) {
    if ($(".drawer")) { $("#askIn").focus(); return; }
    const back = document.createElement("div"); back.className = "drawer-back";
    const dr = document.createElement("aside"); dr.className = "drawer"; dr.setAttribute("role", "dialog"); dr.setAttribute("aria-label", "Ask about attendance");
    dr.innerHTML = `
      <div class="drawer-head">${ICON.spark.replace("<svg", '<svg width="20" height="20" style="color:var(--brand)"')}<div><h2>Ask about attendance</h2><div class="engine">English or Roman Urdu</div></div><button class="btn btn-icon btn-ghost" style="margin-left:auto" id="askClose" aria-label="Close">${ICON.x}</button></div>
      <div class="chat" id="chat"></div>
      <form class="composer" id="askForm"><input class="input" id="askIn" placeholder="e.g. Lahore mein is hafte kitne log absent the?" autocomplete="off"><button class="btn btn-primary btn-icon" aria-label="Ask">${ICON.send}</button></form>`;
    document.body.append(back, dr);
    const close = () => { back.remove(); dr.remove(); document.removeEventListener("keydown", esc_); };
    const esc_ = (e) => e.key === "Escape" && close();
    document.addEventListener("keydown", esc_);
    back.onclick = close; $("#askClose").onclick = close;
    drawChat();
    $("#askForm").onsubmit = (e) => { e.preventDefault(); const q = $("#askIn").value.trim(); if (q) { $("#askIn").value = ""; askQ(q); } };
    $("#askIn").focus();
    if (prefill) askQ(prefill);
  }
  function drawChat() {
    const el = $("#chat"); if (!el) return;
    el.innerHTML = chatLog.length ? chatLog.map((m) => m.q ? `<div class="msg-q">${esc(m.q)}</div>` : m.pending ? `<div class="typing">Working it out…</div>` : m.error ? `<div class="msg-a"><div class="txt">${esc(m.error)}</div></div>` :
      `<div class="msg-a"><div class="txt">${esc(m.a.answer)}</div>${m.a.table && m.a.table.rows.length ? `<div class="mini">${table(m.a.table.columns.map((c, i) => ({ label: c, html: (r) => esc(r[i]) })), m.a.table.rows.slice(0, 50))}</div>${m.a.table.rows.length > 50 ? `<div class="muted" style="font-size:12px;margin-top:4px">Showing 50 of ${m.a.table.rows.length}.</div>` : ""}` : ""}${m.a.link ? `<a class="go" href="${esc(m.a.link)}" data-close>Open full report</a>` : ""}</div>`).join("")
      : `<div class="muted">Ask in plain words. A few to start with:</div><div class="suggest">${SUGGEST.map((s) => `<button type="button">${esc(s)}</button>`).join("")}</div>`;
    $$(".suggest button", el).forEach((b) => b.onclick = () => askQ(b.textContent));
    $$("[data-close]", el).forEach((a) => a.addEventListener("click", () => { $(".drawer-back")?.click(); }));
    el.scrollTop = el.scrollHeight;
  }
  async function askQ(q) {
    chatLog.push({ q }); const pend = { pending: true }; chatLog.push(pend); drawChat();
    try { const a = await api("/api/ask", { method: "POST", body: JSON.stringify({ question: q }) }); Object.assign(pend, { pending: false, a }); }
    catch (e) { Object.assign(pend, { pending: false, error: e.message }); }
    drawChat();
  }
  document.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && state.me) { e.preventDefault(); openAssistant(); } });

  // ------------------------------------------------------------ render loop
  const VIEWS = { dashboard: viewDashboard, attendance: viewAttendance, monthly: viewMonthly, employees: viewEmployees, employee: viewEmployee,
    devices: viewDevices, settings: viewSettings, requests: viewRequests, leave: viewLeave, shifts: viewShifts, holidays: viewHolidays,
    users: viewUsers, audit: viewAudit, report: viewReport, sop: viewSop };
  async function render() {
    if (!state.me) return;
    const r = route();
    const nav = r.name === "employee" ? "employees" : r.name;
    $$("[data-nav]").forEach((a) => a.dataset.nav === nav ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
    const pb = $("#planBtn"); if (pb) PLANNING.some(([k]) => k === nav) ? pb.setAttribute("aria-current", "page") : pb.removeAttribute("aria-current");
    $$(".modal-back,.menu,.drop,.notes").forEach((x) => x.remove());
    try { await (VIEWS[r.name] || viewDashboard)(r); }
    catch (e) { if (e.message !== "signed out") $("#view").innerHTML = `<div class="empty">Couldn't load this page: ${esc(e.message)}. Check that the SmartAttend service is running, then <a href="javascript:location.reload()">reload</a>.</div>`; }
  }
  window.addEventListener("hashchange", render);
  // redraw the map and chart when the window is maximised, made full screen or resized
  let resizeT, lastW = window.innerWidth;
  window.addEventListener("resize", () => {
    clearTimeout(resizeT);
    resizeT = setTimeout(() => {
      if (Math.abs(window.innerWidth - lastW) < 40 || !state.me || $(".modal-back")) return;
      lastW = window.innerWidth;
      if (route().name === "dashboard" && $("#bigRate")) viewDashboard(route(), true);
    }, 350);
  });

  async function boot() {
    state.meta = await api("/api/meta");
    renderShell();
    await render();
  }
  (async () => {
    try { state.me = await api("/api/me"); await boot(); }
    catch (e) { if (!state.me) renderLogin(); }
  })();
})();
