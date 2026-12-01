// The toolbar popup: pick a profile and change its settings; each change is saved and sent at once.
(() => {
  "use strict";
  const shared = EvenkeelWebcamControl;
  const NAMES = { brightness: "Brightness", contrast: "Contrast", saturation: "Color strength", sharpness: "Sharpness",
    exposureCompensation: "Exposure adjust", exposureTime: "Exposure time", colorTemperature: "Color temperature",
    focusDistance: "Focus distance", zoom: "Zoom", pan: "Pan (left and right)", tilt: "Tilt (up and down)" };
  const MODE_NAMES = { exposureMode: "Exposure", whiteBalanceMode: "White balance", focusMode: "Focus" };
  const MODE_CHOICES = { "": "Camera's own", continuous: "Automatic", manual: "Manual" };
  const MIDDLE = 50;
  const byId = (id) => document.getElementById(id);
  let settings = shared.cleanSettings(null);

  function profile() {
    return settings.profiles[settings.active];
  }

  function save() {
    chrome.storage.local.set({ settings });
    show();
  }

  function fill(select, choices, chosen) {
    select.replaceChildren(...choices.map(([value, text]) => new Option(text, value, false, value === chosen)));
  }

  function controlRow(name) {
    const box = Object.assign(document.createElement("input"), { type: "checkbox", id: `set-${name}` });
    const label = Object.assign(document.createElement("label"), { htmlFor: box.id, textContent: NAMES[name] });
    const slider = Object.assign(document.createElement("input"), { type: "range", id: `value-${name}` });
    Object.assign(slider, { min: 0, max: 100 });
    slider.setAttribute("aria-label", NAMES[name]);
    box.addEventListener("change", () => {
      if (box.checked) profile().controls[name] = MIDDLE;
      else delete profile().controls[name];
      save();
    });
    slider.addEventListener("change", () => {
      profile().controls[name] = Number(slider.value);
      save();
    });
    return [box, label, slider];
  }

  function modeRow(name) {
    const select = Object.assign(document.createElement("select"), { id: `mode-${name}` });
    const label = Object.assign(document.createElement("label"), { htmlFor: select.id, textContent: MODE_NAMES[name] });
    fill(select, Object.entries(MODE_CHOICES));
    select.addEventListener("change", () => {
      if (select.value) profile().modes[name] = select.value;
      else delete profile().modes[name];
      save();
    });
    return [label, select];
  }

  function build() {
    fill(byId("resolution"), [["", "Camera's own"], ...shared.RESOLUTIONS.map((r) => [r, r.replace("x", " × ")])]);
    fill(byId("frameRate"), [["", "Camera's own"], ...shared.FRAME_RATES.map((f) => [String(f), `${f} per second`])]);
    byId("modes").replaceChildren(...Object.keys(shared.MODES).flatMap(modeRow));
    byId("controls").replaceChildren(...shared.CONTROLS.flatMap(controlRow));
    byId("resolution").addEventListener("change", (event) => {
      profile().resolution = event.target.value || undefined;
      save();
    });
    byId("frameRate").addEventListener("change", (event) => {
      profile().frameRate = event.target.value ? Number(event.target.value) : undefined;
      save();
    });
    byId("profile").addEventListener("change", (event) => {
      settings.active = event.target.value;
      save();
    });
    byId("add").addEventListener("click", addProfile);
    byId("remove").addEventListener("click", removeProfile);
  }

  function addProfile() {
    const name = byId("name").value.trim();
    if (!name || Object.hasOwn(settings.profiles, name)) return;
    settings.profiles[name] = shared.clean({});
    settings.active = name;
    byId("name").value = "";
    save();
  }

  function removeProfile() {
    delete settings.profiles[settings.active];
    settings = shared.cleanSettings(settings);
    save();
  }

  function show() {
    const now = profile();
    fill(byId("profile"), Object.keys(settings.profiles).map((name) => [name, name]), settings.active);
    byId("remove").disabled = Object.keys(settings.profiles).length < 2;
    byId("resolution").value = now.resolution || "";
    byId("frameRate").value = now.frameRate ? String(now.frameRate) : "";
    for (const name of Object.keys(shared.MODES)) byId(`mode-${name}`).value = now.modes[name] || "";
    for (const name of shared.CONTROLS) {
      byId(`set-${name}`).checked = name in now.controls;
      byId(`value-${name}`).disabled = !(name in now.controls);
      byId(`value-${name}`).value = String(now.controls[name] ?? MIDDLE);
    }
  }

  build();
  chrome.storage.local.get("settings").then((stored) => {
    settings = shared.cleanSettings(stored.settings);
    show();
  });
})();
