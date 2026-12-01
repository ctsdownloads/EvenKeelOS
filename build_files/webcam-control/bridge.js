// Runs on meeting pages in the extension's own space: hands page.js the profile and note text, keeps its camera report.
(() => {
  "use strict";
  // names and limit page.js uses; Chrome runs settings.js only in the page's world, not here, so they're written out
  const EVENT = "evenkeel-webcam-control";
  const CAMERA_EVENT = "evenkeel-webcam-control-camera";
  const REPORT_LENGTH = 4000;

  // page.js checks every value, so this only picks the active profile out of the stored settings
  function active(settings) {
    const profiles = settings && typeof settings.profiles === "object" ? settings.profiles : null;
    return profiles && Object.hasOwn(profiles, settings.active) ? profiles[settings.active] : {};
  }

  // the profile, and the note's text in the browser's language, which page.js can't look up itself
  function send(settings) {
    const words = { camera: chrome.i18n.getMessage("noteCamera"), move: chrome.i18n.getMessage("noteMove") };
    const detail = JSON.stringify({ profile: active(settings), words });
    document.dispatchEvent(new CustomEvent(EVENT, { detail }));
  }

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area === "local" && changes.settings) send(changes.settings.newValue);
  });
  // kept as the page sent it, length-capped; the popup checks every part before showing anything from it
  document.addEventListener(CAMERA_EVENT, (event) => {
    if (typeof event.detail === "string" && event.detail.length <= REPORT_LENGTH) {
      chrome.storage.local.set({ camera: event.detail });
    }
  });
  chrome.storage.local.get("settings").then((stored) => send(stored.settings));
})();
