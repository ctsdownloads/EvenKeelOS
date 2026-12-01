// Runs on meeting pages in the extension's own space: hands the active profile to page.js, and nothing else.
(() => {
  "use strict";
  // page.js listens for this name; Chrome runs settings.js only in the page's world, not here, so it's written out
  const EVENT = "evenkeel-webcam-control";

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
  chrome.storage.local.get("settings").then((stored) => send(stored.settings));
})();
