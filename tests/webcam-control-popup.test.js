// What Webcam Control's popup shows for a camera, and each change it makes, from view.js and settings.js.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const FOLDER = path.join(__dirname, "..", "build_files", "webcam-control");
const MESSAGES = JSON.parse(fs.readFileSync(path.join(FOLDER, "_locales", "en", "messages.json"), "utf8"));
const context = vm.createContext({});
for (const file of ["settings.js", "view.js"]) {
  vm.runInContext(fs.readFileSync(path.join(FOLDER, file), "utf8"), context, { filename: file });
}
const shared = context.EvenkeelWebcamControl;

// chrome.i18n.getMessage, for English: an unknown key fails the test instead of showing nothing
function say(key, value) {
  assert.ok(MESSAGES[key], `no English text for ${key}`);
  let text = MESSAGES[key].message;
  for (const [name, holder] of Object.entries(MESSAGES[key].placeholders || {})) {
    text = text.replace(`$${name.toUpperCase()}$`, holder.content.replace("$1", value));
  }
  return text;
}
const view = context.WebcamControlView(say);
const plain = (value) => JSON.parse(JSON.stringify(value));

// the laptop camera this was tested on: 1280x720 at most, 30 frames a second, no focus, zoom or moving
const LAPTOP = JSON.stringify({ name: "Integrated Webcam", capabilities: {
  width: { min: 1, max: 1280 }, height: { min: 1, max: 720 }, frameRate: { min: 0, max: 30 },
  brightness: { min: -64, max: 64, step: 1 }, contrast: { min: 0, max: 95, step: 1 },
  saturation: { min: 0, max: 100, step: 1 }, sharpness: { min: 1, max: 7, step: 1 },
  exposureMode: ["manual", "continuous"], exposureTime: { min: 9, max: 625, step: 1 },
  whiteBalanceMode: ["manual", "continuous"], colorTemperature: { min: 2800, max: 6500, step: 1 } } });
const MOVING = JSON.stringify({ name: "PTZ", capabilities: { zoom: { min: 100, max: 500, step: 1 },
  pan: { min: -36000, max: 36000, step: 3600 }, tilt: { min: -36000, max: 36000, step: 3600 } } });

test("a camera report keeps only known settings with real ranges, and anything else is no camera", () => {
  const laptop = shared.cleanCamera(LAPTOP);
  assert.equal(laptop.name, "Integrated Webcam");
  assert.deepEqual(plain(laptop.ranges.sharpness), { min: 1, max: 7, step: 1 });
  assert.deepEqual(plain(laptop.modes.exposureMode), ["continuous", "manual"]);
  const odd = shared.cleanCamera(JSON.stringify({ name: "x".repeat(200), capabilities: {
    brightness: { min: 5, max: 1 }, made: { min: 0, max: 1 }, zoom: { min: 0, max: 4, step: -1 },
    focusMode: ["manual", "lasers"] } }));
  assert.deepEqual(plain(odd), { name: "x".repeat(80), ranges: { zoom: { min: 0, max: 4, step: 1 } },
    modes: { focusMode: ["manual"] } });
  for (const junk of [null, 42, "not json", "{}", JSON.stringify({ capabilities: [] }), "x".repeat(4001)]) {
    assert.equal(shared.cleanCamera(junk), null);
  }
});

test("the popup offers only the sizes and frame rates the camera has, with plain words about speed", () => {
  const laptop = shared.cleanCamera(LAPTOP);
  const profile = shared.clean({ resolution: "1280x720", frameRate: 15 });
  assert.deepEqual(plain(view.sizes(laptop, profile)).map((s) => [s.label, s.on]), [["Camera decides", false],
    ["640 × 360", false], ["640 × 480", false], ["848 × 480", false], ["960 × 540", false], ["1280 × 720", true]]);
  assert.deepEqual(plain(view.rates(laptop, profile)).map((r) => [r.label, r.on]), [["Camera decides", false],
    ["15", true], ["24", false], ["30", false]]);
  assert.match(view.rateNote(laptop), /runs at up to 30; fewer helps on slow internet/);
  const unknown = shared.cleanCamera(JSON.stringify({ capabilities: {} }));
  assert.equal(view.sizes(unknown, profile).length, shared.RESOLUTIONS.length + 1);
  assert.doesNotMatch(view.rateNote(unknown), /runs at/);
});

test("each column shows only the settings this camera has, and says so when it has none", () => {
  const columns = plain(view.columns(shared.cleanCamera(LAPTOP), shared.clean({})));
  assert.deepEqual(columns.map((c) => c.rows.map((r) => r.label)), [["Brightness", "Contrast", "Exposure"],
    ["Color strength", "Sharpness", "White balance"], []]);
  assert.match(columns[2].empty, /can't zoom or move/);
  assert.equal(columns[0].rows[0].value, "Camera's own");
  const moving = plain(view.columns(shared.cleanCamera(MOVING), shared.clean({ controls: { zoom: 50 } })));
  assert.deepEqual(moving[2].rows.map((r) => [r.label, r.value]), [["Zoom", "300"], ["Left and right", "Camera's own"],
    ["Up and down", "Camera's own"]]);
  assert.deepEqual([moving[2].moveNote, moving[0].empty !== ""], [true, true]);
});

test("turning an automatic setting off shows the value it hands over, in the camera's own units", () => {
  const laptop = shared.cleanCamera(LAPTOP);
  const manual = view.change.automatic(shared.clean({}), "whiteBalanceMode", "colorTemperature", false);
  assert.deepEqual(plain(manual.modes), { whiteBalanceMode: "manual" });
  const color = plain(view.columns(laptop, manual))[1].rows;
  assert.deepEqual(color.slice(2).map((r) => [r.kind, r.label, r.value]), [["auto", "White balance", undefined],
    ["slider", "Warmth", "4650 K"]]);
  assert.deepEqual(color[3].ends, ["Warmer", "Cooler"]);
  const back = view.change.automatic(manual, "whiteBalanceMode", "colorTemperature", true);
  assert.deepEqual(plain(back), { controls: {}, modes: { whiteBalanceMode: "continuous" } });
});

test("a camera with only one of automatic or manual shows just the value", () => {
  const camera = shared.cleanCamera(JSON.stringify({ capabilities: { focusMode: ["manual"],
    focusDistance: { min: 0, max: 10, step: 1 } } }));
  assert.deepEqual(plain(view.columns(camera, shared.clean({})))[2].rows.map((r) => r.label), ["Focus distance"]);
});

test("each change keeps the profile to allowed values", () => {
  let profile = shared.clean({});
  profile = view.change.size(profile, "960x540");
  profile = view.change.rate(profile, "24");
  profile = view.change.slide(profile, "brightness", "80");
  profile = view.change.slide(profile, "contrast", "150");
  assert.deepEqual(plain(profile), { controls: { brightness: 80 }, modes: {}, resolution: "960x540", frameRate: 24 });
  profile = view.change.reset(view.change.rate(view.change.size(profile, ""), ""), "brightness");
  assert.deepEqual(plain(profile), { controls: {}, modes: {} });
});

test("every text the extension shows is in the English file, and every English text is used", () => {
  const read = (file) => fs.readFileSync(path.join(FOLDER, file), "utf8");
  const asked = /(?:say|getMessage)\("([A-Za-z]+)"|data-i18n(?:-label)?="([A-Za-z]+)"|__MSG_([A-Za-z]+)__/g;
  const named = ["popup.html", "popup.js", "bridge.js", "view.js", "manifest.json"]
    .flatMap((file) => [...read(file).matchAll(asked)].map((m) => m[1] || m[2] || m[3]));
  // view.js names its texts in its lists of rows and columns, which it hands to say()
  const listed = [...read("view.js").matchAll(/"([a-z][A-Za-z]+)"/g)].map((m) => m[1]);
  for (const key of named) assert.ok(MESSAGES[key], `${key} has no English text`);
  for (const key of Object.keys(MESSAGES)) {
    assert.ok(named.includes(key) || listed.includes(key), `${key} is never shown`);
  }
});

test("each text with a blank to fill has the blank in its words, named the same", () => {
  for (const [key, entry] of Object.entries(MESSAGES)) {
    for (const name of Object.keys(entry.placeholders || {})) {
      assert.ok(entry.message.includes(`$${name.toUpperCase()}$`), `${key} lacks $${name.toUpperCase()}$`);
    }
  }
});
