// What can be set, and the check every value passes; shared by the popup and page.js.
/* exported EvenkeelWebcamControl */
var EvenkeelWebcamControl = (() => {
  "use strict";
  const RESOLUTIONS = ["640x480", "1280x720", "1920x1080", "2560x1440", "3840x2160"];
  const FRAME_RATES = [15, 24, 30, 60];
  const CONTROLS = ["brightness", "contrast", "saturation", "sharpness", "exposureCompensation", "exposureTime",
    "colorTemperature", "focusDistance", "zoom", "pan", "tilt"];
  const MODES = { exposureMode: ["continuous", "manual"], whiteBalanceMode: ["continuous", "manual"],
    focusMode: ["continuous", "manual"] };
  // these three need the camera's own automatic setting turned off first
  const NEEDS_MANUAL = { exposureTime: "exposureMode", colorTemperature: "whiteBalanceMode",
    focusDistance: "focusMode" };
  const MOVES = ["pan", "tilt", "zoom"];
  const FIRST = "Default";
  const NAME_LENGTH = 40;

  function isObject(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
  }

  function cleanControls(raw) {
    const controls = {};
    for (const name of CONTROLS) {
      const value = isObject(raw) && Object.hasOwn(raw, name) ? raw[name] : undefined;
      if (Number.isFinite(value) && value >= 0 && value <= 100) controls[name] = value;
    }
    return controls;
  }

  function cleanModes(raw) {
    const modes = {};
    for (const [name, allowed] of Object.entries(MODES)) {
      const value = isObject(raw) && Object.hasOwn(raw, name) ? raw[name] : undefined;
      if (allowed.includes(value)) modes[name] = value;
    }
    return modes;
  }

  // Anything not on the lists above is dropped, so a page sending its own event can't pass anything else.
  function clean(raw) {
    const given = isObject(raw) ? raw : {};
    const profile = { controls: cleanControls(given.controls), modes: cleanModes(given.modes) };
    if (RESOLUTIONS.includes(given.resolution)) profile.resolution = given.resolution;
    if (FRAME_RATES.includes(given.frameRate)) profile.frameRate = given.frameRate;
    return profile;
  }

  function cleanSettings(raw) {
    // no prototype, so a profile named "__proto__" is just a name
    const profiles = Object.create(null);
    const given = isObject(raw) && isObject(raw.profiles) ? raw.profiles : {};
    for (const [name, profile] of Object.entries(given)) {
      if (name.trim() && name.length <= NAME_LENGTH) profiles[name] = clean(profile);
    }
    if (!Object.keys(profiles).length) profiles[FIRST] = clean({});
    const active = isObject(raw) && Object.hasOwn(profiles, raw.active) ? raw.active : Object.keys(profiles)[0];
    return { active, profiles };
  }

  function activeProfile(raw) {
    const settings = cleanSettings(raw);
    return settings.profiles[settings.active];
  }

  return Object.freeze({ RESOLUTIONS, FRAME_RATES, CONTROLS, MODES, NEEDS_MANUAL, MOVES, FIRST, NAME_LENGTH,
    EVENT: "evenkeel-webcam-control", clean, cleanSettings, activeProfile });
})();
