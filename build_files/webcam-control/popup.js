// The toolbar popup: draws what view.js says, and saves each change straight away.
(() => {
  "use strict";
  const shared = EvenkeelWebcamControl;
  const view = WebcamControlView;
  const byId = (id) => document.getElementById(id);
  let settings = shared.cleanSettings(null);
  let camera = null;

  function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
  }

  function profile() {
    return settings.profiles[settings.active];
  }

  function save(next) {
    if (next) settings.profiles[settings.active] = next;
    chrome.storage.local.set({ settings });
    draw();
  }

  function chip(choice, pick) {
    const button = el("button", { type: "button", textContent: choice.label });
    button.setAttribute("aria-pressed", String(choice.on));
    button.addEventListener("click", () => save(pick(profile(), choice.value)));
    return button;
  }

  function sliderRow(row) {
    const reset = el("button", { type: "button", className: "link", textContent: "Reset", hidden: !row.set });
    reset.setAttribute("aria-label", `Reset ${row.label}`);
    reset.addEventListener("click", () => save(view.change.reset(profile(), row.name)));
    const range = el("input", { type: "range", min: 0, max: 100, value: row.percent });
    range.setAttribute("aria-label", row.label);
    range.addEventListener("change", () => save(view.change.slide(profile(), row.name, range.value)));
    const ends = row.ends ? [el("div", { className: "ends" }, el("span", { textContent: row.ends[0] }),
      el("span", { textContent: row.ends[1] }))] : [];
    const line = el("div", { className: "line" }, el("span", { textContent: row.label }),
      el("span", { className: "muted", textContent: row.value }), reset);
    return el("div", { className: row.set ? "row" : "row unset" }, line, range, ...ends);
  }

  function autoRow(row) {
    const box = el("input", { type: "checkbox", checked: row.auto, id: `auto-${row.mode}` });
    box.addEventListener("change", () => save(view.change.automatic(profile(), row.mode, row.control, box.checked)));
    return el("div", { className: "line" }, el("span", { textContent: row.label }),
      el("label", { htmlFor: box.id, className: "muted", textContent: "Automatic" }), box);
  }

  function column(col) {
    const rows = col.rows.map((row) => (row.kind === "auto" ? autoRow(row) : sliderRow(row)));
    const notes = [col.empty, col.moveNote ? view.MOVE_NOTE : ""].filter(Boolean)
      .map((text) => el("span", { className: "muted small", textContent: text }));
    return el("section", { className: "card" }, el("h2", { textContent: col.title }), ...rows, ...notes);
  }

  function drawProfiles() {
    const names = Object.keys(settings.profiles);
    byId("profile").replaceChildren(...names.map((name) => new Option(name, name, false, name === settings.active)));
    byId("remove").hidden = names.length < 2;
  }

  function draw() {
    drawProfiles();
    byId("camera").textContent = camera ? `${camera.name || "Your camera"} · changes reach it right away` : "";
    byId("waiting").hidden = Boolean(camera);
    byId("waiting").textContent = view.NO_CAMERA;
    byId("picture").hidden = !camera;
    byId("columns").hidden = !camera;
    byId("status").textContent = "Saved. Works in Google Meet, Zoom, Teams, Jitsi, Webex and other meeting sites.";
    if (!camera) return;
    byId("sizes").replaceChildren(...view.sizes(camera, profile()).map((c) => chip(c, view.change.size)));
    byId("rates").replaceChildren(...view.rates(camera, profile()).map((c) => chip(c, view.change.rate)));
    byId("rate-note").textContent = view.rateNote(camera);
    byId("columns").replaceChildren(...view.columns(camera, profile()).map(column));
  }

  byId("profile").addEventListener("change", (event) => {
    settings.active = event.target.value;
    save();
  });
  byId("remove").addEventListener("click", () => {
    delete settings.profiles[settings.active];
    settings = shared.cleanSettings(settings);
    save();
  });
  byId("new").addEventListener("click", () => {
    byId("naming").hidden = false;
    byId("name").focus();
  });
  byId("cancel").addEventListener("click", () => { byId("naming").hidden = true; });
  byId("naming").addEventListener("submit", (event) => {
    event.preventDefault();
    const name = byId("name").value.trim();
    if (!name || Object.hasOwn(settings.profiles, name)) return;
    settings.profiles[name] = shared.clean(profile());
    settings.active = name;
    byId("name").value = "";
    byId("naming").hidden = true;
    save();
  });
  byId("reset").addEventListener("click", () => save(shared.clean({})));
  chrome.storage.local.get(["settings", "camera"]).then((stored) => {
    settings = shared.cleanSettings(stored.settings);
    camera = shared.cleanCamera(stored.camera);
    draw();
  });
  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== "local" || !changes.camera) return;
    camera = shared.cleanCamera(changes.camera.newValue);
    draw();
  });
})();
