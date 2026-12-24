"use strict";

// ---------- helpers ----------
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const ICONS = {
  search: "M15.5 14h-.79l-.28-.27A6.47 6.47 0 0 0 16 9.5 6.5 6.5 0 1 0 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z",
  grid: "M3 3h8v8H3zm10 0h8v8h-8zM3 13h8v8H3zm10 0h8v8h-8z",
  table: "M3 3h18v18H3V3zm2 2v4h14V5H5zm0 6v3h6v-3H5zm8 0v3h6v-3h-6zm-8 5v3h6v-3H5zm8 0v3h6v-3h-6z",
  filter: "M10 18h4v-2h-4v2zM3 6v2h18V6H3zm3 7h12v-2H6v2z",
  plus: "M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z",
  close: "M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z",
  dots: "M12 8a2 2 0 1 0 0-4 2 2 0 0 0 0 4zm0 2a2 2 0 1 0 0 4 2 2 0 0 0 0-4zm0 6a2 2 0 1 0 0 4 2 2 0 0 0 0-4z",
  pencil: "M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zM20.71 7.04a1 1 0 0 0 0-1.41l-2.34-2.34a1 1 0 0 0-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z",
  logs: "M14 2H6c-1.1 0-2 .9-2 2v16c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2V8l-6-6zm2 16H8v-2h8v2zm0-4H8v-2h8v2zm-3-5V3.5L18.5 9H13z",
  online: "M21 2H3c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h7v2H8v2h8v-2h-2v-2h7c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm0 14H3V4h18v12z",
  offline: "M21 16V4H8.83l-2-2H21c1.1 0 2 .9 2 2v12c0 .76-.39 1.43-.98 1.79L20.83 16H21zM1.39 1.73 0 3.12l1.03 1.03C1.01 4.23 1 4.31 1 4.4V16c0 1.1.9 2 2 2h7v2H8v2h8v-2h-2v-2h1.73l4.15 4.15 1.39-1.39L1.39 1.73zM3 16V6.12L12.88 16H3z",
  lock: "M18 8h-1V6c0-2.76-2.24-5-5-5S7 3.24 7 6v2H6c-1.1 0-2 .9-2 2v10c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2V10c0-1.1-.9-2-2-2zm-6 9c-1.1 0-2-.9-2-2s.9-2 2-2 2 .9 2 2-.9 2-2 2zm3.1-9H8.9V6c0-1.71 1.39-3.1 3.1-3.1 1.71 0 3.1 1.39 3.1 3.1v2z",
  info: "M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-6h2v6zm0-8h-2V7h2v2z",
  lan: "M13 22h8v-7h-3v-4h-5V9h3V2H8v7h3v2H6v4H3v7h8v-7H8v-2h8v2h-3z",
  chip: "M15 9H9v6h6V9zm-2 4h-2v-2h2v2zm8-2V9h-2V7c0-1.1-.9-2-2-2h-2V3h-2v2h-2V3H9v2H7c-1.1 0-2 .9-2 2v2H3v2h2v2H3v2h2v2c0 1.1.9 2 2 2h2v2h2v-2h2v2h2v-2h2c1.1 0 2-.9 2-2v-2h2v-2h-2v-2h2zm-4 6H7V7h10v10z",
  firmware: "M18 2h-8L4.02 8 4 20c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm-6 6h-2V4h2v4zm3 0h-2V4h2v4zm3 0h-2V4h2v4z",
  clock: "M11.99 2C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2zM12 20c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8zm.5-13H11v6l5.25 3.15.75-1.23-4.5-2.67z",
  radio: "M7.76 16.24C6.67 15.16 6 13.66 6 12s.67-3.16 1.76-4.24l1.42 1.42C8.45 9.9 8 10.9 8 12c0 1.1.45 2.1 1.17 2.83l-1.41 1.41zm8.48 0C17.33 15.16 18 13.66 18 12s-.67-3.16-1.76-4.24l-1.42 1.42C15.55 9.9 16 10.9 16 12c0 1.1-.45 2.1-1.17 2.83l1.41 1.41zM12 10c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm8 2c0 2.21-.9 4.21-2.35 5.65l1.42 1.42C20.88 17.26 22 14.76 22 12s-1.12-5.26-2.93-7.07l-1.42 1.42A7.94 7.94 0 0 1 20 12zM6.35 6.35 4.93 4.93C3.12 6.74 2 9.24 2 12s1.12 5.26 2.93 7.07l1.42-1.42C4.9 16.21 4 14.21 4 12s.9-4.21 2.35-5.65z",
  upload: "M5 20h14v-2H5v2zm0-10h4v6h6v-6h4l-7-7-7 7z",
  save: "M17 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14c1.1 0 2-.9 2-2V7l-4-4zm-5 16c-1.66 0-3-1.34-3-3s1.34-3 3-3 3 1.34 3 3-1.34 3-3 3zm3-10H5V5h10v4z",
  back: "M20 11H7.83l5.59-5.59L12 4l-8 8 8 8 1.41-1.41L7.83 13H20v-2z",
  download: "M19 9h-4V3H9v6H5l7 7 7-7zM5 18v2h14v-2H5z",
  check: "M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z",
  validate: "M16.59 7.58 10 14.17l-3.59-3.58L5 12l5 5 8-8zM12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm0 18c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8z",
  alert: "M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z",
  history: "M13 3a9 9 0 0 0-9 9H1l3.89 3.89.07.14L9 12H6c0-3.87 3.13-7 7-7s7 3.13 7 7-3.13 7-7 7c-1.93 0-3.68-.79-4.94-2.06l-1.42 1.42A8.954 8.954 0 0 0 13 21a9 9 0 0 0 0-18zm-1 5v5l4.28 2.54.72-1.21-3.5-2.08V8H12z",
  broom: "M19.36 2.72l1.42 1.42-5.72 5.71c1.07 1.54 1.22 3.39.32 4.59L9.06 8.12c1.2-.9 3.05-.75 4.59.32l5.71-5.72M5.93 17.57c-2.01-2.01-3.24-4.41-3.58-6.65l4.88-2.09 7.44 7.44-2.09 4.88c-2.24-.34-4.64-1.57-6.65-3.58z",
  trash: "M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z",
  key: "M12.65 10A5.99 5.99 0 0 0 7 6c-3.31 0-6 2.69-6 6s2.69 6 6 6a5.99 5.99 0 0 0 5.65-4H17v4h4v-4h2v-4H12.65zM7 14c-1.1 0-2-.9-2-2s.9-2 2-2 2 .9 2 2-.9 2-2 2z",
  wifi: "M1 9l2 2c4.97-4.97 13.03-4.97 18 0l2-2C16.93 2.93 7.08 2.93 1 9zm8 8 3 3 3-3a4.237 4.237 0 0 0-6 0zm-4-4 2 2a7.074 7.074 0 0 1 10 0l2-2C15.14 9.14 8.87 9.14 5 13z",
  eyeoff: "M12 7c2.76 0 5 2.24 5 5 0 .65-.13 1.26-.36 1.83l2.92 2.92c1.51-1.26 2.7-2.89 3.43-4.75-1.73-4.39-6-7.5-11-7.5-1.4 0-2.74.25-3.98.7l2.16 2.16C10.74 7.13 11.35 7 12 7zM2 4.27l2.28 2.28.46.46A11.804 11.804 0 0 0 1 12c1.73 4.39 6 7.5 11 7.5 1.55 0 3.03-.3 4.38-.84l.42.42L19.73 22 21 20.73 3.27 3 2 4.27zM7.53 9.8l1.55 1.55c-.05.21-.08.43-.08.65 0 1.66 1.34 3 3 3 .22 0 .44-.03.65-.08l1.55 1.55c-.67.33-1.41.53-2.2.53-2.76 0-5-2.24-5-5 0-.79.2-1.53.53-2.2zm4.31-.78 3.15 3.15.02-.16c0-1.66-1.34-3-3-3l-.17.01z",
  copy: "M16 1H4c-1.1 0-2 .9-2 2v14h2V3h12V1zm3 4H8c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h11c1.1 0 2-.9 2-2V7c0-1.1-.9-2-2-2zm0 16H8V7h11v14z",
  eye: "M12 4.5C7 4.5 2.73 7.61 1 12c1.73 4.39 6 7.5 11 7.5s9.27-3.11 11-7.5c-1.73-4.39-6-7.5-11-7.5zM12 17c-2.76 0-5-2.24-5-5s2.24-5 5-5 5 2.24 5 5-2.24 5-5 5zm0-8c-1.66 0-3 1.34-3 3s1.34 3 3 3 3-1.34 3-3-1.34-3-3-3z",
  arrowup: "M4 12l1.41 1.41L11 7.83V20h2V7.83l5.58 5.59L20 12l-8-8-8 8z",
  refresh: "M17.65 6.35A7.958 7.958 0 0 0 12 4c-4.42 0-7.99 3.58-7.99 8s3.57 8 7.99 8c3.73 0 6.84-2.55 7.73-6h-2.08A5.99 5.99 0 0 1 12 18c-3.31 0-6-2.69-6-6s2.69-6 6-6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z",
  usb: "M15 7v4h1v2h-3V5h2l-3-4-3 4h2v8H8v-2.07c.7-.37 1.2-1.08 1.2-1.93 0-1.21-.99-2.2-2.2-2.2S4.8 7.79 4.8 9c0 .85.5 1.56 1.2 1.93V13c0 1.11.89 2 2 2h3v3.05c-.71.37-1.2 1.1-1.2 1.95a2.2 2.2 0 0 0 4.4 0c0-.85-.49-1.58-1.2-1.95V15h3c1.11 0 2-.89 2-2v-2h1V7h-4z",
  ok: "M9 16.17 4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z",
};
const icon = (name) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[name] || ""}"/></svg>`;
const paintIcons = (root = document) => $$("[data-icon]", root).forEach((el) => { el.innerHTML = icon(el.dataset.icon); });

async function api(method, url, body, raw = false) {
  const opts = { method, headers: {} };
  if (body !== undefined) {
    if (raw) { opts.body = body; opts.headers["Content-Type"] = "text/plain"; }
    else { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
  }
  const res = await fetch(url, opts);
  const type = res.headers.get("Content-Type") || "";
  const data = type.includes("json") ? await res.json() : await res.text();
  if (!res.ok) {
    const err = new Error((data && data.error) || `HTTP ${res.status}`);
    err.data = data;
    err.status = res.status;
    throw err;
  }
  return data;
}

const state = {
  info: null, boards: [], chips: {}, schema: null, devices: [], skew: 0, modalCleanup: null,
  view: localStorage.getItem("otbr.view") || "grid", filter: "all", search: "", drawer: null, events: {}, eventsOpen: false,
};

function fmtUptime(s) {
  if (s == null) return "";
  const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m ${s % 60}s`;
}

// Server timestamps are naive local times; compare them against the server clock, not the browser's.
const ageSeconds = (iso) => iso ? Math.max(0, (Date.now() - state.skew - Date.parse(iso)) / 1000) : null;

function shortAge(s) {
  if (s == null) return "";
  if (s < 60) return `${Math.round(s)}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h`;
  return `${Math.floor(s / 86400)}d`;
}

function longAge(s) {
  if (s == null) return "never";
  const unit = (n, u) => `${n} ${u}${n === 1 ? "" : "s"} ago`;
  if (s < 60) return unit(Math.round(s), "second");
  if (s < 3600) return unit(Math.floor(s / 60), "minute");
  if (s < 86400) return unit(Math.floor(s / 3600), "hour");
  return unit(Math.floor(s / 86400), "day");
}

function chipTitle(id) { return (state.chips[id] || {}).title || id; }

// ---------- popup menu ----------
function showMenu(anchor, items) {
  const menu = $("#menu");
  menu.innerHTML = items.map((it, i) => {
    if (it === "-") return "<hr>";
    if (it.note) return `<div class="note">${esc(it.note)}</div>`;
    return `<button data-i="${i}" class="${it.danger ? "danger" : ""} ${it.checked ? "checked" : ""}" ${it.disabled ? "disabled" : ""}>
      ${icon(it.icon || (it.checked ? "ok" : ""))}<span>${esc(it.label)}</span></button>`;
  }).join("");
  menu.classList.remove("hidden");
  const r = anchor.getBoundingClientRect();
  const mw = menu.offsetWidth, mh = menu.offsetHeight;
  let left = Math.min(r.right - mw, window.innerWidth - mw - 8);
  let top = r.bottom + 6;
  if (top + mh > window.innerHeight - 8) top = Math.max(8, r.top - mh - 6);
  menu.style.left = `${Math.max(8, left)}px`;
  menu.style.top = `${top}px`;
  $$("button", menu).forEach((b) => b.onclick = (e) => { e.stopPropagation(); hideMenu(); items[+b.dataset.i].action(); });
}
function hideMenu() { $("#menu").classList.add("hidden"); }
document.addEventListener("click", (e) => { if (!e.target.closest("#menu")) hideMenu(); }, true);

// ---------- modal ----------
function openModal(title, bodyHtml, footHtml = "", onClose = null, isConsole = false) {
  closeModal(false);
  $("#modal-title").textContent = title;
  $("#modal-body").className = `sheet-body${isConsole ? " console" : ""}`;
  $("#modal-body").innerHTML = bodyHtml;
  $("#modal-foot").innerHTML = footHtml;
  $("#modal").classList.remove("hidden");
  paintIcons($("#modal"));
  state.modalCleanup = onClose;
}

function closeModal(reload = true) {
  if (state.modalCleanup) { try { state.modalCleanup(); } catch (e) { console.error(e); } }
  state.modalCleanup = null;
  $("#modal").classList.add("hidden");
  $("#modal-body").innerHTML = "";
  $("#modal-foot").innerHTML = "";
  if (reload) refresh();
}

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!$("#menu").classList.contains("hidden")) return hideMenu();
  if (document.querySelector(".CodeMirror-hints")) return;
  if (!$("#modal").classList.contains("hidden")) return closeModal();
  if (!$("#editor-page").classList.contains("hidden")) return;
  if (state.drawer) closeDrawer();
});

// ---------- device status ----------
function routerStatus(d) {
  const st = d.router.status;
  if (d.building) return { cls: "info", label: "Building", icon: "firmware", box: "Building firmware" };
  if (d.push) return { cls: "info", label: "Installing", icon: "upload", box: `Installing ${d.push.version}` };
  if (!d.router.url) return { cls: "off", label: "No address", icon: "offline", box: "No address configured", sub: "Set otbr.address to monitor the router and install over the network" };
  if (st) {
    const sub = `${st.state} on ${st.partition}${st.uptime_s != null ? `, up ${fmtUptime(st.uptime_s)}` : ""}`;
    if (st.pending_verify) return { cls: "warn", label: "Verifying", icon: "online", box: "Router online, update pending verify", sub };
    if (st.state === "failed" || st.error) return { cls: "warn", label: "OTA error", icon: "alert", box: "Router online, last update failed", sub: st.error || sub };
    return { cls: "ok", label: "Online", icon: "online", box: "Router online", sub };
  }
  if (!d.router.checked) return { cls: "off", label: "Checking", icon: "online", box: "Checking router" };
  const age = ageSeconds(d.router.last_ok);
  return { cls: "err", label: `Offline${age != null ? ` ${shortAge(age)}` : ""}`, icon: "offline", box: "Router offline",
    sub: d.router.last_ok ? `last seen ${longAge(age)}` : `not reached since the builder started (${d.router.error || "no answer"})` };
}

function updateAvailable(d) {
  const st = d.router.status;
  if (d.valid && d.firmware_outdated) return true;
  const last = d.last_build;
  if (!(d.device && st && last && last.status === "success")) return false;
  // The version is release + ESP-IDF, so a changed config keeps it; compare with the build last installed too.
  return st.version !== last.version || !!(d.deployed && d.deployed.id !== last.id);
}

function deviceTags(d) {
  const tags = [];
  if (!d.valid) tags.push(`<span class="tag err">${d.errors} error${d.errors === 1 ? "" : "s"}</span>`);
  if (d.warnings) tags.push(`<span class="tag warn">${d.warnings} warning${d.warnings === 1 ? "" : "s"}</span>`);
  if (updateAvailable(d)) tags.push(`<span class="tag info">update available</span>`);
  const st = d.router.status, dev = d.device;
  if (dev && st && st.idf && st.idf !== dev.idf_version) tags.push(`<span class="tag warn">runs ${esc(st.idf)}</span>`);
  return tags.join("");
}

function matchesFilter(d) {
  const q = state.search.trim().toLowerCase();
  if (q) {
    const hay = [d.name, d.address, d.device && d.device.board.title, d.device && d.device.board.host_chip, d.device && d.device.board.rcp_chip].join(" ").toLowerCase();
    if (!hay.includes(q)) return false;
  }
  const s = routerStatus(d).cls;
  switch (state.filter) {
    case "online": return s === "ok" || s === "warn";
    case "offline": return s === "err" || s === "off";
    case "attention": return !d.valid || d.warnings > 0;
    case "update": return updateAvailable(d);
    default: return true;
  }
}

// ---------- dashboard ----------
async function loadMeta() {
  const [info, boards, chips, schema] = await Promise.all([
    api("GET", "/api/info"), api("GET", "/api/boards"), api("GET", "/api/chips"), api("GET", "/api/schema")]);
  setInfo(info);
  state.boards = boards;
  state.chips = Object.fromEntries(chips.map((c) => [c.id, c]));
  state.schema = schema;
  $("#foot").innerHTML = `<span>OTBR Builder ${esc(info.version)}</span><span>ESP-IDF recommended ${esc(info.idf.recommended)}</span><span>minimum ${esc(info.idf.minimum)}</span>`;
}

function setInfo(info) {
  state.info = info;
  if (info.now) state.skew = Date.now() - Date.parse(info.now);
}

async function refresh() {
  try {
    const [devices, info] = await Promise.all([api("GET", "/api/devices"), api("GET", "/api/info")]);
    state.devices = devices;
    setInfo(info);
    render();
  } catch (e) {
    console.error(e);
  }
}

function render() {
  const list = state.devices.filter(matchesFilter);
  const total = state.devices.length;
  $("#count").textContent = list.length === total ? `${total} device${total === 1 ? "" : "s"}` : `${list.length} of ${total} devices`;
  const b = state.info && state.info.building;
  $("#building").classList.toggle("hidden", !b);
  if (b) $("#building").innerHTML = `Building ${esc(b.device)} &middot; <a href="#" onclick="openInstallLog('${esc(b.device)}','${esc(b.id)}');return false">show log</a>`;
  $("#empty").classList.toggle("hidden", total > 0);
  $("#btn-menu").classList.toggle("dot", state.devices.some(updateAvailable) || !!(state.update && state.update.update_available));
  $$(".viewtoggle button").forEach((btn) => btn.classList.toggle("on", btn.dataset.view === state.view));
  $("#btn-filter").classList.toggle("on", state.filter !== "all");
  $("#filter-label").textContent = state.filter === "all" ? "Filters" : FILTERS.find((f) => f[0] === state.filter)[1];
  $("#cards").classList.toggle("hidden", state.view !== "grid" || !total);
  $("#table").classList.toggle("hidden", state.view !== "table" || !total);
  if (state.view === "grid") $("#cards").innerHTML = list.map(cardHtml).join("");
  else $("#table").innerHTML = tableHtml(list);
  if (state.drawer) renderDrawer();
}

function cardHtml(d) {
  const s = routerStatus(d);
  const n = esc(d.name);
  return `<div class="card ${state.drawer === d.name ? "sel" : ""}" data-n="${n}">
    <div class="card-top">
      <div class="names"><h3>${n}</h3><div class="file">${n}.yaml</div><div class="tags">${deviceTags(d)}</div></div>
      <span class="pill ${s.cls}">${icon(s.icon)}${esc(s.label)}</span>
    </div>
    <div class="card-bot">
      <button class="btn primary sm" data-act="edit">${icon("pencil")}Edit</button>
      <button class="iconbtn" data-act="logs" title="Live logs from the router">${icon("logs")}</button>
      ${updateAvailable(d) ? `<button class="btn sm" data-act="update" title="${esc(updateHint(d))}">${icon("arrowup")}Update</button>` : ""}
      <div class="spacer"></div>
      <button class="iconbtn bare" data-act="menu" title="More">${icon("dots")}</button>
    </div>
  </div>`;
}

function tableHtml(list) {
  const rows = list.map((d) => {
    const s = routerStatus(d), dev = d.device, st = d.router.status, n = esc(d.name);
    return `<tr data-n="${n}">
      <td><b>${n}</b><div class="file">${n}.yaml</div></td>
      <td><span class="pill ${s.cls}">${icon(s.icon)}${esc(s.label)}</span></td>
      <td class="file">${esc(d.address || "-")}</td>
      <td>${dev ? `${esc(dev.board.title)}<div class="small muted">${esc(chipTitle(dev.board.host_chip))} + ${esc(chipTitle(dev.board.rcp_chip))}</div>` : "-"}</td>
      <td>${dev ? esc(dev.idf_version) : "-"}</td>
      <td class="file">${st ? esc(st.version) : "-"}</td>
      <td>${deviceTags(d)}</td>
      <td class="acts"><button class="btn primary sm" data-act="edit">${icon("pencil")}Edit</button>
        <button class="iconbtn bare" data-act="menu">${icon("dots")}</button></td></tr>`;
  }).join("");
  return `<table><thead><tr><th>Device</th><th>Status</th><th>Address</th><th>Board</th><th>ESP-IDF</th><th>Running</th><th></th><th></th></tr></thead>
    <tbody>${rows}</tbody></table>`;
}

function onDeviceClick(e) {
  const row = e.target.closest("[data-n]");
  if (!row) return;
  const name = row.dataset.n;
  const act = e.target.closest("[data-act]");
  if (!act) return openDrawer(name);
  e.stopPropagation();
  const d = state.devices.find((x) => x.name === name);
  if (act.dataset.act === "edit") openEditor(name);
  else if (act.dataset.act === "logs") openDeviceLogs(name);
  else if (act.dataset.act === "update") quickUpdate(name);
  else if (act.dataset.act === "menu") showMenu(act, deviceMenu(d));
}

function deviceMenu(d) {
  const n = d.name;
  const lb = d.last_build;
  return [
    { label: "Install", icon: "upload", action: () => openInstall(n), disabled: !d.valid },
    { label: "Validate", icon: "validate", action: () => validateDevice(n) },
    { label: "Logs", icon: "logs", action: () => openDeviceLogs(n) },
    { label: "Build history", icon: "history", action: () => openBuilds(n) },
    { label: "Clean build files", icon: "broom", action: () => openInstall(n, null, { clean: true }), disabled: !d.valid },
    { label: "Download latest image", icon: "download", disabled: !(lb && lb.status === "success"),
      action: () => { location.href = `/images/${n}/${lb.id}/ota_with_rcp_image`; } },
    "-",
    { label: "Delete", icon: "trash", danger: true, action: () => deleteDevice(n) },
  ];
}

const FILTERS = [["all", "All devices"], ["online", "Online"], ["offline", "Offline"], ["attention", "Needs attention"], ["update", "Update available"]];

function appMenu() {
  const i = state.info || { idf: {} };
  return [
    { label: "Secrets", icon: "key", action: openSecrets },
    { label: "Discover border routers", icon: "radio", action: openDiscover },
    { label: "Refresh", icon: "refresh", action: refresh },
    { label: state.update && state.update.update_available ? `Update to ${state.update.latest}` : "Check for updates",
      icon: "arrowup", action: async () => { await checkUpdate(true); openUpdate(); } },
    "-",
    { note: `ESP-IDF recommended ${i.idf.recommended || "?"}, minimum ${i.idf.minimum || "?"}` },
  ];
}

// ---------- builder updates ----------
async function checkUpdate(force = false) {
  try {
    state.update = await api("GET", `/api/update${force ? "?force=1" : ""}`);
  } catch (e) {
    console.error(e);
  }
  renderUpdate();
}

function renderUpdate() {
  const u = state.update;
  const show = !!(u && u.update_available && localStorage.getItem("otbr.dismissedUpdate") !== u.latest);
  const el = $("#update-banner");
  el.classList.toggle("hidden", !show);
  if (show) {
    el.innerHTML = `${icon("arrowup")}<span><b>OTBR Builder ${esc(u.latest)}</b> is available. You are running ${esc(u.current)}.</span>
      <div class="spacer"></div>
      <button class="btn" onclick="openUpdate()">What's new</button>
      <button class="iconbtn" onclick="dismissUpdate()" aria-label="Dismiss" title="Dismiss until the next release">${icon("close")}</button>`;
  }
  $("#btn-menu").classList.toggle("dot", (state.devices || []).some(updateAvailable) || !!(u && u.update_available));
}

function dismissUpdate() {
  localStorage.setItem("otbr.dismissedUpdate", state.update.latest);
  renderUpdate();
}

function openUpdate() {
  const u = state.update;
  if (!u) return;
  let body;
  if (!u.enabled) {
    body = `<p>Update checks are off (<code>OTBR_UPDATE_CHECK=0</code>). You are running ${esc(u.current)}.</p>`;
  } else if (!u.latest) {
    body = `<p>Could not reach GitHub to check for releases${u.error ? `: <span class="muted">${esc(u.error)}</span>` : ""}.</p>
      <p>You are running ${esc(u.current)}.</p>`;
  } else {
    const status = u.update_available
      ? `<p><b>${esc(u.latest)}</b> is available. You are running ${esc(u.current)}.</p>`
      : `<p>You are running ${esc(u.current)}, the latest release.</p>`;
    body = `${status}
      ${u.update_available ? `<p>On the builder host, in the folder with <code>compose.yaml</code>:</p>
        <pre class="code">docker compose pull &amp;&amp; docker compose up -d</pre>` : ""}
      ${u.notes ? `<h3>Release notes for ${esc(u.latest)}</h3><pre class="code">${esc(u.notes)}</pre>` : ""}
      <p class="muted">Last checked ${esc((u.checked || "").replace("T", " "))}${u.error ? ` &middot; last check failed: ${esc(u.error)}` : ""}</p>`;
  }
  const foot = `${u.url ? `<a class="btn" href="${esc(u.url)}" target="_blank" rel="noopener">Open release</a>` : ""}
    <div class="spacer"></div><button class="btn primary" onclick="closeModal(false)">Close</button>`;
  openModal("Builder updates", body, foot);
}

// ---------- drawer ----------
async function openDrawer(name) {
  state.drawer = name;
  state.eventsOpen = false;
  $("#drawer").classList.remove("hidden");
  render();
  try { state.events[name] = (await api("GET", `/api/devices/${name}/logs`)).events; } catch (e) { state.events[name] = []; }
  if (state.drawer === name) renderDrawer();
}

function closeDrawer() {
  state.drawer = null;
  $("#drawer").classList.add("hidden");
  delete $("#drawer").dataset.n;
  render();
}

function infoRow(ic, label, value, opts = {}) {
  return `<div class="info-row"><div class="tile">${icon(ic)}</div><div><div class="lbl">${esc(label)}</div>
    <div class="val ${opts.mono ? "mono" : ""}">${value}</div></div>${opts.act ? `<div class="act">${opts.act}</div>` : ""}</div>`;
}

function renderDrawer() {
  const d = state.devices.find((x) => x.name === state.drawer);
  if (!d) return closeDrawer();
  const s = routerStatus(d), dev = d.device, st = d.router.status, n = esc(d.name);
  const chips = [];
  if (dev && dev.ota_key_secret) chips.push(`<span class="pill ok">${icon("lock")}OTA key in secrets</span>`);
  else if (dev) chips.push(`<span class="pill warn">${icon("lock")}OTA key inline</span>`);
  if (!d.valid) chips.push(`<span class="pill err">${icon("alert")}${d.errors} config error${d.errors === 1 ? "" : "s"}</span>`);
  if (d.warnings) chips.push(`<span class="pill warn">${d.warnings} warning${d.warnings === 1 ? "" : "s"}</span>`);
  if (updateAvailable(d)) chips.push(`<span class="pill info" title="${esc(updateHint(d))}">${icon("arrowup")}${d.firmware_outdated ? `Firmware from builder ${esc(firmwareRelease(st.version))}` : "Update available"}</span>`);

  let idf = dev ? esc(dev.idf_version) + (dev.idf_requested === "recommended" ? ` <span class="muted small">(recommended)</span>` : "") : "-";
  if (dev && st && st.idf && st.idf !== dev.idf_version) idf += ` <span class="tag warn">router runs ${esc(st.idf)}</span>`;
  const lb = d.last_build;
  const lbTag = lb ? `<span class="tag ${lb.status === "success" ? "ok" : lb.status === "failed" ? "err" : "info"}">${esc(lb.status)}</span>` : "";
  const events = (state.events[d.name] || []).slice().reverse();
  const reach = d.router.url ? `<span class="tag ${st ? "ok" : "err"}">${st ? "ACTIVE" : "UNREACHABLE"}</span>` : "";

  const html = `
    <div class="dr-head"><div style="flex:1;min-width:0"><h2>${n}</h2><div class="file">${n}.yaml</div></div>
      <button class="iconbtn bare" onclick="closeDrawer()" aria-label="Close">${icon("close")}</button></div>
    <div class="dr-body">
      <div class="statusbox ${s.cls}"><span class="led"></span><div><div>${esc(s.box)}</div>${s.sub ? `<div class="sub">${esc(s.sub)}</div>` : ""}</div></div>
      <div class="chips">${chips.join("")}</div>
      <div class="section"><h4>Device information</h4>
        ${infoRow("info", "Name", n)}
        ${infoRow("lan", "Address", esc(d.address || "not set"), { mono: true })}
        ${dev ? infoRow("chip", "Board", `${esc(dev.board.title)}<div class="small muted">${esc(chipTitle(dev.board.host_chip))} ${esc(dev.board.flash_size)} + ${esc(chipTitle(dev.board.rcp_chip))}</div>`) : ""}
        ${infoRow("firmware", "Firmware", st ? `${esc(st.version)}<div class="small muted">on ${esc(st.partition)}${st.built ? `, compiled ${esc(st.built)}` : ""}</div>` : "-", { mono: !!st })}
        ${infoRow("chip", "ESP-IDF", idf)}
        ${st && st.rcp ? infoRow("radio", "Radio firmware", esc(st.rcp), { mono: true }) : ""}
        ${dev ? infoRow("wifi", "Wi-Fi", esc(dev.wifi_ssid || "SoftAP setup portal")) : ""}
        ${st && st.uptime_s != null ? infoRow("clock", "Uptime", `${fmtUptime(st.uptime_s)}${st.reset_reason ? ` <span class="muted small">(reset: ${esc(st.reset_reason)})</span>` : ""}`) : ""}
      </div>
      <div class="section"><h4>Builds</h4>
        ${infoRow("history", "Last build", lb ? `<span class="mono">${esc(lb.id)}</span> ${lbTag}` : "none yet",
          { act: lb ? `<button class="btn sm" onclick="openInstallLog('${n}','${esc(lb.id)}')">Log</button>` : "" })}
        ${d.deployed ? infoRow("check", "Last installed", esc(d.deployed.version), { mono: true }) : ""}
      </div>
      <div class="section"><h4>Reachability</h4>
        ${infoRow("radio", "OTA endpoint", d.router.url ? `${esc(d.router.url)} ${reach}<div class="small muted">last seen ${esc(longAge(ageSeconds(d.router.last_ok)))}</div>` : "not configured", { mono: false })}
        ${events.length ? `<details class="more" ${state.eventsOpen ? "open" : ""} ontoggle="state.eventsOpen=this.open">
          <summary>Show ${events.length} router event${events.length === 1 ? "" : "s"}</summary>
          ${events.map((e) => `<div class="ev"><span class="muted">${esc(e.time.replace("T", " "))}</span> ${esc(e.text)}</div>`).join("")}</details>` : ""}
      </div>
    </div>
    ${updateAvailable(d) ? `<div class="dr-update"><span>${esc(updateHint(d))}</span>
      <button class="btn primary" onclick="quickUpdate('${n}')">${icon("arrowup")}Update</button></div>` : ""}
    <div class="dr-foot">
      <button class="btn primary block" onclick="openEditor('${n}')">${icon("pencil")}Edit</button>
      <button class="btn block" onclick="openInstall('${n}')" ${d.valid ? "" : "disabled"}>${icon("upload")}Install</button>
      <button class="btn block" onclick="openDeviceLogs('${n}')">${icon("logs")}Logs</button>
    </div>`;
  const el = $("#drawer");
  if (el.dataset.n === d.name && el.dataset.html === html) return;
  const sameDevice = el.dataset.n === d.name;
  const top = sameDevice ? ($(".dr-body", el) || {}).scrollTop || 0 : 0;
  el.innerHTML = html;
  el.dataset.n = d.name;
  el.dataset.html = html;
  $(".dr-body", el).scrollTop = top;
}

// ---------- validate ----------
async function validateDevice(name) {
  const r = await api("POST", `/api/devices/${name}/validate`);
  const body = r.issues.length ? issuesHtml(r.issues, false) : `<div class="okbox">${icon("check")}Configuration is valid.</div>`;
  openModal(`Validate — ${name}`, body + (r.device ? summaryHtml(r.device) : ""),
    `<button class="btn" onclick="closeModal();openEditor('${esc(name)}')">${icon("pencil")}Open editor</button><button class="btn primary" onclick="closeModal()">Close</button>`);
}

function summaryHtml(dev) {
  const b = dev.board;
  return `<h3>Resolved settings</h3><div class="kv">
    <div>Board</div><div>${esc(b.title)}</div>
    <div>Host</div><div>${esc(chipTitle(b.host_chip))}, ${esc(b.flash_size)}</div>
    <div>RCP</div><div>${esc(chipTitle(b.rcp_chip))}, reset GPIO${b.reset_pin}, boot GPIO${b.boot_pin}</div>
    <div>UART</div><div>host TX GPIO${b.host_tx_pin} / RX GPIO${b.host_rx_pin}; RCP ${b.rcp_tx_pin == null ? "UART0 default pins" : `TX GPIO${b.rcp_tx_pin} / RX GPIO${b.rcp_rx_pin}`}; ${b.baud_rate} baud</div>
    <div>ESP-IDF</div><div>${esc(dev.idf_version)}</div>
    <div>Wi-Fi</div><div>${esc(dev.wifi_ssid || "SoftAP setup portal")}</div>
    <div>OTA</div><div>port ${dev.ota_port}, valid after ${dev.mark_valid_after_s}s, key ${esc(dev.ota_key_secret ? "!secret " + dev.ota_key_secret : "inline")}</div>
    <div>Thread</div><div>auto start ${dev.auto_start ? "on" : "off"}</div>
  </div>`;
}

function issuesHtml(issues, clickable = true) {
  if (!issues.length) return "";
  return `<div class="issues">${issues.map((i) =>
    `<div class="issue ${i.level}" ${clickable ? `data-line="${i.line}"` : ""}><div class="where">${esc(i.level)} &middot; line ${i.line}${i.path ? ` &middot; <code>${esc(i.path)}</code>` : ""}</div>${esc(i.message)}</div>`).join("")}</div>`;
}

// ---------- wizard ----------
const STEPS = [["device", "Device"], ["board", "Board"], ["pins", "Pins"], ["firmware", "ESP-IDF"], ["network", "Wi-Fi"],
  ["ota", "OTA key"], ["thread", "Thread"], ["review", "Review"]];
const wiz = { answers: {}, questions: [], errors: {}, step: "device" };

async function openWizard() {
  wiz.answers = {};
  wiz.errors = {};
  wiz.step = "device";
  openModal("New device", `<div id="wiz"></div>`, `<button id="wiz-back" class="btn">Back</button><button id="wiz-next" class="btn primary">Next</button>`);
  $("#wiz-back").onclick = () => wizMove(-1);
  $("#wiz-next").onclick = () => wizMove(1);
  await wizLoad();
}

function wizSteps() {
  const present = new Set(wiz.questions.map((q) => q.step));
  return STEPS.filter(([id]) => id === "review" || present.has(id));
}

async function wizLoad() {
  const r = await api("POST", "/api/wizard/questions", { answers: wiz.answers });
  wiz.questions = r.questions;
  // Keep resolved defaults/resets as answers so dependent questions see them.
  for (const q of wiz.questions) if (q.id in wiz.answers && wiz.answers[q.id] !== q.value) wiz.answers[q.id] = q.value;
  for (const k of Object.keys(wiz.answers)) if (!wiz.questions.some((q) => q.id === k)) delete wiz.answers[k];
  wizRender();
}

function wizRender() {
  const steps = wizSteps();
  const idx = steps.findIndex(([id]) => id === wiz.step);
  const head = `<div class="steps">${steps.map(([id, label], i) =>
    `<span class="step ${id === wiz.step ? "on" : i < idx ? "done" : ""}">${i + 1}. ${label}</span>`).join("")}</div>`;
  if (wiz.step === "review") return wizReview(head);
  const qs = wiz.questions.filter((q) => q.step === wiz.step);
  $("#wiz").innerHTML = head + qs.map(fieldHtml).join("");
  for (const q of qs) bindField(q);
  $("#wiz-back").disabled = idx === 0;
  $("#wiz-next").textContent = "Next";
  $("#wiz-next").disabled = false;
}

function fieldHtml(q) {
  const err = wiz.errors[q.id];
  const id = `f-${q.id}`;
  let control = "";
  if (q.type === "select" && q.id === "board") {
    control = `<div class="board-grid">${q.choices.map((c) =>
      `<button type="button" class="board-opt ${c.value === q.value ? "on" : ""}" data-v="${esc(c.value)}"><b>${esc(c.label)}</b><span>${esc(c.description || "")}</span></button>`).join("")}</div>`;
  } else if (q.type === "select") {
    control = `<select id="${id}">${q.choices.map((c, i) =>
      `<option value="${i}" ${c.value === q.value ? "selected" : ""} ${c.disabled ? "disabled" : ""}>${c.warn ? "! " : ""}${esc(c.label)}</option>`).join("")}</select>`;
  } else if (q.type === "choice") {
    control = `<div class="seg">${q.choices.map((c, i) =>
      `<button type="button" data-i="${i}" class="${c.value === q.value ? "on" : ""}">${esc(c.label)}</button>`).join("")}</div>`;
  } else if (q.type === "bool") {
    control = `<label class="toggle"><input type="checkbox" id="${id}" ${q.value ? "checked" : ""}> ${esc(q.prompt)}</label>`;
  } else if (q.type === "duration") {
    const m = /^(\d+)([smh])$/.exec(q.value || "60s") || [0, 60, "s"];
    control = `<div class="duration"><input id="${id}" type="number" min="1" value="${m[1]}"><select id="${id}-u">
      ${["s", "m", "h"].map((u) => `<option ${u === m[2] ? "selected" : ""} value="${u}">${{ s: "seconds", m: "minutes", h: "hours" }[u]}</option>`).join("")}</select></div>`;
  } else {
    const type = q.type === "secret" ? "password" : "text";
    control = `<input id="${id}" type="${type}" autocomplete="off" value="${esc(q.value ?? "")}" ${q.optional ? `placeholder="optional"` : ""}>`;
  }
  const title = q.type === "bool" ? "" : `<label class="title" for="${id}">${esc(q.prompt)}</label>`;
  const warn = q.type === "select" && q.choices.find((c) => c.value === q.value && c.warn)
    ? `<div class="note">This pin or option has caveats (see label).</div>` : "";
  return `<div class="field" data-q="${q.id}">${title}${control}
    ${q.help ? `<div class="help">${esc(q.help)}</div>` : ""}${q.note ? `<div class="note">${esc(q.note)}</div>` : ""}${warn}
    ${err ? `<div class="error">${esc(err)}</div>` : ""}</div>`;
}

function bindField(q) {
  const root = $(`.field[data-q="${q.id}"]`);
  const set = async (v, reload = true) => {
    wiz.answers[q.id] = v;
    delete wiz.errors[q.id];
    if (reload) await wizLoad();
  };
  if (q.type === "select" && q.id === "board") {
    $$(".board-opt", root).forEach((b) => b.onclick = () => set(b.dataset.v));
  } else if (q.type === "select") {
    $("select", root).onchange = (e) => set(q.choices[+e.target.value].value);
  } else if (q.type === "choice") {
    $$("button", root).forEach((b) => b.onclick = () => set(q.choices[+b.dataset.i].value));
  } else if (q.type === "bool") {
    $("input", root).onchange = (e) => set(e.target.checked);
  } else if (q.type === "duration") {
    const upd = () => set(`${$(`#f-${q.id}`).value}${$(`#f-${q.id}-u`).value}`, false);
    $(`#f-${q.id}`).oninput = upd;
    $(`#f-${q.id}-u`).onchange = upd;
  } else {
    $("input", root).oninput = (e) => set(e.target.value, false);
  }
}

async function wizMove(dir) {
  const steps = wizSteps();
  const idx = steps.findIndex(([id]) => id === wiz.step);
  if (dir > 0 && wiz.step === "review") return wizFinish();
  if (dir > 0) {
    // Questions on this step count as answered with their shown value.
    const qs = wiz.questions.filter((q) => q.step === wiz.step);
    for (const q of qs) if (!(q.id in wiz.answers)) wiz.answers[q.id] = q.value;
    const r = await api("POST", "/api/wizard/questions", { answers: wiz.answers });
    const errs = {};
    for (const q of qs) if (r.errors[q.id]) errs[q.id] = r.errors[q.id];
    wiz.errors = errs;
    wiz.questions = r.questions;
    if (Object.keys(errs).length) return wizRender();
  }
  const next = wizSteps();
  const curIdx = next.findIndex(([id]) => id === wiz.step);
  wiz.step = next[Math.max(0, Math.min(next.length - 1, (curIdx < 0 ? idx : curIdx) + dir))][0];
  wizRender();
}

async function wizReview(head) {
  $("#wiz").innerHTML = head + `<p class="muted">Checking...</p>`;
  $("#wiz-back").disabled = false;
  $("#wiz-next").textContent = "Create device";
  try {
    const r = await api("POST", "/api/wizard/preview", { answers: wiz.answers });
    const secrets = Object.entries(r.secrets).map(([k, v]) =>
      `<li><code>${esc(k)}</code> (${v.length} chars)${v.overwrites ? ` <span class="tag warn">overwrites existing</span>` : ""}</li>`).join("");
    const keyNote = wiz.answers.ota_mode === "generate" || (!wiz.answers.ota_mode && r.secrets[Object.keys(r.secrets).find((k) => k.endsWith("_ota_key"))])
      ? `<p class="small muted">A new OTA key is generated when you create the device and shown once.</p>` : "";
    const errors = r.issues.filter((i) => i.level === "error");
    $("#wiz").innerHTML = head + `<h3>Generated config</h3><pre class="code">${esc(r.yaml)}</pre>
      ${r.issues.length ? `<h3>Checks</h3>${issuesHtml(r.issues, false)}` : ""}
      ${secrets ? `<h3>Written to secrets.yaml</h3><ul>${secrets}</ul>` : ""}${keyNote}`;
    $("#wiz-next").disabled = errors.length > 0;
  } catch (e) {
    const errs = (e.data && e.data.errors) || {};
    $("#wiz").innerHTML = head + `<div class="warnbox">${esc(e.message)}: ${esc(Object.entries(errs).map(([k, v]) => `${k}: ${v}`).join("; "))}</div>`;
    $("#wiz-next").disabled = true;
  }
}

async function wizFinish() {
  $("#wiz-next").disabled = true;
  try {
    const r = await api("POST", "/api/wizard/finish", { answers: wiz.answers });
    const keyHtml = r.generated_key ? `<h3>OTA key</h3>
      <div class="warnbox">Shown once. It is stored in secrets.yaml on the builder; keep a copy if you need it elsewhere.</div>
      <p class="keybox"><code id="newkey">${esc(r.generated_key)}</code></p>
      <button class="btn" onclick="copyText($('#newkey').textContent)">Copy key</button>` : "";
    openModal(`Created ${r.name}`, `<p>Wrote <code>/config/${esc(r.name)}.yaml</code>.</p>${issuesHtml(r.issues, false)}${keyHtml}`,
      `<button class="btn" onclick="closeModal();openEditor('${esc(r.name)}')">${icon("pencil")}Edit</button><button class="btn primary" onclick="openInstall('${esc(r.name)}')">${icon("upload")}Install</button>`);
  } catch (e) {
    $("#wiz-next").disabled = false;
    alert(e.message + (e.data && e.data.issues ? "\n" + e.data.issues.map((i) => i.message).join("\n") : ""));
  }
}

// ---------- YAML editor ----------
let cm = null;
const editor = { name: null, dirty: false, timer: null, side: localStorage.getItem("otbr.problems") !== "0" };

const secretOverlay = {
  token(stream) {
    if (stream.match(/!secret\s+[\w-]+/)) return "secret";
    while (stream.next() != null && !stream.match(/!secret/, false)) { /* skip to the next tag */ }
    return null;
  },
};

async function openEditor(name) {
  const text = await api("GET", `/api/devices/${name}/config`);
  editor.name = name;
  editor.dirty = false;
  const page = $("#editor-page");
  page.innerHTML = `
    <div class="ed-bar">
      <button class="iconbtn light" onclick="closeEditor()" title="Back to devices">${icon("back")}</button>
      <h2>${esc(name)}.yaml</h2><span class="st" id="ed-status"></span>
      <div class="spacer"></div>
      <button class="iconbtn light" id="ed-toggle" title="Problems panel">${icon("eye")}</button>
    </div>
    <div class="ed-main">
      <div class="ed-wrap"><textarea id="editor"></textarea>
        <div class="ed-actions">
          <button class="iconbtn" id="ed-menu" title="More">${icon("dots")}</button>
          <button class="btn" onclick="editorInstall()">${icon("upload")}Install</button>
          <button class="btn save" onclick="editorSave()">${icon("save")}Save</button>
        </div>
      </div>
      <aside class="ed-side ${editor.side ? "" : "hidden"}"><h4>Problems <span id="ed-count"></span></h4><div class="list" id="ed-issues"></div>
        <div class="hint">Ctrl-Space for suggestions &middot; secrets: <code>key: !secret name</code></div></aside>
    </div>`;
  page.classList.remove("hidden");
  cm = CodeMirror.fromTextArea($("#editor"), {
    mode: "yaml", theme: "otbr", lineNumbers: true, indentUnit: 2, tabSize: 2, foldGutter: true,
    gutters: ["CodeMirror-linenumbers", "CodeMirror-foldgutter"], foldOptions: { rangeFinder: CodeMirror.fold.indent },
    extraKeys: { "Ctrl-Space": "autocomplete", Tab: (c) => c.replaceSelection("  "), "Cmd-S": () => editorSave(), "Ctrl-S": () => editorSave() },
    hintOptions: { hint: schemaHint, completeSingle: false },
  });
  cm.addOverlay(secretOverlay);
  cm.device = name;
  cm.setValue(text);
  cm.clearHistory();
  cm.on("change", () => {
    editor.dirty = true;
    $("#ed-status").textContent = "unsaved changes";
    clearTimeout(editor.timer);
    editor.timer = setTimeout(editorValidate, 700);
  });
  cm.on("inputRead", (c, ch) => { if (/[\w:]/.test(ch.text[0] || "")) c.showHint({ completeSingle: false }); });
  $("#ed-toggle").onclick = () => {
    editor.side = !editor.side;
    localStorage.setItem("otbr.problems", editor.side ? "1" : "0");
    $(".ed-side").classList.toggle("hidden", !editor.side);
    cm.refresh();
  };
  $("#ed-menu").onclick = (e) => showMenu(e.currentTarget, [
    { label: "Validate", icon: "validate", action: editorValidate },
    { label: "Clean build files", icon: "broom", action: () => editorInstall({ clean: true }) },
    { label: "Logs", icon: "logs", action: () => openDeviceLogs(name) },
    { label: "Build history", icon: "history", action: () => openBuilds(name) },
    { label: "Secrets", icon: "key", action: openSecrets },
  ]);
  cm.focus();
  editorValidate();
}

function closeEditor() {
  if (editor.dirty && !confirm("Discard unsaved changes?")) return;
  clearTimeout(editor.timer);
  cm = null;
  editor.name = null;
  $("#editor-page").classList.add("hidden");
  $("#editor-page").innerHTML = "";
  refresh();
}

function markIssues(issues) {
  if (!cm) return;
  for (let i = 0; i < cm.lineCount(); i++) cm.removeLineClass(i, "background");
  for (const i of issues) if (i.level !== "info") cm.addLineClass(i.line - 1, "background", `cm-line-${i.level}`);
  const errs = issues.filter((i) => i.level === "error").length, warns = issues.filter((i) => i.level === "warning").length;
  $("#ed-count").textContent = issues.length ? `(${errs} error${errs === 1 ? "" : "s"}, ${warns} warning${warns === 1 ? "" : "s"})` : "";
  $("#ed-issues").innerHTML = issues.length ? issuesHtml(issues) : `<div class="okbox">${icon("check")}No problems found</div>`;
  $$("#ed-issues .issue").forEach((el) => el.onclick = () => {
    cm.focus(); cm.setCursor({ line: +el.dataset.line - 1, ch: 0 });
  });
  if (errs && !editor.side) $("#ed-toggle").style.color = "#ffcdd2";
  else $("#ed-toggle").style.color = "";
}

async function editorValidate() {
  if (!cm) return null;
  const r = await api("POST", `/api/devices/${cm.device}/validate`, cm.getValue(), true);
  markIssues(r.issues);
  return r;
}

async function editorSave() {
  if (!cm) return null;
  const r = await api("PUT", `/api/devices/${cm.device}/config`, cm.getValue(), true);
  markIssues(r.issues);
  editor.dirty = false;
  const errs = r.issues.filter((i) => i.level === "error").length;
  $("#ed-status").textContent = errs ? `saved with ${errs} error${errs === 1 ? "" : "s"}` : "saved";
  return r;
}

async function editorInstall(opts = {}) {
  const name = editor.name;
  if (editor.dirty) {
    const r = await editorSave();
    if (r && r.issues.some((i) => i.level === "error")) return alert("Fix the config errors before installing.");
  }
  openInstall(name, null, opts);
}

function resolveRef(node) {
  while (node && node.$ref) node = node.$ref.split("/").slice(1).reduce((o, k) => o[k], state.schema);
  return node;
}

function schemaAt(path) {
  let node = state.schema;
  for (const key of path) {
    node = resolveRef(node);
    if (!node) return null;
    if (node.oneOf) node = resolveRef(node.oneOf.map(resolveRef).find((n) => n.properties) || node.oneOf[0]);
    if (node.properties && node.properties[key]) node = node.properties[key];
    else if (node.additionalProperties && typeof node.additionalProperties === "object") node = node.additionalProperties;
    else return null;
  }
  node = resolveRef(node);
  if (node && node.oneOf) {
    const obj = node.oneOf.map(resolveRef).find((n) => n.properties);
    return { ...node, ...(obj || {}), enumFrom: node.oneOf.map(resolveRef).filter((n) => n.enum) };
  }
  return node;
}

function yamlPath(ed, lineNo, indent) {
  const path = [];
  let want = indent;
  for (let i = lineNo - 1; i >= 0 && want > 0; i--) {
    const m = /^(\s*)([A-Za-z0-9_]+):/.exec(ed.getLine(i));
    if (m && m[1].length < want) { path.unshift(m[2]); want = m[1].length; }
  }
  return path;
}

function valueChoices(path, key, node) {
  const full = [...path, key].join(".");
  if (full === "esp_idf.version") return ["recommended", ...((state.info && state.info.releases) || [])];
  if (full === "board") return state.boards.map((b) => b.id);
  if (!node) return [];
  if (node.enum) return node.enum.map(String);
  if (node.enumFrom) return node.enumFrom.flatMap((n) => n.enum.map(String));
  if (node.type === "boolean") return ["true", "false"];
  if (node.const) return [node.const];
  if (/pin$/.test(key)) {
    const chipKey = /^rcp_/.test(key) ? "rcp" : "host";
    const chip = state.chips[currentChip(chipKey)];
    return chip ? chip.pins.map((p) => String(p.pin)) : [];
  }
  return [];
}

function currentChip(side) {
  const text = cm ? cm.getValue() : "";
  const re = side === "rcp" ? /\brcp:\s*\n(?:\s+.*\n)*?\s+chip:\s*(\w+)/ : /\bhost:\s*(?:\{[^}]*chip:\s*(\w+)|\n(?:\s+.*\n)*?\s+chip:\s*(\w+))/;
  const m = re.exec(text);
  return m ? (m[1] || m[2]) : side === "rcp" ? "esp32h2" : "esp32s3";
}

function schemaHint(ed) {
  const cur = ed.getCursor();
  const line = ed.getLine(cur.line).slice(0, cur.ch);
  const indent = /^\s*/.exec(line)[0].length;
  const path = yamlPath(ed, cur.line, indent);
  const kv = /^(\s*)([A-Za-z0-9_]+):\s*(\S*)$/.exec(line);
  if (kv) {
    const node = schemaAt([...path, kv[2]]);
    const word = kv[3];
    const list = valueChoices(path, kv[2], node).filter((v) => v.startsWith(word));
    return { list, from: CodeMirror.Pos(cur.line, cur.ch - word.length), to: cur };
  }
  const km = /^(\s*)([A-Za-z0-9_]*)$/.exec(line);
  if (!km) return null;
  const node = schemaAt(path);
  if (!node || !node.properties) return null;
  const word = km[2];
  const list = Object.entries(node.properties).filter(([k]) => k.startsWith(word)).map(([k, v]) => {
    const r = resolveRef(v) || {};
    const isObj = r.type === "object" || (r.properties && !r.enum);
    return { text: isObj ? `${k}:\n${" ".repeat(indent + 2)}` : `${k}: `, displayText: `${k}${v.description || r.description ? " - " + (v.description || r.description).slice(0, 60) : ""}` };
  });
  return { list, from: CodeMirror.Pos(cur.line, cur.ch - word.length), to: cur };
}

// ---------- console log ----------
function lineClass(line) {
  if (/BUILD_OK|== Done|Install complete/.test(line)) return "ok";
  if (/(^|\s)==\s/.test(line)) return "h";
  if (/\b(error|failed|fatal)\b/i.test(line) && !/-Werror|error=|"error":|errors? 0\b/i.test(line)) return "e";
  if (/\bwarning\b/i.test(line)) return "w";
  if (/^\s*(\[\d+\/\d+\]|--)/.test(line)) return "d";
  return "";
}

const ANSI_RE = /\x1b\[[0-9;]*m/g;

function deviceLineClass(line) {
  const m = /^([EWIDV]) ?\(/.exec(line);
  if (m) return { E: "e", W: "w", I: "", D: "d", V: "d" }[m[1]];
  if (/^--- /.test(line)) return "h";
  return "d";
}

function consoleWriter(el, classify = lineClass) {
  let partial = "";
  const write = (text) => {
    if (!el.isConnected) return;
    const atBottom = el.scrollTop + el.clientHeight >= el.scrollHeight - 30;
    const parts = (partial + text).split("\n");
    partial = parts.pop();
    const frag = document.createDocumentFragment();
    for (const line of parts) {
      const span = document.createElement("span");
      const cls = classify(line);
      if (cls) span.className = cls;
      span.textContent = line + "\n";
      frag.appendChild(span);
    }
    el.appendChild(frag);
    if (atBottom) el.scrollTop = el.scrollHeight;
  };
  return { write, flush: () => partial && write("\n") };
}

// ---------- install ----------
const poll = { timer: null, clock: null };

function stopPoll() { clearTimeout(poll.timer); poll.timer = null; clearInterval(poll.clock); poll.clock = null; }

async function openInstall(name, buildId = null, opts = {}) {
  const card = state.devices.find((d) => d.name === name) || await api("GET", `/api/devices/${name}`);
  const addr = card.address;
  const reuse = buildId ? `<p class="muted">Installs existing build <code>${esc(buildId)}</code> without rebuilding.</p>` : "";
  openModal(`Install — ${name}`, `${reuse}
    <div class="modes">
      <button class="mode" data-m="ota" ${addr ? "" : "disabled"}><span class="tile">${icon("wifi")}</span><span><b>Over the network</b>
        <span class="d">${addr ? `Build, upload to ${esc(addr)} and wait until the router confirms the new firmware.` : "Set otbr.address in the config first."}</span></span></button>
      <button class="mode" data-m="usb"><span class="tile">${icon("usb")}</span><span><b>Plug into this computer</b>
        <span class="d">Build, then flash over USB from the browser (Chrome or Edge, HTTPS or localhost).</span></span></button>
      <button class="mode" data-m="download"><span class="tile">${icon("download")}</span><span><b>Manual download</b>
        <span class="d">Build, then download the OTA image or the full flash parts.</span></span></button>
    </div>
    ${buildId ? "" : `<div class="opts"><label class="toggle"><input type="checkbox" id="opt-rcp"> Rebuild radio (RCP) firmware</label>
      <label class="toggle"><input type="checkbox" id="opt-clean" ${opts.clean ? "checked" : ""}> Clean build files first</label></div>
      <p class="small muted" style="margin:8px 0 0">Builds are incremental, and an unchanged config reuses its last build. Clean build files forces a full rebuild.</p>`}
    <details style="margin-top:14px"><summary class="muted">Router runs firmware with a different OTA key?</summary>
      <div class="field" style="margin-top:8px"><input id="opt-key" type="password" placeholder="old OTA key, used for this install only"></div></details>
    <div id="inst-err" style="margin-top:14px"></div>`,
    `<button class="btn" onclick="closeModal()">Cancel</button>`, stopPoll);
  $$(".mode").forEach((b) => b.onclick = () => startInstall(name, b.dataset.m, buildId));
}

async function startInstall(name, mode, buildId) {
  $$(".mode").forEach((b) => { b.disabled = true; });
  const body = { mode, key: ($("#opt-key") || {}).value || undefined };
  if (buildId) body.build_id = buildId;
  else { body.rebuild_rcp = $("#opt-rcp").checked; body.clean = $("#opt-clean").checked; }
  try {
    showInstallResult(name, mode, await api("POST", `/api/devices/${name}/install`, body));
  } catch (e) {
    $("#inst-err").innerHTML = `<div class="warnbox">${esc(e.message)}</div>${e.data && e.data.issues ? issuesHtml(e.data.issues, false) : ""}`;
    $$(".mode").forEach((b) => { b.disabled = b.dataset.m === "ota" && !state.devices.find((d) => d.name === name)?.address; });
  }
}

function showInstallResult(name, mode, r) {
  const b = r.build;
  if (r.up_to_date) return showConsole(name, b.id, mode, "uptodate", Date.now(), null, `The router already runs ${b.version}, built from this exact config.`);
  const note = r.reused ? `Nothing changed since build ${b.id}; using it instead of rebuilding (Clean build files forces a rebuild).` : "";
  showConsole(name, b.id, mode, b.status !== "running" ? (mode === "ota" ? "push" : "done") : "build", Date.now(), null, note);
}

function firmwareRelease(version) {
  return (version || "").replace(/-v\d[^-]*$/, "");
}

function updateHint(d) {
  const running = d.router.status && d.router.status.version;
  if (d.firmware_outdated) {
    return `The router runs firmware from builder ${firmwareRelease(running)}. Rebuild with ${state.info.version} and install over the network.`;
  }
  return "Install the latest build over the network.";
}

// Build if needed (an unchanged config from this builder release reuses its build), then install over the network.
async function quickUpdate(name) {
  const d = state.devices.find((x) => x.name === name);
  if (!d || !d.valid || !d.address) return openInstall(name);
  try {
    showInstallResult(name, "ota", await api("POST", `/api/devices/${name}/install`, { mode: "ota" }));
  } catch (e) {
    await openInstall(name);
    const err = $("#inst-err");
    if (err) err.innerHTML = `<div class="warnbox">${esc(e.message)}</div>`;
  }
}

async function openInstallLog(name, id) {
  const builds = await api("GET", `/api/devices/${name}/builds`);
  const b = builds.find((x) => x.id === id) || {};
  const mode = b.mode || "download";
  const started = b.started ? Date.parse(b.started) + state.skew : Date.now();
  showConsole(name, id, mode, "build", started, b.finished ? Date.parse(b.finished) + state.skew : null);
}

function showConsole(name, id, mode, phase, startedAt, finishedAt = null, note = "") {
  const base = `/images/${esc(name)}/${esc(id)}`;
  openModal(`Install — ${name}`, `<pre class="console" id="con"></pre>
    <div id="result" class="result run"><div class="spin"></div><span id="phase">Preparing...</span><span class="sub" id="phase-sub">${esc(id)}</span></div>
    <div id="inst-done"></div>`,
    `<span class="timer">${icon("clock")}<span id="elapsed">0s</span></span>
     <a class="iconbtn" href="${base}/build.log" target="_blank" title="Download build log">${icon("download")}</a>
     <button class="btn" onclick="openBuilds('${esc(name)}')">${icon("logs")}Logs</button>
     <button class="btn" onclick="closeModal()">Close</button>`, stopPoll, true);
  const out = consoleWriter($("#con"));
  const offsets = { build: 0, push: 0 };
  let pushText = "";
  const fmt = (ms) => { const s = Math.max(0, Math.round(ms / 1000)); return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`; };
  const tickClock = () => { const el = $("#elapsed"); if (el) el.textContent = fmt((finishedAt || Date.now()) - startedAt); };
  tickClock();
  poll.clock = setInterval(tickClock, 1000);
  const setResult = (cls, text, sub = "") => {
    const el = $("#result");
    if (!el) return;
    el.className = `result ${cls}`;
    el.innerHTML = `${cls === "run" ? `<div class="spin"></div>` : icon(cls === "ok" ? "check" : "alert")}<span>${esc(text)}</span><span class="sub">${esc(sub)}</span>`;
    if (cls !== "run") { finishedAt = finishedAt || Date.now(); tickClock(); clearInterval(poll.clock); }
  };
  if (note) out.write(`== ${note}\n`);
  if (phase === "uptodate") {
    $("#inst-done").innerHTML = mode === "ota" ? "" : doneHtml(name, id, mode);
    return setResult("ok", "Already up to date", id);
  }
  const tick = async () => {
    if (!$("#con")) return;
    let delay = 1500;
    try {
      if (phase === "build") {
        setResult("run", "Building firmware...", id);
        const r = await api("GET", `/api/devices/${name}/builds/${id}/log?offset=${offsets.build}`);
        offsets.build = r.offset;
        if (r.text) { out.write(r.text); delay = 150; }
        if (r.status === "failed" && !r.text) { out.flush(); return setResult("err", "Build failed", r.build.error || ""); }
        if (r.status === "success" && !r.text) {
          out.flush();
          if (r.build.finished && !finishedAt && mode !== "ota") finishedAt = Date.parse(r.build.finished) + state.skew;
          phase = mode === "ota" && (r.build.has_push_log || r.build.mode === "ota") ? "push" : "done";
          if (phase === "push") out.write("\n");
        }
      }
      if (phase === "push") {
        setResult("run", "Installing over the network...", id);
        const r = await api("GET", `/api/devices/${name}/builds/${id}/log?kind=push&offset=${offsets.push}`);
        offsets.push = r.offset;
        if (r.text) { out.write(r.text); pushText += r.text; delay = 150; }
        const end = /== (Done|Failed|Not installed|Not pushed|Router came back|Gave up)[^\n]*/.exec(pushText.split(/== (?:OTA update|Push) /).pop());
        if (r.status === "done" && end && !r.text) {
          out.flush();
          return end[1] === "Done" ? setResult("ok", "Install complete!", end[0].replace(/^== Done:\s*/, ""))
            : setResult("err", "Install did not complete", end[0].replace(/^==\s*/, ""));
        }
      }
      if (phase === "done") {
        setResult("ok", "Build complete!", id);
        $("#inst-done").innerHTML = doneHtml(name, id, mode);
        return;
      }
    } catch (e) { console.error(e); }
    poll.timer = setTimeout(tick, delay);
  };
  tick();
}

function doneHtml(name, id, mode) {
  const base = `/images/${esc(name)}/${esc(id)}`;
  if (mode === "usb") {
    return `<div class="sheet-body"><p>Connect the board's USB port, then:</p>
      <esp-web-install-button manifest="${base}/manifest.json"><button slot="activate" class="btn primary">${icon("usb")}Flash over USB</button>
      <span slot="unsupported" class="warnbox">This browser cannot flash over USB (use Chrome or Edge, over HTTPS or localhost).</span>
      <span slot="not-allowed" class="warnbox">USB flashing needs HTTPS (or localhost).</span></esp-web-install-button></div>`;
  }
  return `<div class="sheet-body"><div class="row"><a href="${base}/ota_with_rcp_image"><button class="btn primary">${icon("download")}OTA image (host + RCP)</button></a>
    <a href="${base}/sdkconfig"><button class="btn">sdkconfig</button></a><a href="${base}/build_inputs.json"><button class="btn">Build inputs</button></a>
    <a href="${base}/manifest.json" target="_blank"><button class="btn">Flash manifest</button></a></div>
    <p class="small muted">The OTA image goes to the router's /ota/upload (or its web UI); the full flash parts are listed in the manifest.</p></div>`;
}

// ---------- live device log ----------
async function openDeviceLogs(name) {
  openModal(`Logs — ${name}`, `<pre class="console" id="devlog"></pre>
    <div id="result" class="result run"><div class="spin"></div><span id="phase">Connecting to the router...</span><span class="sub"></span></div>`,
    `<span class="timer" id="devlog-state"></span>
     <button class="iconbtn" id="devlog-save" title="Save log">${icon("download")}</button>
     <button class="btn" onclick="openBuilds('${esc(name)}')">${icon("history")}Build history</button>
     <button class="btn" onclick="closeModal()">Close</button>`, stopPoll, true);
  const el = $("#devlog");
  const out = consoleWriter(el, deviceLineClass);
  let since = 0, text = "", failures = 0;
  $("#devlog-save").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    a.download = `${name}-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "")}.log`;
    a.click();
  };
  const banner = (cls, msg, sub = "") => {
    const r = $("#result");
    if (!r) return;
    if (!cls) { r.classList.add("hidden"); return; }
    r.className = `result ${cls}`;
    r.innerHTML = `${cls === "run" ? `<div class="spin"></div>` : icon(cls === "ok" ? "check" : "alert")}<span>${esc(msg)}</span><span class="sub">${sub}</span>`;
  };
  const tick = async () => {
    if (!$("#devlog")) return;
    let delay = 1000;
    try {
      const r = await api("GET", `/api/devices/${name}/device-log?since=${since}`);
      if (r.error) {
        failures++;
        if (r.unsupported) {
          return banner("err", "No live log on this firmware", `${esc(r.error)} <button class="btn sm" onclick="openInstall('${esc(name)}')">Install</button>`);
        }
        banner("err", r.offline ? "Router unreachable, retrying..." : r.error, r.offline ? esc(r.error) : "");
        $("#devlog-state").textContent = "disconnected";
        delay = Math.min(10000, 1000 * failures);
      } else if (r.busy) {
        $("#devlog-state").textContent = "paused while an update uploads";
      } else {
        failures = 0;
        banner(null);
        $("#devlog-state").textContent = "live";
        if (r.restarted && since) out.write("--- router restarted ---\n");
        if (r.dropped) out.write("--- some output was dropped (buffer full) ---\n");
        const chunk = (r.text || "").replace(ANSI_RE, "").replace(/\r/g, "");
        if (chunk) { out.write(chunk); text += chunk; }
        since = r.next;
      }
    } catch (e) {
      console.error(e);
      delay = 3000;
    }
    poll.timer = setTimeout(tick, delay);
  };
  tick();
}

// ---------- builds & logs ----------
async function openBuilds(name) {
  const [builds, logs] = await Promise.all([api("GET", `/api/devices/${name}/builds`), api("GET", `/api/devices/${name}/logs`)]);
  const n = esc(name);
  const rows = builds.map((b) => `<tr>
    <td><code>${esc(b.id)}</code>${b.deployed ? ` <span class="tag ok">installed</span>` : ""}</td>
    <td>${esc(b.idf_version)}</td><td class="small">${esc(chipTitle(b.host_chip))} + ${esc(chipTitle(b.rcp_chip))}</td>
    <td><span class="tag ${b.status === "success" ? "ok" : b.status === "failed" ? "err" : "info"}">${esc(b.status)}</span></td>
    <td class="acts">
      <button class="btn sm" ${b.status === "success" ? "" : "disabled"} onclick="openInstall('${n}','${esc(b.id)}')">Install</button>
      <button class="btn sm" onclick="openInstallLog('${n}','${esc(b.id)}')">Log</button>
      <button class="iconbtn bare" title="Delete build" ${b.status === "running" ? "disabled" : ""} onclick="deleteBuild('${n}','${esc(b.id)}')">${icon("trash")}</button>
    </td></tr>`).join("");
  const events = logs.events.slice().reverse().map((e) => `<div class="small" style="padding:3px 0"><span class="muted">${esc(e.time.replace("T", " "))}</span> ${esc(e.text)}</div>`).join("");
  openModal(`Build history — ${name}`, `
    ${builds.length ? `<table><thead><tr><th>Build</th><th>ESP-IDF</th><th>Chips</th><th>Status</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : `<p class="muted">No builds yet.</p>`}
    <h3>Router events</h3>${events || `<p class="muted">No events.</p>`}`,
    `<button class="btn primary" onclick="closeModal()">Close</button>`);
}

async function deleteBuild(name, id) {
  if (!confirm(`Delete build ${id}?`)) return;
  await api("DELETE", `/api/devices/${name}/builds/${id}`);
  openBuilds(name);
}

async function deleteDevice(name) {
  if (!confirm(`Delete /config/${name}.yaml? Builds are kept unless you also confirm the next prompt.`)) return;
  const builds = confirm("Also delete its builds?");
  await api("DELETE", `/api/devices/${name}${builds ? "?builds=1" : ""}`);
  if (state.drawer === name) closeDrawer();
  closeModal();
}

// ---------- discover ----------
async function openDiscover() {
  openModal("Discover border routers", `<div class="result run" style="border-radius:8px"><div class="spin"></div><span>Browsing mDNS...</span></div>`,
    `<button class="btn primary" onclick="closeModal()">Close</button>`);
  try {
    const r = await api("GET", "/api/discover");
    const known = new Set(state.devices.map((d) => (d.address || "").replace(/^https?:\/\//, "").split(":")[0]));
    const rows = r.candidates.map((c) => `<tr><td><b>${esc(c.name)}</b></td><td class="file">${esc(c.ip)}</td>
      <td>${c.ota ? `<span class="tag ok">OTA ${esc(c.version || "")}</span>` : `<span class="tag">no OTA endpoint</span>`}
        ${c.ota && c.locked === false ? `<span class="tag warn" title="Anyone on the network can install firmware">open</span>` : ""}</td>
      <td>${known.has(c.ip) ? `<span class="tag info">configured</span>` : ""}
        ${c.ota && c.locked === false ? `<button class="btn sm" onclick="adoptRouter('${esc(c.ip)}','${esc(c.name)}')">Adopt</button>` : ""}</td></tr>`).join("");
    $("#modal-body").innerHTML = rows ? `<table><thead><tr><th>Name</th><th>Address</th><th>Firmware</th><th></th></tr></thead><tbody>${rows}</tbody></table>`
      : `<p class="muted">No Thread border routers found on this network.</p>`;
  } catch (e) {
    $("#modal-body").innerHTML = `<div class="warnbox">${esc(e.message)}</div>`;
  }
}

// Lock an open router (flashed from the browser) with an OTA key: reuse the config that points at it, or create one.
async function adoptRouter(ip, mdnsName) {
  let name = (state.devices.find((d) => (d.address || "").replace(/^https?:\/\//, "").split(":")[0] === ip) || {}).name;
  try {
    if (!name) {
      const suggested = mdnsName.toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-+|-+$/g, "") || "otbr";
      name = prompt(`Name for the router at ${ip} (lowercase letters, digits and -)`, suggested);
      if (!name) return;
      const secret = `${name.replace(/-/g, "_")}_ota_key`;
      await api("PUT", `/api/secrets/${secret}`, { generate: true });
      await api("POST", "/api/devices", { name, yaml:
        `otbr:\n  name: ${name}\n  address: ${ip}\nboard: esp-thread-br-v1.2\nota:\n  key: !secret ${secret}\n` });
    }
    const r = await api("POST", `/api/devices/${name}/adopt`);
    $("#modal-body").innerHTML = `<div class="result ok" style="border-radius:8px"><span>${esc(name)}: ${esc(r.message)}. Check <code>board</code> in its config before the first install.</span></div>`;
  } catch (e) {
    $("#modal-body").innerHTML = `<div class="warnbox">${esc(e.message)}</div>`;
  }
}

// ---------- secrets ----------
async function openSecrets() {
  let list = [], err = "";
  try { list = (await api("GET", "/api/secrets")).secrets; } catch (e) { err = e.message; }
  const rows = list.map((s) => `<tr><td><code>${esc(s.name)}</code></td>
    <td><span class="secret-val muted" data-s="${esc(s.name)}">${s.set ? "&bull;".repeat(Math.min(s.length, 12)) + ` (${s.length})` : "empty"}</span></td>
    <td class="acts"><button class="iconbtn bare" title="Show" onclick="toggleSecret(this,'${esc(s.name)}')">${icon("eye")}</button>
    <button class="iconbtn bare" title="Copy" onclick="copySecret(this,'${esc(s.name)}')">${icon("copy")}</button>
    <button class="btn sm" onclick="setSecret('${esc(s.name)}')">Change</button>
    ${/_ota_key$/.test(s.name) ? `<button class="btn sm" onclick="genSecret('${esc(s.name)}', true)">Generate</button>` : ""}
    <button class="iconbtn bare" title="Delete" onclick="delSecret('${esc(s.name)}')">${icon("trash")}</button></td></tr>`).join("");
  openModal("Secrets", `${err ? `<div class="warnbox">${esc(err)}</div>` : ""}
    <p class="muted">Stored in <code>/config/secrets.yaml</code> on the builder and referenced from device configs as <code>!secret name</code>. Values stay hidden until you show or copy one.</p>
    <table><thead><tr><th>Name</th><th>Value</th><th></th></tr></thead><tbody>${rows || `<tr><td colspan="3" class="muted">No secrets yet.</td></tr>`}</tbody></table>
    <h3>Add</h3><div class="grid2"><div class="field"><input id="sec-name" placeholder="name, e.g. home_wifi_password"></div>
    <div class="field"><input id="sec-val" type="password" placeholder="value"></div></div>
    <div class="row"><button class="btn primary" onclick="addSecret()">Save</button><button class="btn" onclick="genSecret($('#sec-name').value, false)">Generate OTA key</button></div>
    <div id="sec-out" style="margin-top:12px"></div>`, `<button class="btn primary" onclick="closeModal()">Close</button>`);
}

// navigator.clipboard only exists on HTTPS/localhost; the builder is usually plain HTTP on the LAN.
async function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.style.position = "fixed";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  const ok = document.execCommand("copy");
  ta.remove();
  if (!ok) throw new Error("the browser refused to copy");
}

async function toggleSecret(btn, name) {
  const cell = $(`.secret-val[data-s="${CSS.escape(name)}"]`);
  if (cell.dataset.masked !== undefined) {
    cell.innerHTML = cell.dataset.masked;
    cell.classList.add("muted");
    delete cell.dataset.masked;
    btn.innerHTML = icon("eye");
    btn.title = "Show";
    return;
  }
  try {
    const r = await api("GET", `/api/secrets/${encodeURIComponent(name)}`);
    cell.dataset.masked = cell.innerHTML;
    cell.innerHTML = `<code class="revealed">${esc(r.value)}</code>`;
    cell.classList.remove("muted");
    btn.innerHTML = icon("eyeoff");
    btn.title = "Hide";
  } catch (e) { alert(e.message); }
}

async function copySecret(btn, name) {
  try {
    const r = await api("GET", `/api/secrets/${encodeURIComponent(name)}`);
    await copyText(r.value);
    btn.innerHTML = icon("ok");
    setTimeout(() => { btn.innerHTML = icon("copy"); }, 1200);
  } catch (e) { alert(`Could not copy: ${e.message}`); }
}

async function addSecret() {
  const name = $("#sec-name").value.trim(), value = $("#sec-val").value;
  if (!name || !value) return alert("name and value required");
  try { await api("PUT", `/api/secrets/${encodeURIComponent(name)}`, { value }); openSecrets(); } catch (e) { alert(e.message); }
}

async function setSecret(name) {
  const value = prompt(`New value for ${name}`);
  if (!value) return;
  try { await api("PUT", `/api/secrets/${encodeURIComponent(name)}`, { value }); openSecrets(); } catch (e) { alert(e.message); }
}

async function genSecret(name, exists) {
  name = (name || "").trim();
  if (!name) return alert("enter a secret name first");
  if (exists && !confirm(`Replace ${name} with a new key?\n\nRouters running firmware built with the old key will refuse installs over the network until you install once with the old key (Install > "different OTA key") or over USB.`)) return;
  try {
    const r = await api("PUT", `/api/secrets/${encodeURIComponent(name)}`, { generate: true });
    await openSecrets();
    $("#sec-out").innerHTML = `<div class="warnbox">New key for <code>${esc(name)}</code>, shown once:</div><p class="keybox"><code id="genkey">${esc(r.generated)}</code></p>
      <button class="btn" onclick="copyText($('#genkey').textContent)">Copy</button>`;
  } catch (e) { alert(e.message); }
}

async function delSecret(name) {
  if (!confirm(`Delete secret ${name}? Configs that reference it will fail validation.`)) return;
  await api("DELETE", `/api/secrets/${encodeURIComponent(name)}`);
  openSecrets();
}

// ---------- boot ----------
paintIcons();
$$(".viewtoggle button").forEach((b) => { b.innerHTML = icon(b.dataset.view); b.onclick = () => { state.view = b.dataset.view; localStorage.setItem("otbr.view", state.view); render(); }; });
$("#btn-menu").innerHTML = icon("dots");
$("#btn-menu").onclick = (e) => showMenu(e.currentTarget, appMenu());
$("#btn-filter").onclick = (e) => showMenu(e.currentTarget, FILTERS.map(([id, label]) => ({
  label, checked: state.filter === id, action: () => { state.filter = id; render(); } })));
$("#search").oninput = (e) => { state.search = e.target.value; render(); };
$("#fab").onclick = openWizard;
$("#cards").onclick = onDeviceClick;
$("#table").onclick = onDeviceClick;
(async () => {
  await loadMeta();
  await refresh();
  checkUpdate();
  setInterval(checkUpdate, 3600 * 1000);
  setInterval(() => {
    if ($("#modal").classList.contains("hidden") && $("#editor-page").classList.contains("hidden") && $("#menu").classList.contains("hidden")) refresh();
  }, 3000);
})();
