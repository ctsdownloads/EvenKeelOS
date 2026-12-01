// What the popup shows and each change to it; say(key, value) gives the text in the browser's language.
/* exported WebcamControlView */
var WebcamControlView = (say) => {
  "use strict";
  const shared = EvenkeelWebcamControl;
  const MIDDLE = 50;
  // a row is [setting, label] or ["auto", the camera's automatic setting, label, the value it hands over, its label]
  const COLUMNS = [
    { title: "light", empty: "noneOfThese", rows: [["brightness", "brightness"], ["contrast", "contrast"],
      ["auto", "exposureMode", "exposure", "exposureTime", "exposureTime"],
      ["exposureCompensation", "exposureAdjust"]] },
    { title: "color", empty: "noneOfThese", rows: [["saturation", "colorStrength"], ["sharpness", "sharpness"],
      ["auto", "whiteBalanceMode", "whiteBalance", "colorTemperature", "warmth"]] },
    { title: "framing", empty: "cantMove", rows: [["zoom", "zoom"], ["pan", "leftAndRight"], ["tilt", "upAndDown"],
      ["auto", "focusMode", "focus", "focusDistance", "focusDistance"]] },
  ];
  const ENDS = { colorTemperature: ["warmer", "cooler"], zoom: ["wide", "close"], pan: ["left", "right"],
    tilt: ["down", "up"] };
  const UNITS = { colorTemperature: " K" };

  function slider(camera, profile, name, label) {
    const range = camera.ranges[name];
    if (!range) return [];
    const set = name in profile.controls;
    const percent = set ? profile.controls[name] : MIDDLE;
    const value = set ? `${shared.fromPercent(range, percent)}${UNITS[name] || ""}` : say("camerasOwn");
    const ends = ENDS[name] ? ENDS[name].map((end) => say(end)) : null;
    return [{ kind: "slider", name, label: say(label), set, percent, value, ends }];
  }

  // the switch shows only when the camera can do both; the value it hands over shows only when it's off
  function automatic(camera, profile, [, mode, label, control, controlLabel]) {
    const choices = camera.modes[mode] || [];
    const handOver = () => slider(camera, profile, control, controlLabel);
    if (!choices.includes("manual") || !choices.includes("continuous")) return handOver();
    const auto = profile.modes[mode] !== "manual" && !(control in profile.controls);
    return [{ kind: "auto", mode, control, label: say(label), auto }, ...(auto ? [] : handOver())];
  }

  function columns(camera, profile) {
    return COLUMNS.map(({ title, empty, rows }) => {
      const shown = rows.flatMap((row) => (row[0] === "auto" ? automatic(camera, profile, row)
        : slider(camera, profile, row[0], row[1])));
      const moves = shown.some((row) => shared.MOVES.includes(row.name));
      return { title: say(title), rows: shown, empty: shown.length ? "" : say(empty), moveNote: moves };
    });
  }

  function sizes(camera, profile) {
    const width = camera.ranges.width ? camera.ranges.width.max : Infinity;
    const height = camera.ranges.height ? camera.ranges.height.max : Infinity;
    const fits = shared.RESOLUTIONS.filter((size) => {
      const [w, h] = size.split("x").map(Number);
      return w <= width && h <= height;
    });
    return [["", say("cameraDecides")], ...fits.map((size) => [size, size.replace("x", " × ")])]
      .map(([value, label]) => ({ value, label, on: (profile.resolution || "") === value }));
  }

  function rates(camera, profile) {
    const top = camera.ranges.frameRate ? camera.ranges.frameRate.max : Infinity;
    const fits = shared.FRAME_RATES.filter((rate) => rate <= top).map((rate) => [String(rate), String(rate)]);
    return [["", say("cameraDecides")], ...fits]
      .map(([value, label]) => ({ value, label, on: String(profile.frameRate || "") === value }));
  }

  function rateNote(camera) {
    const top = camera.ranges.frameRate ? Math.round(camera.ranges.frameRate.max) : null;
    return top ? say("rateNoteTop", String(top)) : say("rateNote");
  }

  function changed(profile, edit) {
    const next = shared.clean(JSON.parse(JSON.stringify(profile)));
    edit(next);
    return shared.clean(next);
  }

  const change = {
    size: (profile, value) => changed(profile, (p) => { p.resolution = value || undefined; }),
    rate: (profile, value) => changed(profile, (p) => { p.frameRate = value ? Number(value) : undefined; }),
    slide: (profile, name, percent) => changed(profile, (p) => { p.controls[name] = Number(percent); }),
    reset: (profile, name) => changed(profile, (p) => { delete p.controls[name]; }),
    automatic: (profile, mode, control, on) => changed(profile, (p) => {
      p.modes[mode] = on ? "continuous" : "manual";
      if (on) delete p.controls[control];
      else p.controls[control] = p.controls[control] ?? MIDDLE;
    }),
  };

  return Object.freeze({ columns, sizes, rates, rateNote, change });
};
