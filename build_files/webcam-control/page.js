// Runs inside meeting pages: gives each camera the page turns on the chosen resolution, frame rate and settings.
(() => {
  "use strict";
  const shared = EvenkeelWebcamControl;
  const note = EvenkeelWebcamControlNote;
  // the shared method, not navigator's copy: meeting sites wrap or call it in their own ways, and every way ends here
  const devices = globalThis.MediaDevices && globalThis.MediaDevices.prototype;
  // how long the first camera waits for the profile, which comes from the extension's storage
  const WAIT_MS = 1500;
  const STEP_MS = 2000;
  if (!devices || typeof devices.getUserMedia !== "function") return;
  const original = devices.getUserMedia;
  const live = new Set();
  // the size and frame rate each page asked for itself, and the cameras the profile's size was given to
  const own = new WeakMap();
  const sized = new WeakSet();
  const SIZE_KEYS = ["width", "height", "frameRate", "aspectRatio", "resizeMode"];
  const BROWSER_SIZE = { width: { ideal: 640 }, height: { ideal: 480 } };
  let profile = shared.clean({});
  // each camera's own values, read before this extension changed anything: what Reset puts back
  let starts = shared.cleanStarts("");
  let words = shared.cleanWords(null);
  let arrived;
  const first = new Promise((resolve) => { arrived = resolve; });

  function asked(constraints) {
    if (!constraints || !constraints.video) return constraints;
    const video = constraints.video === true ? {} : { ...constraints.video };
    if (profile.resolution) {
      const [width, height] = profile.resolution.split("x").map(Number);
      video.width = { ideal: width };
      video.height = { ideal: height };
    }
    if (profile.frameRate) video.frameRate = { ideal: profile.frameRate };
    for (const move of shared.MOVES) {
      if (move in profile.controls) video[move] = true;
    }
    return { ...constraints, video };
  }

  // the size the page asked for; none asked: the browser's own 640 by 480, which it won't go back to by itself
  function pageSize(constraints) {
    const video = constraints && typeof constraints.video === "object" ? constraints.video : {};
    const asked = Object.fromEntries(SIZE_KEYS.filter((key) => key in video).map((key) => [key, video[key]]));
    return "width" in asked || "height" in asked ? asked : { ...BROWSER_SIZE, ...asked };
  }

  // what the page asked for, with the profile's size and frame rate over it; left out, the page's or the camera's own
  function sizeAndRate(track) {
    const wanted = { ...(own.get(track) || {}) };
    if (profile.resolution) {
      const [width, height] = profile.resolution.split("x").map(Number);
      wanted.width = { ideal: width };
      wanted.height = { ideal: height };
    }
    if (profile.frameRate) wanted.frameRate = { ideal: profile.frameRate };
    return wanted;
  }

  // One set per setting, so a set the camera won't take can be tried on its own and skipped.
  function modeSets(capabilities) {
    // a chosen manual value (exposure time, say) wins over the automatic setting it would clash with
    const forced = new Set(Object.keys(profile.controls).map((name) => shared.NEEDS_MANUAL[name]));
    return Object.entries(profile.modes)
      .filter(([mode, value]) => !forced.has(mode) && (capabilities[mode] || []).includes(value))
      .map(([mode, value]) => ({ [mode]: value }));
  }

  function controlSets(capabilities) {
    const sets = [];
    for (const [name, percent] of Object.entries(profile.controls)) {
      const range = capabilities[name];
      if (!range || typeof range.min !== "number") continue;
      const set = { [name]: shared.fromPercent(range, percent) };
      const mode = shared.NEEDS_MANUAL[name];
      if (mode && (capabilities[mode] || []).includes("manual")) set[mode] = "manual";
      sets.push(set);
    }
    return sets;
  }

  // the camera's own automatic setting that a manual value needs, as it will be after this change
  function modeAfter(mode, start, now) {
    if (profile.modes[mode]) return profile.modes[mode];
    if (Object.keys(profile.controls).some((name) => shared.NEEDS_MANUAL[name] === mode)) return "manual";
    return start[mode] || now[mode];
  }

  // Reset: automatic settings no longer chosen go back to the camera's own, where they differ now.
  function restoreModes(capabilities, start, now) {
    return Object.keys(shared.MODES)
      .filter((mode) => !(mode in profile.modes) && start[mode] && start[mode] !== now[mode])
      .filter((mode) => modeAfter(mode, start, now) === start[mode] && (capabilities[mode] || []).includes(start[mode]))
      .map((mode) => ({ [mode]: start[mode] }));
  }

  // Reset: values no longer chosen go back to the camera's own, inside its range; ones it sets itself are left to it.
  function restoreControls(capabilities, start, now) {
    return shared.CONTROLS
      .filter((name) => !(name in profile.controls) && name in start && start[name] !== now[name])
      .filter((name) => capabilities[name] && typeof capabilities[name].min === "number")
      .filter((name) => !shared.NEEDS_MANUAL[name] || modeAfter(shared.NEEDS_MANUAL[name], start, now) === "manual")
      .map((name) => ({ [name]: Math.min(capabilities[name].max, Math.max(capabilities[name].min, start[name])) }));
  }

  // one change at a time for each camera, each with the profile as it is when its turn comes
  const queues = new WeakMap();
  const turns = new WeakMap();
  function apply(track) {
    // a camera that never answers holds the next change back only this long; its late step then stops
    const step = () => {
      const turn = (turns.get(track) || 0) + 1;
      turns.set(track, turn);
      return Promise.race([applyNow(track, turn), new Promise((resolve) => setTimeout(resolve, STEP_MS))]);
    };
    const next = (queues.get(track) || Promise.resolve()).then(step).catch((error) => {
      console.warn("Webcam Control: a change didn't reach the camera", error);
    });
    queues.set(track, next);
    return next;
  }

  async function applyNow(track, turn) {
    if (track.readyState !== "live") return;
    const current = () => turns.get(track) === turn;
    const capabilities = typeof track.getCapabilities === "function" ? track.getCapabilities() : {};
    const start = starts[track.label] || {};
    const now = track.getSettings();
    const putBack = [...restoreModes(capabilities, start, now), ...restoreControls(capabilities, start, now)];
    const chosenSize = Boolean(profile.resolution || profile.frameRate);
    // Chromium skips the size and frame rate when they come with a camera setting, so they go on their own
    if (chosenSize || sized.has(track)) await tryApply(track, sizeAndRate(track));
    if (!current()) return;
    if (chosenSize) sized.add(track); else sized.delete(track);
    await applyChosen(track, [...modeSets(capabilities), ...controlSets(capabilities)], current);
    await applyEach(track, putBack, current);
  }

  // what's chosen goes as one; if the camera turns that down, each setting goes alone so one can't stop the rest
  async function applyChosen(track, chosen, current) {
    if (!chosen.length || await tryApply(track, { advanced: chosen }) || chosen.length === 1) return;
    await applyEach(track, chosen, current);
  }

  // one request per set, stopping if a newer change has started
  async function applyEach(track, sets, current) {
    for (const set of sets) if (current()) await tryApply(track, { advanced: [set] });
  }

  async function tryApply(track, constraints) {
    try {
      await track.applyConstraints(constraints);
      return true;
    } catch (error) {
      console.warn("Webcam Control: the camera turned down a setting", error);
      return false;
    }
  }

  // tells the popup what this camera can do, so it shows only those settings; the page sees the same numbers
  function report(track) {
    const capabilities = typeof track.getCapabilities === "function" ? track.getCapabilities() : {};
    const detail = JSON.stringify({ name: track.label, capabilities });
    document.dispatchEvent(new CustomEvent(shared.CAMERA_EVENT, { detail }));
  }

  // The camera's values when it's turned on, before this extension changes anything: kept the first time from then on.
  function remember(track) {
    const kept = { ...(starts[track.label] || {}) };
    for (const [name, value] of Object.entries(shared.cleanStart(track.getSettings()))) {
      if (!(name in kept)) kept[name] = value;
    }
    starts[track.label] = kept;
    const detail = JSON.stringify({ name: track.label, start: kept });
    document.dispatchEvent(new CustomEvent(shared.START_EVENT, { detail }));
  }

  function watch(track) {
    live.add(track);
    track.addEventListener("ended", () => live.delete(track));
  }

  // a page can send anything on this event, so text that isn't JSON is ignored like any other bad value
  function parsed(text) {
    try {
      return JSON.parse(text);
    } catch {
      return null;
    }
  }

  document.addEventListener(shared.EVENT, (event) => {
    if (typeof event.detail !== "string") return;
    const message = parsed(event.detail);
    profile = shared.clean(message && message.profile);
    words = shared.cleanWords(message && message.words);
    // kept values from storage join the ones this page read itself; after Forget, only storage's count
    const stored = shared.cleanStarts(message && message.starts);
    if (message && message.forget === true) starts = stored;
    for (const [name, start] of Object.entries(stored)) starts[name] = { ...start, ...(starts[name] || {}) };
    arrived();
    for (const track of live) apply(track);
  });

  devices.getUserMedia = async function getUserMedia(constraints) {
    await Promise.race([first, new Promise((resolve) => setTimeout(resolve, WAIT_MS))]);
    const wanted = asked(constraints);
    const moves = Boolean(wanted && wanted.video) && shared.MOVES.some((m) => wanted.video[m]);
    const hide = wanted && wanted.video ? await note.whileAsking(moves, words) : () => {};
    let stream;
    try {
      stream = await original.call(this, wanted);
    } finally {
      hide();
    }
    for (const track of stream.getVideoTracks()) {
      watch(track);
      own.set(track, pageSize(constraints));
      if (profile.resolution || profile.frameRate) sized.add(track);
      remember(track);
      await apply(track);
      report(track);
    }
    return stream;
  };
})();
