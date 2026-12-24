// Browser installer (install.md): version and board pickers over firmware/index.json, flashed with ESP Web Tools.
(function () {
  const ESP_WEB_TOOLS = "https://unpkg.com/esp-web-tools@10.5.2/dist/web/install-button.js?module";
  const RELEASES_URL = "https://github.com/kdpuvvadi/otbr-builder/releases";
  const SHOWN_RELEASES = 8;

  function start() {
    const root = document.getElementById("otbr-installer");
    if (!root || root.dataset.ready) return;
    root.dataset.ready = "1";
    const base = root.dataset.firmwareBaseUrl.replace(/\/$/, "") + "/firmware/";
    const version = document.getElementById("otbr-version");
    const board = document.getElementById("otbr-board");
    const button = document.getElementById("otbr-install");
    const status = document.getElementById("otbr-installer-status");
    let releases = [];

    function say(text, error) {
      status.textContent = text;
      status.classList.toggle("error", !!error);
    }

    function option(value, label, disabled) {
      const o = document.createElement("option");
      o.value = value;
      o.textContent = label;
      o.disabled = !!disabled;
      return o;
    }

    function allBoards() {
      const seen = new Map();
      for (const r of releases) for (const b of r.boards) if (!seen.has(b.id)) seen.set(b.id, b.title);
      return seen;
    }

    // Every board stays listed; the ones this version has no image for are disabled.
    function fillBoards() {
      const release = releases.find((r) => r.version === version.value);
      const available = new Map(release.boards.map((b) => [b.id, b]));
      const previous = board.value;
      board.replaceChildren();
      for (const [id, title] of allBoards()) {
        board.append(option(id, available.has(id) ? title : `${title} (not in this version)`, !available.has(id)));
      }
      const pick = available.has(previous) ? previous : release.boards[0].id;
      board.value = pick;
      board.disabled = false;
      update();
    }

    function update() {
      const release = releases.find((r) => r.version === version.value);
      const entry = release && release.boards.find((b) => b.id === board.value);
      if (!entry) return;
      button.manifest = base + entry.manifest;
      const chip = entry.chip.toUpperCase().replace(/^ESP32(?=.)/, "ESP32-");
      say(`${entry.title}, ${chip}: version ${release.version} (ESP-IDF ${release.idf}, ${release.date})`);
    }

    import(ESP_WEB_TOOLS).catch(() => say("Could not load ESP Web Tools; check your connection and reload.", true));

    fetch(base + "index.json", { cache: "no-cache" })
      .then((r) => {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      })
      .then((index) => {
        releases = (index.releases || []).filter((r) => r.boards && r.boards.length).slice(0, SHOWN_RELEASES);
        // The dev build (latest from main, untested) only shows on the dev docs or with ?dev in the URL.
        const wantDev = location.pathname.startsWith("/dev/") || new URLSearchParams(location.search).has("dev");
        const dev = wantDev && index.dev && index.dev.boards && index.dev.boards.length ? index.dev : null;
        if (dev) releases.unshift(dev);
        if (!releases.length) throw new Error("empty index");
        const label = (r, i) => (r === dev ? `${r.version} (development)` : i === (dev ? 1 : 0) ? `${r.version} (latest)` : r.version);
        version.replaceChildren(...releases.map((r, i) => option(r.version, label(r, i))));
        version.disabled = false;
        version.addEventListener("change", fillBoards);
        board.addEventListener("change", update);
        fillBoards();
      })
      .catch(() => {
        version.replaceChildren(option("", "Unavailable"));
        say("Could not load the list of images. Download them from ", true);
        const link = document.createElement("a");
        link.href = RELEASES_URL;
        link.textContent = "GitHub releases";
        status.append(link, ".");
      });
  }

  if (window.document$) window.document$.subscribe(start);
  else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
