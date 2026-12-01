// Runs on meeting pages in the extension's own space: hands the active profile to page.js and keeps its camera report.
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

  function send(settings) {
    const detail = JSON.stringify(active(settings));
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
