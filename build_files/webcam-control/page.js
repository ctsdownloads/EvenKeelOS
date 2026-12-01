// Runs inside meeting pages: gives each camera the page turns on the chosen resolution, frame rate and settings.
(() => {
  "use strict";
  const shared = EvenkeelWebcamControl;
  const note = EvenkeelWebcamControlNote;
  // the shared method, not navigator's copy: meeting sites wrap or call it in their own ways, and every way ends here
  const devices = globalThis.MediaDevices && globalThis.MediaDevices.prototype;
  // how long the first camera waits for the profile, which comes from the extension's storage
  const WAIT_MS = 1500;
  if (!devices || typeof devices.getUserMedia !== "function") return;
  const original = devices.getUserMedia;
  const live = new Set();
  let profile = shared.clean({});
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

  function sizeAndRate(now) {
    const [width, height] = profile.resolution ? profile.resolution.split("x").map(Number) : [now.width, now.height];
    const frameRate = profile.frameRate || now.frameRate;
    return { width: { ideal: width }, height: { ideal: height }, frameRate: { ideal: frameRate } };
  }

  // One set per setting: the browser skips a set the camera can't take and still applies the rest.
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

  async function apply(track) {
    if (track.readyState !== "live") return;
    const capabilities = typeof track.getCapabilities === "function" ? track.getCapabilities() : {};
    const advanced = [...modeSets(capabilities), ...controlSets(capabilities)];
    // two calls: Chromium skips the size and frame rate when they come with a camera setting
    try {
      if (profile.resolution || profile.frameRate) await track.applyConstraints(sizeAndRate(track.getSettings()));
      if (advanced.length) await track.applyConstraints({ advanced });
    } catch (error) {
      console.warn("Webcam Control: the camera turned down a setting", error);
    }
  }

  // tells the popup what this camera can do, so it shows only those settings; the page sees the same numbers
  function report(track) {
    const capabilities = typeof track.getCapabilities === "function" ? track.getCapabilities() : {};
    const detail = JSON.stringify({ name: track.label, capabilities });
    document.dispatchEvent(new CustomEvent(shared.CAMERA_EVENT, { detail }));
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
      await apply(track);
      report(track);
    }
    return stream;
  };
})();
