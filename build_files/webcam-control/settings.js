// What can be set, and the check every value and camera report passes; shared by the popup and page.js.
/* exported EvenkeelWebcamControl */
var EvenkeelWebcamControl = (() => {
  "use strict";
  const RESOLUTIONS = ["640x360", "640x480", "848x480", "960x540", "1280x720", "1920x1080", "2560x1440",
    "3840x2160"];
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

  // longest camera report kept; a real one is well under 2,000 characters
  const REPORT_LENGTH = 4000;
  const LABEL_LENGTH = 80;
  const NOTE_LENGTH = 600;
  // the cameras' own values, kept so Reset can put them back: a few cameras, a short text
  const STARTS_LENGTH = 8000;
  const STARTS_CAMERAS = 8;

  function isObject(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
  }

  // the camera's value at a percent of its range, on its own steps
  function fromPercent(range, percent) {
    const step = range.step > 0 ? range.step : 1;
    const value = range.min + Math.round((range.max - range.min) * percent / 100 / step) * step;
    return Math.min(range.max, Math.max(range.min, value));
  }

  function cleanRange(raw) {
    if (!isObject(raw) || !Number.isFinite(raw.min) || !Number.isFinite(raw.max) || raw.max <= raw.min) return null;
    return { min: raw.min, max: raw.max, step: Number.isFinite(raw.step) && raw.step > 0 ? raw.step : 1 };
  }

  // What a meeting page said the camera can do; the page could make it up, so it only decides what the popup shows.
  function parseReport(text) {
    if (typeof text !== "string" || text.length > REPORT_LENGTH) return null;
    try {
      return JSON.parse(text);
    } catch {
      return null;
    }
  }

  function cleanCamera(text) {
    const raw = parseReport(text);
    const caps = isObject(raw) && isObject(raw.capabilities) ? raw.capabilities : null;
    if (!caps) return null;
    const camera = { name: typeof raw.name === "string" ? raw.name.slice(0, LABEL_LENGTH) : "", ranges: {}, modes: {} };
    for (const name of ["width", "height", "frameRate", ...CONTROLS]) {
      const range = cleanRange(caps[name]);
      if (range) camera.ranges[name] = range;
    }
    for (const [mode, allowed] of Object.entries(MODES)) {
      if (Array.isArray(caps[mode])) camera.modes[mode] = allowed.filter((value) => caps[mode].includes(value));
    }
    return camera;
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

  // the note's text in the browser's language, from bridge.js; anything else means no note
  function cleanWords(raw) {
    const words = {};
    for (const key of ["camera", "move"]) {
      const text = isObject(raw) ? raw[key] : undefined;
      words[key] = typeof text === "string" && text.length <= NOTE_LENGTH ? text : "";
    }
    return words;
  }

  // One camera's own values as page.js read them before changing anything: known settings, plain values only.
  function cleanStart(raw) {
    const start = {};
    const given = isObject(raw) ? raw : {};
    for (const name of CONTROLS) {
      if (Object.hasOwn(given, name) && Number.isFinite(given[name])) start[name] = given[name];
    }
    for (const [mode, allowed] of Object.entries(MODES)) {
      if (Object.hasOwn(given, mode) && allowed.includes(given[mode])) start[mode] = given[mode];
    }
    return start;
  }

  // Every camera's own values, by camera name, as bridge.js keeps them; anything else counts as none kept.
  function cleanStarts(text) {
    const starts = Object.create(null);
    let raw;
    try {
      raw = typeof text === "string" && text.length <= STARTS_LENGTH ? JSON.parse(text) : null;
    } catch {
      raw = null;
    }
    for (const [camera, values] of Object.entries(isObject(raw) ? raw : {}).slice(0, STARTS_CAMERAS)) {
      if (camera.length <= LABEL_LENGTH) starts[camera] = cleanStart(values);
    }
    return starts;
  }

  function activeProfile(raw) {
    const settings = cleanSettings(raw);
    return settings.profiles[settings.active];
  }

  return Object.freeze({ RESOLUTIONS, FRAME_RATES, CONTROLS, MODES, NEEDS_MANUAL, MOVES, FIRST, NAME_LENGTH,
    EVENT: "evenkeel-webcam-control", CAMERA_EVENT: "evenkeel-webcam-control-camera",
    START_EVENT: "evenkeel-webcam-control-start", clean, cleanSettings, activeProfile, fromPercent, cleanCamera,
    cleanWords, cleanStart, cleanStarts });
})();
