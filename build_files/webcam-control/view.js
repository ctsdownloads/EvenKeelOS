// What the popup shows for the camera and the chosen profile, and each change to it; testable on its own.
/* exported WebcamControlView */
var WebcamControlView = (() => {
  "use strict";
  const shared = EvenkeelWebcamControl;
  const MIDDLE = 50;
  // a row is [setting, label] or ["auto", the camera's automatic setting, label, the value it hands over, its label]
  const COLUMNS = [
    { title: "Light", empty: "This camera has none of these settings.", rows: [["brightness", "Brightness"],
      ["contrast", "Contrast"], ["auto", "exposureMode", "Exposure", "exposureTime", "Exposure time"],
      ["exposureCompensation", "Exposure adjust"]] },
    { title: "Color", empty: "This camera has none of these settings.", rows: [["saturation", "Color strength"],
      ["sharpness", "Sharpness"], ["auto", "whiteBalanceMode", "White balance", "colorTemperature", "Warmth"]] },
    { title: "Framing", empty: "This camera can't zoom or move. Cameras that can show Zoom, Left and right, and Up "
      + "and down here.", rows: [["zoom", "Zoom"], ["pan", "Left and right"], ["tilt", "Up and down"],
      ["auto", "focusMode", "Focus", "focusDistance", "Focus distance"]] },
  ];
  const ENDS = { colorTemperature: ["Warmer", "Cooler"], zoom: ["Wide", "Close"], pan: ["Left", "Right"],
    tilt: ["Down", "Up"] };
  const UNITS = { colorTemperature: " K" };

  function slider(camera, profile, name, label) {
    const range = camera.ranges[name];
    if (!range) return [];
    const set = name in profile.controls;
    const percent = set ? profile.controls[name] : MIDDLE;
    const value = set ? `${shared.fromPercent(range, percent)}${UNITS[name] || ""}` : "Camera's own";
    return [{ kind: "slider", name, label, set, percent, value, ends: ENDS[name] || null }];
  }

  // the switch shows only when the camera can do both; the value it hands over shows only when it's off
  function automatic(camera, profile, [, mode, label, control, controlLabel]) {
    const choices = camera.modes[mode] || [];
    const handOver = () => slider(camera, profile, control, controlLabel);
    if (!choices.includes("manual") || !choices.includes("continuous")) return handOver();
    const auto = profile.modes[mode] !== "manual" && !(control in profile.controls);
    return [{ kind: "auto", mode, control, label, auto }, ...(auto ? [] : handOver())];
  }

  function columns(camera, profile) {
    return COLUMNS.map(({ title, empty, rows }) => {
      const shown = rows.flatMap((row) => (row[0] === "auto" ? automatic(camera, profile, row)
        : slider(camera, profile, row[0], row[1])));
      const moves = shown.some((row) => shared.MOVES.includes(row.name));
      return { title, rows: shown, empty: shown.length ? "" : empty, moveNote: moves };
    });
  }

  function sizes(camera, profile) {
    const width = camera.ranges.width ? camera.ranges.width.max : Infinity;
    const height = camera.ranges.height ? camera.ranges.height.max : Infinity;
    const fits = shared.RESOLUTIONS.filter((size) => {
      const [w, h] = size.split("x").map(Number);
      return w <= width && h <= height;
    });
    return [["", "Camera decides"], ...fits.map((size) => [size, size.replace("x", " × ")])]
      .map(([value, label]) => ({ value, label, on: (profile.resolution || "") === value }));
  }

  function rates(camera, profile) {
    const top = camera.ranges.frameRate ? camera.ranges.frameRate.max : Infinity;
    const fits = shared.FRAME_RATES.filter((rate) => rate <= top).map((rate) => [String(rate), String(rate)]);
    return [["", "Camera decides"], ...fits]
      .map(([value, label]) => ({ value, label, on: String(profile.frameRate || "") === value }));
  }

  function rateNote(camera) {
    const top = camera.ranges.frameRate ? Math.round(camera.ranges.frameRate.max) : null;
    return top ? `frames a second. Your camera runs at up to ${top}; fewer helps on slow internet.`
      : "frames a second. Fewer helps on slow internet.";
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

  return Object.freeze({ columns, sizes, rates, rateNote, change,
    NO_CAMERA: "Join a meeting and allow your camera once. Your camera's settings then show up here.",
    MOVE_NOTE: "The first time, the browser asks to let the meeting site move your camera. Choose Allow to use these.",
  });
})();
