// Webcam Control's scripts, run against stand-ins for the browser, plus checks on what the extension may reach.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const FOLDER = path.join(__dirname, "..", "build_files", "webcam-control");
const MANIFEST = JSON.parse(fs.readFileSync(path.join(FOLDER, "manifest.json"), "utf8"));

function load(context, ...files) {
  vm.createContext(context);
  for (const file of files) {
    vm.runInContext(fs.readFileSync(path.join(FOLDER, file), "utf8"), context, { filename: file });
  }
  return context;
}

function shared() {
  return load({}, "settings.js").EvenkeelWebcamControl;
}

function camera(capabilities = {}, settings = { width: 640, height: 480, frameRate: 30 }) {
  const track = new EventTarget();
  Object.assign(track, { readyState: "live", applied: [], label: "Test Cam", getCapabilities: () => capabilities,
    getSettings: () => settings, applyConstraints: async (c) => { track.applied.push(c); } });
  return track;
}

// enough of a page's document for note.js: what it adds, with the text it shows and whether it was taken away
function pageDocument() {
  const document = new EventTarget();
  document.notes = [];
  document.createElement = () => {
    const node = { style: {}, removed: false, setAttribute: () => {}, remove: () => { node.removed = true; } };
    node.attachShadow = () => ({ append: (box) => { node.text = box.textContent; } });
    return node;
  };
  document.body = { append: (node) => document.notes.push(node) };
  return document;
}

// a meeting page: page.js loaded over a stand-in camera, and a way to send it a profile the way bridge.js does
function meetingPage(track = camera(), permission = () => "granted") {
  const asked = [];
  const warnings = [];
  const document = pageDocument();
  const permissions = { query: async (descriptor) => ({ state: permission(descriptor) }) };
  class MediaDevices {
    async getUserMedia(c) {
      asked.push(c);
      return { getVideoTracks: () => [track] };
    }
  }
  const mediaDevices = new MediaDevices();
  const page = load({ MediaDevices, navigator: { mediaDevices, permissions }, document, CustomEvent, setTimeout,
    Promise, JSON, console: { warn: (...w) => warnings.push(w) } }, "settings.js", "note.js", "page.js");
  const sendRaw = (detail) => document.dispatchEvent(new CustomEvent(page.EvenkeelWebcamControl.EVENT, { detail }));
  const send = (profile, words = WORDS) => sendRaw(JSON.stringify({ profile, words }));
  return { asked, warnings, track, send, sendRaw, document, page, open: (c) => mediaDevices.getUserMedia(c),
    openLikeJitsi: (c) => MediaDevices.prototype.getUserMedia.call(mediaDevices, c) };
}

const WORDS = { camera: "Allow, for your settings", move: "Allow, also to move it" };

const PROFILE = { resolution: "1920x1080", frameRate: 60, modes: { exposureMode: "continuous" },
  controls: { brightness: 75, colorTemperature: 50, zoom: 100 } };

test("only known settings with allowed values survive the check", () => {
  const { clean } = shared();
  assert.deepEqual(JSON.parse(JSON.stringify(clean({ resolution: "1920x1080", frameRate: 30,
    controls: { brightness: 40, contrast: 101, zoom: "50", evil: 1 }, modes: { focusMode: "manual", x: "y" },
    extra: "dropped" }))), { controls: { brightness: 40 }, modes: { focusMode: "manual" }, resolution: "1920x1080",
    frameRate: 30 });
  for (const junk of [null, "text", 5, [], { resolution: "9x9", frameRate: 31, controls: [], modes: "manual" }]) {
    assert.deepEqual(JSON.parse(JSON.stringify(clean(junk))), { controls: {}, modes: {} });
  }
});

test("settings always have a profile to use, and the chosen one when it exists", () => {
  const { cleanSettings, activeProfile, FIRST } = shared();
  assert.deepEqual(Object.keys(cleanSettings(null).profiles), [FIRST]);
  const settings = cleanSettings({ active: "Evening", profiles: { Day: {}, Evening: { frameRate: 24 }, " ": {},
    ["x".repeat(41)]: {} } });
  assert.deepEqual(Object.keys(settings.profiles), ["Day", "Evening"]);
  assert.equal(activeProfile(settings).frameRate, 24);
  assert.equal(cleanSettings({ active: "__proto__", profiles: { Day: {} } }).active, "Day");
  const odd = cleanSettings(JSON.parse('{"active": "__proto__", "profiles": {"__proto__": {"frameRate": 15}}}'));
  assert.equal(odd.active, "__proto__");
  assert.equal(activeProfile(odd).frameRate, 15);
  assert.deepEqual(JSON.parse(JSON.stringify(odd)).profiles.__proto__.frameRate, 15);
});

test("the camera the page asks for gets the profile's size, frame rate and moves, keeping the page's own", async () => {
  const page = meetingPage();
  page.send(PROFILE);
  await page.open({ audio: true, video: { deviceId: "cam" } });
  await page.open({ video: true });
  assert.deepEqual(JSON.parse(JSON.stringify(page.asked)), [
    { audio: true, video: { deviceId: "cam", width: { ideal: 1920 }, height: { ideal: 1080 },
      frameRate: { ideal: 60 }, zoom: true } },
    { video: { width: { ideal: 1920 }, height: { ideal: 1080 }, frameRate: { ideal: 60 }, zoom: true } }]);
});

test("a site that calls the browser's shared camera method, as Jitsi does, still gets the profile", async () => {
  const page = meetingPage();
  page.send({ frameRate: 15 });
  await page.openLikeJitsi({ video: true });
  assert.deepEqual(JSON.parse(JSON.stringify(page.asked[0].video.frameRate)), { ideal: 15 });
});

test("a page asking only for the microphone is left alone", async () => {
  const page = meetingPage();
  page.send({});
  const constraints = { audio: true };
  await page.open(constraints);
  assert.equal(page.asked[0], constraints);
});

test("each setting the camera has is applied on its own, as a percent of the camera's range", async () => {
  const page = meetingPage(camera({ exposureMode: ["continuous", "manual"], whiteBalanceMode: ["manual"],
    brightness: { min: -64, max: 64, step: 1 }, colorTemperature: { min: 2800, max: 6500, step: 10 } }));
  page.send(PROFILE);
  await page.open({ video: true });
  // size and rate on their own: Chromium skips them when they come with a camera setting
  assert.deepEqual(JSON.parse(JSON.stringify(page.track.applied)), [
    { width: { ideal: 1920 }, height: { ideal: 1080 }, frameRate: { ideal: 60 } },
    { advanced: [{ exposureMode: "continuous" }, { brightness: 32 }, { colorTemperature: 4650,
      whiteBalanceMode: "manual" }] }]);
});

test("a chosen exposure time wins over automatic exposure instead of clashing with it", async () => {
  const range = { min: 0, max: 100, step: 1 };
  const page = meetingPage(camera({ exposureMode: ["continuous", "manual"], exposureTime: range }));
  page.send({ modes: { exposureMode: "continuous" }, controls: { exposureTime: 20 } });
  await page.open({ video: true });
  assert.deepEqual(JSON.parse(JSON.stringify(page.track.applied)), [{ advanced: [{ exposureTime: 20,
    exposureMode: "manual" }] }]);
});

test("with nothing chosen the camera is left exactly as the page set it", async () => {
  const page = meetingPage(camera({ brightness: { min: 0, max: 10, step: 1 } }));
  page.send({});
  await page.open({ video: true });
  assert.deepEqual(page.track.applied, []);
});

test("a changed profile reaches a camera that's on, and not one that has ended", async () => {
  const page = meetingPage(camera({ brightness: { min: 0, max: 10, step: 1 } }));
  page.send({});
  await page.open({ video: true });
  page.send({ controls: { brightness: 30 } });
  await new Promise(setImmediate);
  assert.deepEqual(JSON.parse(JSON.stringify(page.track.applied.at(-1).advanced)), [{ brightness: 3 }]);
  page.track.dispatchEvent(new Event("ended"));
  page.send({ controls: { brightness: 90 } });
  await new Promise(setImmediate);
  assert.equal(page.track.applied.length, 1);
});

test("the first camera waits for the profile, then gets it", async () => {
  const page = meetingPage();
  const opened = page.open({ video: true });
  page.send({ frameRate: 15 });
  await opened;
  assert.deepEqual(JSON.parse(JSON.stringify(page.asked[0].video.frameRate)), { ideal: 15 });
  // a camera with only 30 gets to 15 by the browser dropping frames, which forcing the camera's own mode would stop
  assert.equal(page.asked[0].video.resizeMode, undefined);
});

test("anything else a page sends on the event counts as no settings", async () => {
  const page = meetingPage();
  page.send(PROFILE);
  const madeUp = JSON.stringify({ profile: { resolution: "1x1", controls: { pan: -5 } }, words: { camera: 5 } });
  for (const junk of [{ not: "text" }, "not json", madeUp]) {
    page.sendRaw(junk);
  }
  await page.open({ video: true });
  assert.deepEqual(JSON.parse(JSON.stringify(page.asked[0])), { video: {} });
});

test("a setting the camera turns down is reported, and the meeting still gets its camera", async () => {
  const track = camera({ brightness: { min: 0, max: 10, step: 1 } });
  track.applyConstraints = async () => { throw new Error("no"); };
  const page = meetingPage(track);
  page.send({ controls: { brightness: 50 } });
  const stream = await page.open({ video: true });
  assert.equal(stream.getVideoTracks()[0], track);
  assert.equal(page.warnings.length, 1);
});

test("a page without a camera interface loads without errors", () => {
  assert.doesNotThrow(() => load({ navigator: {}, document: new EventTarget() }, "settings.js", "note.js", "page.js"));
});

test("while the browser asks for the camera, a note says why to allow it, and goes once it's answered", async () => {
  const page = meetingPage(camera(), (d) => (d.panTiltZoom ? "granted" : "prompt"));
  page.send({});
  await page.open({ video: true });
  const [note] = page.document.notes;
  assert.equal(note.text, WORDS.camera);
  assert.equal(note.removed, true);
});

test("a profile that moves the camera gets the note about moving it when the browser will ask that", async () => {
  const page = meetingPage(camera(), () => "prompt");
  page.send({ controls: { zoom: 40 } });
  await page.open({ video: true });
  assert.equal(page.document.notes[0].text, WORDS.move);
});

test("no note when the browser won't ask, or can't say whether it will", async () => {
  const granted = meetingPage();
  granted.send({});
  await granted.open({ video: true });
  const unknown = meetingPage(camera(), () => { throw new Error("unsupported"); });
  unknown.send({});
  await unknown.open({ video: true });
  assert.deepEqual([granted.document.notes.length, unknown.document.notes.length], [0, 0]);
});

test("the note still goes when the camera is refused, and the refusal reaches the page", async () => {
  const document = pageDocument();
  class MediaDevices {
    async getUserMedia() { throw new Error("NotAllowedError"); }
  }
  const permissions = { query: async () => ({ state: "prompt" }) };
  load({ MediaDevices, navigator: { permissions }, document, CustomEvent, setTimeout, Promise, JSON },
    "settings.js", "note.js", "page.js");
  document.dispatchEvent(new CustomEvent("evenkeel-webcam-control", { detail: JSON.stringify({ words: WORDS }) }));
  await assert.rejects(new MediaDevices().getUserMedia({ video: true }), /NotAllowedError/);
  assert.equal(document.notes[0].removed, true);
});

test("once the camera is on, the page tells the extension what it can do", async () => {
  const caps = { brightness: { min: -64, max: 64, step: 1 } };
  const page = meetingPage(camera(caps));
  const reports = [];
  page.document.addEventListener("evenkeel-webcam-control-camera", (event) => reports.push(JSON.parse(event.detail)));
  page.send({});
  await page.open({ video: true });
  assert.deepEqual(reports, [{ name: "Test Cam", capabilities: caps }]);
});

test("bridge.js sends the active profile when the page loads and whenever it changes", async () => {
  const sent = [];
  const listeners = [];
  const document = new EventTarget();
  document.addEventListener("evenkeel-webcam-control", (event) => sent.push(JSON.parse(event.detail)));
  const i18n = { getMessage: (key) => `text of ${key}` };
  const storage = { local: { get: async () => ({ settings: { active: "A", profiles: { A: { frameRate: 30 } } } }) },
    onChanged: { addListener: (listener) => listeners.push(listener) } };
  load({ chrome: { storage, i18n }, document, CustomEvent, JSON }, "bridge.js");
  await new Promise(setImmediate);
  listeners[0]({ settings: { newValue: { active: "A", profiles: { A: { frameRate: 60 } } } } }, "local");
  listeners[0]({ settings: { newValue: { profiles: { A: { frameRate: 15 } } } } }, "sync");
  listeners[0]({ other: {} }, "local");
  listeners[0]({ settings: { newValue: { active: "__proto__", profiles: {} } } }, "local");
  listeners[0]({ settings: { newValue: null } }, "local");
  assert.deepEqual(sent.map((message) => message.profile), [{ frameRate: 30 }, { frameRate: 60 }, {}, {}]);
  assert.deepEqual(sent[0].words, { camera: "text of noteCamera", move: "text of noteMove" });
});

test("bridge.js keeps the page's camera report as text, and only one of a sensible size", () => {
  const kept = [];
  const document = new EventTarget();
  const storage = { local: { get: async () => ({}), set: (item) => kept.push(item.camera) },
    onChanged: { addListener: () => {} } };
  load({ chrome: { storage, i18n: { getMessage: () => "" } }, document, CustomEvent, JSON }, "bridge.js");
  const report = (detail) => document.dispatchEvent(new CustomEvent("evenkeel-webcam-control-camera", { detail }));
  report('{"name":"Cam","capabilities":{}}');
  report({ capabilities: {} });
  report("x".repeat(4001));
  assert.deepEqual(kept, ['{"name":"Cam","capabilities":{}}']);
});

// a camera that takes what it's given, the way a real one does, so the page reads back its new values
function settable(capabilities, settings) {
  const track = camera(capabilities, settings);
  track.applyConstraints = async (c) => {
    track.applied.push(c);
    for (const set of c.advanced || []) Object.assign(settings, set);
  };
  return track;
}

const LIGHT = { brightness: { min: -64, max: 64, step: 1 }, colorTemperature: { min: 2800, max: 6500, step: 10 },
  whiteBalanceMode: ["continuous", "manual"] };

test("only known settings and plain values are kept as a camera's own, for a few cameras", () => {
  const { cleanStarts } = shared();
  const kept = cleanStarts(JSON.stringify({ Cam: { brightness: 3, whiteBalanceMode: "continuous", zoom: "9",
    focusMode: "sideways", evil: 1 }, ["x".repeat(81)]: { brightness: 1 } }));
  assert.deepEqual(JSON.parse(JSON.stringify(kept)), { Cam: { brightness: 3, whiteBalanceMode: "continuous" } });
  const many = Object.fromEntries([...Array(10).keys()].map((n) => [`Cam ${n}`, { brightness: n }]));
  assert.equal(Object.keys(cleanStarts(JSON.stringify(many))).length, 8);
  for (const junk of [undefined, "", "not json", "[1]", "x".repeat(8001)]) {
    assert.deepEqual(Object.keys(cleanStarts(junk)), []);
  }
});

test("the first time, the page tells the extension the camera's values from before it changed any", async () => {
  const page = meetingPage(settable(LIGHT, { width: 640, height: 480, frameRate: 30, brightness: 0,
    colorTemperature: 4000, whiteBalanceMode: "continuous" }));
  const kept = [];
  page.document.addEventListener("evenkeel-webcam-control-start", (event) => kept.push(JSON.parse(event.detail)));
  page.send({ controls: { brightness: 75 } });
  await page.open({ video: true });
  assert.deepEqual(kept, [{ name: "Test Cam", start: { brightness: 0, colorTemperature: 4000,
    whiteBalanceMode: "continuous" } }]);
});

test("Reset puts a setting back to the camera's own value, right away", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, brightness: 0 };
  const page = meetingPage(settable(LIGHT, settings));
  page.send({ controls: { brightness: 100 } });
  await page.open({ video: true });
  assert.equal(settings.brightness, 64);
  page.send({});
  await new Promise(setImmediate);
  assert.equal(settings.brightness, 0);
  page.send({});      // already back: nothing more is sent
  await new Promise(setImmediate);
  assert.equal(page.track.applied.length, 2);
});

test("Reset uses the values kept from before, not the ones a camera still has from last time", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, brightness: 64 };
  const page = meetingPage(settable(LIGHT, settings));
  const starts = JSON.stringify({ "Test Cam": { brightness: -10 } });
  page.sendRaw(JSON.stringify({ profile: { controls: { brightness: 100 } }, words: WORDS, starts }));
  await page.open({ video: true });
  page.sendRaw(JSON.stringify({ profile: {}, words: WORDS, starts }));
  await new Promise(setImmediate);
  assert.equal(settings.brightness, -10);
});

test("a kept value outside what the camera can do is brought inside its range", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, brightness: 10 };
  const page = meetingPage(settable(LIGHT, settings));
  const starts = JSON.stringify({ "Test Cam": { brightness: 999 } });
  page.sendRaw(JSON.stringify({ profile: {}, words: WORDS, starts }));
  await page.open({ video: true });
  assert.equal(settings.brightness, 64);
});

test("Reset of a color temperature hands white balance back to the camera instead of a fixed value", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, colorTemperature: 4000, whiteBalanceMode: "continuous" };
  const page = meetingPage(settable(LIGHT, settings));
  page.send({ controls: { colorTemperature: 100 } });
  await page.open({ video: true });
  assert.deepEqual([settings.colorTemperature, settings.whiteBalanceMode], [6500, "manual"]);
  page.send({});
  await new Promise(setImmediate);
  assert.equal(settings.whiteBalanceMode, "continuous");
  assert.deepEqual(JSON.parse(JSON.stringify(page.track.applied.at(-1))), { advanced: [{ whiteBalanceMode:
    "continuous" }] });
});

test("Camera's own size and Camera decides give the camera back to what the page asked for", async () => {
  const page = meetingPage();
  page.send({ resolution: "1920x1080", frameRate: 15 });
  await page.open({ video: { deviceId: "cam", width: { ideal: 1280 } } });
  page.send({ resolution: "1920x1080" });
  await new Promise(setImmediate);
  page.send({});
  await new Promise(setImmediate);
  page.send({});
  await new Promise(setImmediate);
  assert.deepEqual(JSON.parse(JSON.stringify(page.track.applied)), [
    { width: { ideal: 1920 }, height: { ideal: 1080 }, frameRate: { ideal: 15 } },
    { width: { ideal: 1920 }, height: { ideal: 1080 } },
    { width: { ideal: 1280 } }]);
});

test("a page that asked for no size gets the browser's own 640 by 480 back, not the last size", async () => {
  const page = meetingPage();
  page.send({ resolution: "1920x1080" });
  await page.open({ video: true });
  page.send({});
  await new Promise(setImmediate);
  assert.deepEqual(JSON.parse(JSON.stringify(page.track.applied.at(-1))), { width: { ideal: 640 },
    height: { ideal: 480 } });
});

// storage that keeps what it's given, as chrome.storage does, and the bridge.js loaded over it
function bridgeOver(stored) {
  const sent = [];
  const listeners = [];
  const document = new EventTarget();
  document.addEventListener("evenkeel-webcam-control", (event) => sent.push(JSON.parse(event.detail)));
  const local = { get: async (keys) => Object.fromEntries([keys].flat().filter((k) => k in stored)
    .map((k) => [k, stored[k]])), set: async (item) => Object.assign(stored, item) };
  const storage = { local, onChanged: { addListener: (listener) => listeners.push(listener) } };
  load({ chrome: { storage, i18n: { getMessage: () => "" } }, document, CustomEvent, JSON }, "bridge.js");
  const tell = (detail) => document.dispatchEvent(new CustomEvent("evenkeel-webcam-control-start", { detail }));
  return { sent, listeners, tell, stored };
}

const settled = () => new Promise((resolve) => setTimeout(resolve, 10));

test("bridge.js keeps each camera's own values the first time, never changes them, for a few cameras", async () => {
  const { tell, stored } = bridgeOver({});
  tell(JSON.stringify({ name: "Cam", start: { brightness: 1, odd: { x: 1 } } }));
  tell(JSON.stringify({ name: "Cam", start: { brightness: 9, contrast: 2 } }));
  for (const junk of [{ not: "text" }, "not json", JSON.stringify({ name: 5 }), "x".repeat(8001)]) tell(junk);
  await settled();
  assert.deepEqual(JSON.parse(stored.starts), { Cam: { brightness: 1, contrast: 2 } });
  for (let n = 0; n < 9; n++) tell(JSON.stringify({ name: `Other ${n}`, start: { brightness: n } }));
  await settled();
  assert.equal(Object.keys(JSON.parse(stored.starts)).length, 8);
});

test("bridge.js adds to what storage holds, so a camera another tab kept isn't lost", async () => {
  const { tell, stored } = bridgeOver({ starts: '{"Old":{"brightness":3}}' });
  tell(JSON.stringify({ name: "New", start: { contrast: 4 } }));      // before the first read has come back
  await settled();
  assert.deepEqual(JSON.parse(stored.starts), { Old: { brightness: 3 }, New: { contrast: 4 } });
});

test("bridge.js sends the kept values with the profile, and tells page.js when they were forgotten", async () => {
  const { sent, listeners } = bridgeOver({ starts: '{"Cam":{}}' });
  await settled();
  listeners[0]({ starts: { newValue: '{"Cam":{"brightness":4}}' } }, "local");
  listeners[0]({ settings: { newValue: {} } }, "local");
  listeners[0]({ starts: {} }, "local");      // Forget
  assert.deepEqual(sent.map((m) => [m.starts, m.forget]), [['{"Cam":{}}', false],
    ['{"Cam":{"brightness":4}}', false], ["", true]]);
});

test("after Forget, the page drops the values it kept and reads the camera again next time", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, brightness: 20 };
  const page = meetingPage(settable(LIGHT, settings));
  const starts = JSON.stringify({ "Test Cam": { brightness: 5 } });
  page.sendRaw(JSON.stringify({ profile: {}, words: WORDS, starts }));
  page.sendRaw(JSON.stringify({ profile: { controls: { brightness: 100 } }, words: WORDS, starts: "", forget: true }));
  await page.open({ video: true });
  page.send({});
  await new Promise(setImmediate);
  assert.equal(settings.brightness, 20);
});

test("changes one after another reach the camera in order, and the last profile wins", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, brightness: 0 };
  const track = settable(LIGHT, settings);
  const take = track.applyConstraints;
  track.applyConstraints = async (c) => {
    await new Promise((resolve) => setTimeout(resolve, 5));
    await take(c);
  };
  const page = meetingPage(track);
  page.send({});
  await page.open({ video: true });
  page.send({ controls: { brightness: 100 } });
  page.send({});      // Reset while the first change is still on its way
  await new Promise((resolve) => setTimeout(resolve, 50));
  assert.equal(settings.brightness, 0);
});

// a camera like a real one: one value it won't take and the browser turns down the whole request
function strict(capabilities, settings, refused) {
  const track = settable(capabilities, settings);
  const take = track.applyConstraints;
  track.applyConstraints = async (c) => {
    if ((c.advanced || []).some((set) => Object.keys(set).some((name) => refused(name, set[name])))) {
      throw new Error("OverconstrainedError");
    }
    await take(c);
  };
  return track;
}

test("a Reset value the camera turns down doesn't stop a slider from working", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, brightness: 0, colorTemperature: 4000,
    whiteBalanceMode: "manual" };
  const page = meetingPage(strict(LIGHT, settings, (name) => name === "whiteBalanceMode"));
  page.send({ controls: { brightness: 50 } });
  await page.open({ video: true });
  settings.whiteBalanceMode = "continuous";
  settings.brightness = 30;
  page.send({ controls: { brightness: 100 } });
  await new Promise((resolve) => setTimeout(resolve, 10));
  assert.equal(settings.brightness, 64);
  assert.equal(page.warnings.length, 1);
});

test("Reset values go back one each, so one turned down doesn't hold back the rest", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, brightness: 0, colorTemperature: 4000,
    whiteBalanceMode: "continuous" };
  const refused = (name, value) => name === "whiteBalanceMode" && value === "continuous";
  const page = meetingPage(strict(LIGHT, settings, refused));
  page.send({ controls: { brightness: 100, colorTemperature: 0 } });
  await page.open({ video: true });
  page.send({});
  await new Promise((resolve) => setTimeout(resolve, 10));
  assert.equal(settings.brightness, 0);
});

test("a camera that never answers holds the next change back only a moment", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, brightness: 0 };
  const track = settable(LIGHT, settings);
  const take = track.applyConstraints;
  let first = true;
  track.applyConstraints = (c) => {
    if (first) { first = false; return new Promise(() => {}); }
    return take(c);
  };
  const page = meetingPage(track);
  page.send({ controls: { brightness: 50 } });
  await page.open({ video: true });      // the meeting still gets its camera
  page.send({ controls: { brightness: 100 } });
  await new Promise((resolve) => setTimeout(resolve, 10));
  assert.equal(settings.brightness, 64);
});

test("a chosen setting the camera turns down doesn't stop the other sliders", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, brightness: 0, colorTemperature: 4000,
    whiteBalanceMode: "manual" };
  const page = meetingPage(strict(LIGHT, settings, (name) => name === "colorTemperature"));
  page.send({ controls: { brightness: 100, colorTemperature: 50 } });
  await page.open({ video: true });
  assert.equal(settings.brightness, 64);
});

test("a change that was too slow stops once a newer one starts, so it can't undo it", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, brightness: 0 };
  const track = settable(LIGHT, settings);
  const take = track.applyConstraints;
  let slow = false;
  track.applyConstraints = async (c) => {
    if (slow && !c.advanced) {
      slow = false;
      await new Promise((resolve) => setTimeout(resolve, 2500));
    }
    await take(c);
  };
  const page = meetingPage(track);
  page.send({});
  await page.open({ video: true });
  slow = true;
  page.send({ resolution: "1280x720", controls: { brightness: 50 } });
  await new Promise((resolve) => setTimeout(resolve, 2100));
  page.send({ resolution: "1280x720", controls: { brightness: 100 } });
  await new Promise((resolve) => setTimeout(resolve, 600));
  assert.equal(settings.brightness, 64);
});

test("after a change goes wrong, the next one still reaches the camera", async () => {
  const settings = { width: 640, height: 480, frameRate: 30, brightness: 0 };
  const track = settable(LIGHT, settings);
  const getCapabilities = track.getCapabilities;
  let broken = true;
  track.getCapabilities = () => {
    if (broken) { broken = false; throw new Error("camera gone for a moment"); }
    return getCapabilities();
  };
  const page = meetingPage(track);
  page.send({ controls: { brightness: 50 } });
  await page.open({ video: true });
  page.send({ controls: { brightness: 100 } });
  await new Promise((resolve) => setTimeout(resolve, 10));
  assert.equal(settings.brightness, 64);
});

test("bridge.js runs on its own, sending on the event page.js listens to", () => {
  // Chrome runs settings.js only in the page's world, so bridge.js must not need it
  const sent = [];
  const document = new EventTarget();
  document.addEventListener(shared().EVENT, () => sent.push(true));
  const storage = { local: { get: () => ({ then: (send) => send({}) }) }, onChanged: { addListener: () => {} } };
  load({ chrome: { storage, i18n: { getMessage: () => "" } }, document, CustomEvent, JSON }, "bridge.js");
  assert.deepEqual(sent, [true]);
});

test("the extension asks only for its own storage, on the meeting sites, with no network for its pages", () => {
  assert.deepEqual(MANIFEST.permissions, ["storage"]);
  for (const key of ["host_permissions", "optional_permissions", "optional_host_permissions", "background",
    "web_accessible_resources", "externally_connectable", "content_scripts_ignored"]) {
    assert.equal(MANIFEST[key], undefined, key);
  }
  assert.match(MANIFEST.content_security_policy.extension_pages, /connect-src 'none'/);
  const [main, own] = MANIFEST.content_scripts;
  assert.deepEqual(main.matches, own.matches);
  assert.ok(main.matches.every((site) => site.startsWith("https://") && site.endsWith("/*")));
  assert.deepEqual([main.world, main.js, own.world, own.js], ["MAIN", ["settings.js", "note.js", "page.js"],
    undefined, ["bridge.js"]]);
});

test("no file in the extension can reach the network or load code", () => {
  const banned = new RegExp(["\\bfetch\\b", "XMLHttpRequest", "WebSocket", "WebTransport", "EventSource", "sendBeacon",
    "RTCPeerConnection", "importScripts", "\\bimport\\s*\\(", "\\beval\\b", "new Function", "<iframe", "<img",
    "https?://"].join("|"));
  const files = fs.readdirSync(FOLDER, { recursive: true }).filter((name) => /\.(js|html|css)$/.test(name));
  assert.ok(files.includes("page.js"));
  for (const file of files) assert.doesNotMatch(fs.readFileSync(path.join(FOLDER, file), "utf8"), banned, file);
});
