"use strict";

// ---------- helpers ----------
const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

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

const state = { info: null, boards: [], chips: {}, schema: null, devices: [], modalCleanup: null };

function openModal(title, bodyHtml, footHtml = "", onClose = null) {
  closeModal();
  $("#modal-title").textContent = title;
  $("#modal-body").innerHTML = bodyHtml;
  $("#modal-foot").innerHTML = footHtml;
  $("#modal").classList.remove("hidden");
  state.modalCleanup = onClose;
}

function closeModal() {
  if (state.modalCleanup) { try { state.modalCleanup(); } catch (e) { console.error(e); } }
  state.modalCleanup = null;
  $("#modal").classList.add("hidden");
  $("#modal-body").innerHTML = "";
  $("#modal-foot").innerHTML = "";
  refresh();
}
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#modal").classList.contains("hidden")) closeModal(); });

function fmtUptime(s) {
  if (s == null) return "";
  const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m ${s % 60}s`;
}

function chipTitle(id) { return (state.chips[id] || {}).title || id; }

// ---------- dashboard ----------
async function loadMeta() {
  const [info, boards, chips, schema] = await Promise.all([
    api("GET", "/api/info"), api("GET", "/api/boards"), api("GET", "/api/chips"), api("GET", "/api/schema")]);
  state.info = info;
  state.boards = boards;
  state.chips = Object.fromEntries(chips.map((c) => [c.id, c]));
  state.schema = schema;
  $("#info").textContent = `ESP-IDF recommended ${info.idf.recommended} · minimum ${info.idf.minimum}`;
}

async function refresh() {
  try {
    const [devices, info] = await Promise.all([api("GET", "/api/devices"), api("GET", "/api/info")]);
    state.devices = devices;
    state.info = info;
    renderCards();
    const b = info.building;
    $("#building").classList.toggle("hidden", !b);
    if (b) $("#building").innerHTML = `Building <b>${esc(b.device)}</b> (${esc(b.id)}) &middot; <a href="#" onclick="openLogs('${esc(b.device)}','${esc(b.id)}','build');return false">show log</a>`;
  } catch (e) {
    console.error(e);
  }
}

function renderCards() {
  const root = $("#cards");
  $("#empty").classList.toggle("hidden", state.devices.length > 0);
  root.innerHTML = state.devices.map(cardHtml).join("");
}

function cardHtml(d) {
  const st = d.router.status;
  const dev = d.device;
  let dot = "", online = "no address";
  if (d.router.url) {
    if (st) { dot = st.pending_verify ? "warn" : st.state === "failed" ? "err" : "ok"; online = `${st.state}`; }
    else { dot = "err"; online = "offline"; }
  }
  const badges = [];
  if (!d.valid) badges.push(`<span class="badge err">${d.errors} config error${d.errors === 1 ? "" : "s"}</span>`);
  if (d.warnings) badges.push(`<span class="badge warn">${d.warnings} warning${d.warnings === 1 ? "" : "s"}</span>`);
  if (d.building) badges.push(`<span class="badge info">building</span>`);
  if (d.push) badges.push(`<span class="badge info">installing ${esc(d.push.version)}</span>`);
  if (st && st.pending_verify) badges.push(`<span class="badge warn">pending verify</span>`);
  let idfRow = dev ? esc(dev.idf_version) + (dev.idf_requested === "recommended" ? " (recommended)" : "") : "-";
  if (dev && st && st.idf && st.idf !== dev.idf_version) {
    idfRow += ` <span class="badge warn">router runs ${esc(st.idf)}</span>`;
  }
  const update = dev && st && d.last_build && d.last_build.status === "success" && st.version !== d.last_build.version;
  if (update) badges.push(`<span class="badge info">newer build available</span>`);
  const board = dev ? `${esc(dev.board.title)}<div class="muted small">${esc(chipTitle(dev.board.host_chip))} + ${esc(chipTitle(dev.board.rcp_chip))}</div>` : "-";
  const n = esc(d.name);
  return `<div class="card">
    <div class="card-head"><span class="dot ${dot}"></span><h3>${n}</h3><div class="spacer"></div>
      <span class="muted small">${esc(online)}</span></div>
    <div class="kv">
      <div>Board</div><div>${board}</div>
      <div>Address</div><div>${esc(dev ? dev.address || "not set" : "-")}</div>
      <div>ESP-IDF</div><div>${idfRow}</div>
      <div>Running</div><div>${st ? `${esc(st.version)} <span class="muted small">on ${esc(st.partition)}${st.uptime_s != null ? `, up ${fmtUptime(st.uptime_s)}` : ""}</span>` : "-"}</div>
      ${st && st.rcp ? `<div>RCP</div><div class="small">${esc(st.rcp)}</div>` : ""}
      <div>Last build</div><div>${d.last_build ? `${esc(d.last_build.id)} <span class="badge ${d.last_build.status === "success" ? "ok" : d.last_build.status === "failed" ? "err" : "info"}">${esc(d.last_build.status)}</span>` : "-"}</div>
    </div>
    <div class="badges">${badges.join("")}</div>
    <div class="actions">
      <button onclick="openEditor('${n}')">Edit</button>
      <button onclick="validateDevice('${n}')">Validate</button>
      <button class="primary" onclick="openInstall('${n}')" ${d.valid ? "" : "disabled title='Fix config errors first'"}>Install</button>
      <button onclick="openBuilds('${n}')">Builds</button>
    </div>
  </div>`;
}

async function validateDevice(name) {
  const r = await api("POST", `/api/devices/${name}/validate`);
  const body = r.issues.length ? issuesHtml(r.issues, false) : `<p class="badge ok">Config is valid.</p>`;
  openModal(`Validate ${name}`, body + (r.device ? summaryHtml(r.device) : ""),
    `<button onclick="openEditor('${esc(name)}')">Open editor</button><button onclick="closeModal()">Close</button>`);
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
    `<div class="issue ${i.level}" ${clickable ? `data-line="${i.line}"` : ""}><b>${i.level}</b> line ${i.line}${i.path ? ` <code>${esc(i.path)}</code>` : ""}: ${esc(i.message)}</div>`).join("")}</div>`;
}

// ---------- wizard ----------
const STEPS = [["device", "Device"], ["board", "Board"], ["pins", "Pins"], ["firmware", "ESP-IDF"], ["network", "Wi-Fi"],
  ["ota", "OTA key"], ["thread", "Thread"], ["review", "Review"]];
const wiz = { answers: {}, questions: [], errors: {}, step: "device" };

async function openWizard() {
  wiz.answers = {};
  wiz.errors = {};
  wiz.step = "device";
  openModal("New device", `<div id="wiz"></div>`, `<button id="wiz-back">Back</button><button id="wiz-next" class="primary">Next</button>`);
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
    root.querySelectorAll(".board-opt").forEach((b) => b.onclick = () => set(b.dataset.v));
  } else if (q.type === "select") {
    $("select", root).onchange = (e) => set(q.choices[+e.target.value].value);
  } else if (q.type === "choice") {
    root.querySelectorAll("button").forEach((b) => b.onclick = () => set(q.choices[+b.dataset.i].value));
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
      `<li><code>${esc(k)}</code> (${v.length} chars)${v.overwrites ? ` <span class="badge warn">overwrites existing</span>` : ""}</li>`).join("");
    const keyNote = wiz.answers.ota_mode === "generate" || (!wiz.answers.ota_mode && r.secrets[Object.keys(r.secrets).find((k) => k.endsWith("_ota_key"))])
      ? `<p class="small muted">A new OTA key is generated when you create the device and shown once.</p>` : "";
    const errors = r.issues.filter((i) => i.level === "error");
    $("#wiz").innerHTML = head + `<h3>Generated config</h3><pre class="log" style="height:auto;max-height:40vh">${esc(r.yaml)}</pre>
      ${issuesHtml(r.issues, false)}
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
      <button onclick="navigator.clipboard.writeText($('#newkey').textContent)">Copy key</button>` : "";
    openModal(`Created ${r.name}`, `<p>Wrote <code>/config/${esc(r.name)}.yaml</code>.</p>${issuesHtml(r.issues, false)}${keyHtml}`,
      `<button onclick="openEditor('${esc(r.name)}')">Open editor</button><button class="primary" onclick="openInstall('${esc(r.name)}')">Install</button>`);
  } catch (e) {
    $("#wiz-next").disabled = false;
    alert(e.message + (e.data && e.data.issues ? "\n" + e.data.issues.map((i) => i.message).join("\n") : ""));
  }
}

// ---------- YAML editor ----------
let cm = null;

async function openEditor(name) {
  const text = await api("GET", `/api/devices/${name}/config`);
  openModal(`Edit ${name}.yaml`, `<textarea id="editor"></textarea><div id="ed-issues"></div>
    <p class="small muted">Ctrl-Space for suggestions. Secrets: <code>key: !secret name</code> (see Secrets).</p>`,
    `<span id="ed-status" class="muted small"></span><div class="spacer"></div>
     <button onclick="editorValidate()">Validate</button><button class="primary" onclick="editorSave()">Save</button>`,
    () => { cm = null; });
  cm = CodeMirror.fromTextArea($("#editor"), {
    mode: "yaml", theme: "material-darker", lineNumbers: true, indentUnit: 2, tabSize: 2,
    extraKeys: { "Ctrl-Space": "autocomplete", Tab: (c) => c.replaceSelection("  ") },
    hintOptions: { hint: schemaHint, completeSingle: false },
  });
  cm.device = name;
  cm.setValue(text);
  cm.clearHistory();
  let timer = null;
  cm.on("change", () => { clearTimeout(timer); timer = setTimeout(editorValidate, 700); $("#ed-status").textContent = "unsaved"; });
  cm.on("inputRead", (c, ch) => { if (/[\w:]/.test(ch.text[0] || "")) c.showHint({ completeSingle: false }); });
  editorValidate();
}

function markIssues(issues) {
  if (!cm) return;
  for (let i = 0; i < cm.lineCount(); i++) cm.removeLineClass(i, "background");
  for (const i of issues) if (i.level !== "info") cm.addLineClass(i.line - 1, "background", `cm-line-${i.level}`);
  $("#ed-issues").innerHTML = issuesHtml(issues);
  document.querySelectorAll("#ed-issues .issue").forEach((el) => el.onclick = () => {
    cm.focus(); cm.setCursor({ line: +el.dataset.line - 1, ch: 0 });
  });
}

async function editorValidate() {
  if (!cm) return;
  const r = await api("POST", `/api/devices/${cm.device}/validate`, cm.getValue(), true);
  markIssues(r.issues);
  return r;
}

async function editorSave() {
  const r = await api("PUT", `/api/devices/${cm.device}/config`, cm.getValue(), true);
  markIssues(r.issues);
  const errs = r.issues.filter((i) => i.level === "error").length;
  $("#ed-status").textContent = errs ? `saved with ${errs} error${errs === 1 ? "" : "s"}` : "saved";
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

function yamlPath(editor, lineNo, indent) {
  const path = [];
  let want = indent;
  for (let i = lineNo - 1; i >= 0 && want > 0; i--) {
    const m = /^(\s*)([A-Za-z0-9_]+):/.exec(editor.getLine(i));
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

function schemaHint(editor) {
  const cur = editor.getCursor();
  const line = editor.getLine(cur.line).slice(0, cur.ch);
  const indent = /^\s*/.exec(line)[0].length;
  const path = yamlPath(editor, cur.line, indent);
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

// ---------- install ----------
const poll = { timer: null };

function stopPoll() { clearTimeout(poll.timer); poll.timer = null; }

async function openInstall(name, buildId = null) {
  const card = state.devices.find((d) => d.name === name) || await api("GET", `/api/devices/${name}`);
  const addr = card.device && card.device.address;
  const reuse = buildId ? `<p>Using existing build <code>${esc(buildId)}</code>.</p>` : "";
  openModal(`Install ${name}`, `${reuse}
    <div class="modes">
      <button class="mode" data-m="ota" ${addr ? "" : "disabled"}><b>Wirelessly</b><span>${addr ? `Build, upload to ${esc(addr)} and wait until the router confirms it.` : "Set otbr.address first."}</span></button>
      <button class="mode" data-m="usb"><b>Plug into this computer</b><span>Build, then flash over USB from the browser (Chrome/Edge, HTTPS or localhost).</span></button>
      <button class="mode" data-m="download"><b>Manual download</b><span>Build, then download the OTA image or the full flash parts.</span></button>
    </div>
    ${buildId ? "" : `<div class="row"><label class="toggle"><input type="checkbox" id="opt-rcp"> Rebuild RCP</label>
      <label class="toggle"><input type="checkbox" id="opt-clean"> Clean build</label></div>`}
    <details style="margin-top:10px"><summary class="muted">Router runs firmware with a different OTA key?</summary>
      <div class="field" style="margin-top:8px"><input id="opt-key" type="password" placeholder="old OTA key, used for this push only"></div></details>
    <div id="inst-out" style="margin-top:14px"></div>`, "", stopPoll);
  document.querySelectorAll(".mode").forEach((b) => b.onclick = () => startInstall(name, b.dataset.m, buildId));
}

async function startInstall(name, mode, buildId) {
  document.querySelectorAll(".mode").forEach((b) => { b.disabled = true; b.classList.toggle("on", b.dataset.m === mode); });
  const body = { mode, key: ($("#opt-key") || {}).value || undefined };
  if (buildId) body.build_id = buildId;
  else { body.rebuild_rcp = $("#opt-rcp").checked; body.clean = $("#opt-clean").checked; }
  const out = $("#inst-out");
  try {
    const r = await api("POST", `/api/devices/${name}/install`, body);
    const b = r.build;
    out.innerHTML = `<div class="row"><b id="inst-phase"></b><div class="spacer"></div>
      <a href="/images/${esc(name)}/${esc(b.id)}/build.log" target="_blank" class="small">raw build log</a></div><pre class="log" id="inst-log"></pre><div id="inst-done"></div>`;
    followInstall(name, b.id, mode, b.status !== "running" ? (mode === "ota" ? "push" : "done") : "build");
  } catch (e) {
    out.innerHTML = `<div class="warnbox">${esc(e.message)}</div>${e.data && e.data.issues ? issuesHtml(e.data.issues, false) : ""}`;
    document.querySelectorAll(".mode").forEach((b) => b.disabled = false);
  }
}

function followInstall(name, id, mode, phase) {
  const offsets = { build: 0, push: 0 };
  const log = $("#inst-log");
  const setPhase = (t) => { const el = $("#inst-phase"); if (el) el.textContent = t; };
  const tick = async () => {
    if (!$("#inst-log")) return;
    try {
      if (phase === "build") {
        setPhase("Building...");
        const r = await api("GET", `/api/devices/${name}/builds/${id}/log?offset=${offsets.build}`);
        offsets.build = r.offset;
        if (r.text) { log.textContent += r.text; log.scrollTop = log.scrollHeight; }
        if (r.status === "failed") { setPhase(`Build failed: ${r.build.error || ""}`); return; }
        if (r.status === "success") {
          log.textContent += "\n";
          phase = mode === "ota" ? "push" : "done";
        }
      } else if (phase === "push") {
        setPhase("Installing over the network...");
        const r = await api("GET", `/api/devices/${name}/builds/${id}/log?kind=push&offset=${offsets.push}`);
        offsets.push = r.offset;
        if (r.text) { log.textContent += r.text; log.scrollTop = log.scrollHeight; }
        const last = log.textContent.split("== Push").pop();
        const end = /== (Done|Failed|Not pushed|Router came back|Gave up)/.exec(last);
        if (r.status === "done" && end) {
          setPhase(end[1] === "Done" ? "Installed and confirmed by the router" : "Install did not complete (see log)");
          return;
        }
      }
      if (phase === "done") {
        setPhase("Build ready");
        $("#inst-done").innerHTML = doneHtml(name, id, mode);
        return;
      }
    } catch (e) { console.error(e); }
    poll.timer = setTimeout(tick, 1500);
  };
  tick();
}

function doneHtml(name, id, mode) {
  const base = `/images/${esc(name)}/${esc(id)}`;
  if (mode === "usb") {
    return `<p>Connect the board's USB port, then:</p>
      <esp-web-install-button manifest="${base}/manifest.json"><button slot="activate" class="primary">Flash over USB</button>
      <span slot="unsupported" class="warnbox">This browser cannot flash over USB (use Chrome or Edge, over HTTPS or localhost).</span>
      <span slot="not-allowed" class="warnbox">USB flashing needs HTTPS (or localhost).</span></esp-web-install-button>`;
  }
  return `<div class="row"><a href="${base}/ota_with_rcp_image"><button class="primary">OTA image (host + RCP)</button></a>
    <a href="${base}/sdkconfig"><button>sdkconfig</button></a><a href="${base}/build_inputs.json"><button>build inputs</button></a>
    <a href="${base}/manifest.json" target="_blank"><button>flash manifest</button></a></div>
    <p class="small muted">The OTA image goes to the router's /ota/upload (or the web UI); full flash parts are listed in the manifest.</p>`;
}

// ---------- builds & logs ----------
async function openBuilds(name) {
  const [builds, logs] = await Promise.all([api("GET", `/api/devices/${name}/builds`), api("GET", `/api/devices/${name}/logs`)]);
  const rows = builds.map((b) => `<tr>
    <td><code>${esc(b.id)}</code>${b.deployed ? ` <span class="badge ok">deployed</span>` : ""}</td>
    <td>${esc(b.idf_version)}</td><td class="small">${esc(chipTitle(b.host_chip))} + ${esc(chipTitle(b.rcp_chip))}</td>
    <td><span class="badge ${b.status === "success" ? "ok" : b.status === "failed" ? "err" : "info"}">${esc(b.status)}</span></td>
    <td class="acts">
      <button ${b.status === "success" ? "" : "disabled"} onclick="openInstall('${esc(name)}','${esc(b.id)}')">Install</button>
      <button onclick="openLogs('${esc(name)}','${esc(b.id)}','build')">Build log</button>
      <button ${b.has_push_log ? "" : "disabled"} onclick="openLogs('${esc(name)}','${esc(b.id)}','push')">Push log</button>
      <button class="danger" ${b.status === "running" ? "disabled" : ""} onclick="deleteBuild('${esc(name)}','${esc(b.id)}')">Delete</button>
    </td></tr>`).join("");
  const events = logs.events.map((e) => `<div class="small"><span class="muted">${esc(e.time.replace("T", " "))}</span> ${esc(e.text)}</div>`).join("");
  openModal(`${name}: builds and events`, `
    ${builds.length ? `<table><tr><th>Build</th><th>ESP-IDF</th><th>Chips</th><th>Status</th><th></th></tr>${rows}</table>` : `<p class="muted">No builds yet.</p>`}
    <h3>Router events</h3>${events || `<p class="muted">No events.</p>`}`,
    `<button class="danger" onclick="deleteDevice('${esc(name)}')">Delete device</button><div class="spacer"></div><button onclick="closeModal()">Close</button>`);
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
  closeModal();
}

async function openLogs(name, id, kind) {
  openModal(`${name} ${id}: ${kind} log`, `<pre class="log" id="logview"></pre>`,
    `<a href="/images/${esc(name)}/${esc(id)}/build.log" target="_blank"><button>Raw build log</button></a><button onclick="openBuilds('${esc(name)}')">Back</button>`, stopPoll);
  let offset = 0;
  const tick = async () => {
    const el = $("#logview");
    if (!el) return;
    const r = await api("GET", `/api/devices/${name}/builds/${id}/log?offset=${offset}${kind === "push" ? "&kind=push" : ""}`);
    offset = r.offset;
    if (r.text) { const bottom = el.scrollTop + el.clientHeight >= el.scrollHeight - 20; el.textContent += r.text; if (bottom) el.scrollTop = el.scrollHeight; }
    if (r.status === "running" || r.text) poll.timer = setTimeout(tick, 1500);
  };
  tick();
}

// ---------- secrets ----------
async function openSecrets() {
  let list = [], err = "";
  try { list = (await api("GET", "/api/secrets")).secrets; } catch (e) { err = e.message; }
  const rows = list.map((s) => `<tr><td><code>${esc(s.name)}</code></td><td class="muted">${s.set ? "&bull;".repeat(Math.min(s.length, 12)) + ` (${s.length})` : "empty"}</td>
    <td class="acts"><button onclick="setSecret('${esc(s.name)}')">Change</button>
    ${/_ota_key$/.test(s.name) ? `<button onclick="genSecret('${esc(s.name)}', true)">Generate</button>` : ""}
    <button class="danger" onclick="delSecret('${esc(s.name)}')">Delete</button></td></tr>`).join("");
  openModal("Secrets", `${err ? `<div class="warnbox">${esc(err)}</div>` : ""}
    <p class="muted">Stored in <code>/config/secrets.yaml</code> on the builder and referenced from device configs as <code>!secret name</code>. Values are never sent back to the browser.</p>
    <table><tr><th>Name</th><th>Value</th><th></th></tr>${rows || `<tr><td colspan="3" class="muted">No secrets yet.</td></tr>`}</table>
    <h3>Add</h3><div class="grid2"><div class="field"><input id="sec-name" placeholder="name, e.g. home_wifi_password"></div>
    <div class="field"><input id="sec-val" type="password" placeholder="value"></div></div>
    <div class="row"><button class="primary" onclick="addSecret()">Save</button><button onclick="genSecret($('#sec-name').value, false)">Generate OTA key</button></div>
    <div id="sec-out" style="margin-top:12px"></div>`, `<button onclick="closeModal()">Close</button>`);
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
  if (exists && !confirm(`Replace ${name} with a new key?\n\nRouters running firmware built with the old key will refuse wireless installs until you install once with the old key (Install > "different OTA key") or over USB.`)) return;
  try {
    const r = await api("PUT", `/api/secrets/${encodeURIComponent(name)}`, { generate: true });
    await openSecrets();
    $("#sec-out").innerHTML = `<div class="warnbox">New key for <code>${esc(name)}</code>, shown once:</div><p class="keybox"><code id="genkey">${esc(r.generated)}</code></p>
      <button onclick="navigator.clipboard.writeText($('#genkey').textContent)">Copy</button>`;
  } catch (e) { alert(e.message); }
}

async function delSecret(name) {
  if (!confirm(`Delete secret ${name}? Configs that reference it will fail validation.`)) return;
  await api("DELETE", `/api/secrets/${encodeURIComponent(name)}`);
  openSecrets();
}

// ---------- boot ----------
$("#btn-new").onclick = openWizard;
$("#btn-secrets").onclick = openSecrets;
(async () => {
  await loadMeta();
  await refresh();
  setInterval(() => { if ($("#modal").classList.contains("hidden")) refresh(); }, 3000);
})();
