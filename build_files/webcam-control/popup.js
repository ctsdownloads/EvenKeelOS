// The toolbar popup: draws what view.js says, and saves each change straight away.
(() => {
  "use strict";
  const shared = EvenkeelWebcamControl;
  const say = (key, value) => chrome.i18n.getMessage(key, value);
  const view = WebcamControlView(say);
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
    const reset = el("button", { type: "button", className: "link", textContent: say("reset"), hidden: !row.set });
    reset.setAttribute("aria-label", say("resetSetting", row.label));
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
      el("label", { htmlFor: box.id, className: "muted", textContent: say("automatic") }), box);
  }

  function column(col) {
    const rows = col.rows.map((row) => (row.kind === "auto" ? autoRow(row) : sliderRow(row)));
    const notes = [col.empty, col.moveNote ? say("moveNote") : ""].filter(Boolean)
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
    byId("camera").textContent = camera ? say("cameraLine", camera.name || say("yourCamera")) : "";
    byId("waiting").hidden = Boolean(camera);
    byId("waiting").textContent = say("noCamera");
    byId("picture").hidden = !camera;
    byId("columns").hidden = !camera;
    byId("status").textContent = say("saved");
    if (!camera) return;
    byId("sizes").replaceChildren(...view.sizes(camera, profile()).map((c) => chip(c, view.change.size)));
    byId("rates").replaceChildren(...view.rates(camera, profile()).map((c) => chip(c, view.change.rate)));
    byId("rate-note").textContent = view.rateNote(camera);
    byId("columns").replaceChildren(...view.columns(camera, profile()).map(column));
  }

  for (const node of document.querySelectorAll("[data-i18n]")) node.textContent = say(node.dataset.i18n);
  for (const node of document.querySelectorAll("[data-i18n-label]")) {
    node.setAttribute("aria-label", say(node.dataset.i18nLabel));
  }
  document.documentElement.lang = chrome.i18n.getUILanguage();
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
  byId("forget").addEventListener("click", () => chrome.storage.local.remove("starts"));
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
