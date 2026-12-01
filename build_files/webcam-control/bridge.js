// Runs on meeting pages in the extension's own space: hands page.js the profile and note text, keeps its camera report.
(() => {
  "use strict";
  // names and limit page.js uses; Chrome runs settings.js only in the page's world, not here, so they're written out
  const EVENT = "evenkeel-webcam-control";
  const CAMERA_EVENT = "evenkeel-webcam-control-camera";
  const START_EVENT = "evenkeel-webcam-control-start";
  const REPORT_LENGTH = 4000;
  const STARTS_LENGTH = 8000;
  const STARTS_CAMERAS = 8;
  const LABEL_LENGTH = 80;
  // the cameras' own values as kept in storage, as text; page.js checks every part of it before using any
  let starts = "";
  let settings;
  // one write at a time, each from what storage holds then, so values another tab kept aren't lost
  let writing = Promise.resolve();

  // page.js checks every value, so this only picks the active profile out of the stored settings
  function active(settings) {
    const profiles = settings && typeof settings.profiles === "object" ? settings.profiles : null;
    return profiles && Object.hasOwn(profiles, settings.active) ? profiles[settings.active] : {};
  }

  // the profile, the note's text in the browser's language, the kept values, and whether Forget just cleared them
  function send(forget = false) {
    const words = { camera: chrome.i18n.getMessage("noteCamera"), move: chrome.i18n.getMessage("noteMove") };
    const detail = JSON.stringify({ profile: active(settings), words, starts, forget });
    document.dispatchEvent(new CustomEvent(EVENT, { detail }));
  }

  function parsed(text) {
    try {
      const value = JSON.parse(text);
      return value !== null && typeof value === "object" && !Array.isArray(value) ? value : {};
    } catch {
      return {};
    }
  }

  // the values kept for one camera with new ones added; a value once kept is never changed
  function added(camera, start) {
    const values = camera !== null && typeof camera === "object" ? { ...camera } : {};
    for (const [key, value] of Object.entries(parsed(JSON.stringify(start)))) {
      if (!Object.hasOwn(values, key) && ["number", "string"].includes(typeof value)) values[key] = value;
    }
    return values;
  }

  // A camera's own values from page.js: kept the first time each one is seen, for a few cameras only.
  async function keepStart(text) {
    const { name, start } = parsed(text);
    if (typeof name !== "string" || name.length > LABEL_LENGTH) return;
    const stored = await chrome.storage.local.get("starts");
    const kept = parsed(typeof stored.starts === "string" ? stored.starts : "");
    if (!Object.hasOwn(kept, name) && Object.keys(kept).length >= STARTS_CAMERAS) return;
    const next = JSON.stringify({ ...kept, [name]: added(kept[name], start) });
    if (next.length > STARTS_LENGTH) return;
    starts = next;
    await chrome.storage.local.set({ starts });
  }

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== "local") return;
    if (changes.starts) {
      starts = typeof changes.starts.newValue === "string" ? changes.starts.newValue : "";
      if (!starts) send(true);
    }
    if (changes.settings) {
      settings = changes.settings.newValue;
      send();
    }
  });
  // kept as the page sent it, length-capped; the popup checks every part before showing anything from it
  document.addEventListener(CAMERA_EVENT, (event) => {
    if (typeof event.detail === "string" && event.detail.length <= REPORT_LENGTH) {
      chrome.storage.local.set({ camera: event.detail });
    }
  });
  document.addEventListener(START_EVENT, (event) => {
    if (typeof event.detail !== "string" || event.detail.length > STARTS_LENGTH) return;
    writing = writing.then(() => keepStart(event.detail)).catch(() => {});
  });
  chrome.storage.local.get(["settings", "starts"]).then((stored) => {
    settings = stored.settings;
    starts = typeof stored.starts === "string" ? stored.starts : "";
    send();
  });
})();
