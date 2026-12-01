// Shown on the meeting page while the browser asks for the camera, saying in plain words why to allow it.
/* exported EvenkeelWebcamControlNote */
var EvenkeelWebcamControlNote = (() => {
  "use strict";
  const TEXT = {
    camera: "Webcam Control: choose Allow so your picture settings, like brightness, smoothness and picture size, "
      + "work in this meeting.",
    move: "Webcam Control: choose Allow so your picture settings work in this meeting. The browser also asks to let "
      + "this site move your camera: that's what Zoom, Left and right, and Up and down need.",
  };
  const BOX = "max-width:520px;padding:12px 16px;border-radius:12px;background:#1c64c4;color:#fff;"
    + "font:15px/1.4 system-ui,sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.3)";

  async function willAsk(descriptor) {
    try {
      return (await navigator.permissions.query(descriptor)).state === "prompt";
    } catch {
      // a browser that can't tell gets no note: better none than a wrong one
      return false;
    }
  }

  // In a closed shadow root, so the meeting page's own styles can't reach or reshape it.
  function show(text) {
    const host = document.createElement("div");
    host.style.cssText = "position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:2147483647";
    const box = document.createElement("div");
    box.setAttribute("role", "status");
    box.style.cssText = BOX;
    box.textContent = text;
    host.attachShadow({ mode: "closed" }).append(box);
    (document.body || document.documentElement).append(host);
    return () => host.remove();
  }

  // Shows the note only when the browser is about to ask; returns what hides it again.
  async function whileAsking(wantsMove) {
    if (wantsMove && await willAsk({ name: "camera", panTiltZoom: true })) return show(TEXT.move);
    if (await willAsk({ name: "camera" })) return show(TEXT.camera);
    return () => {};
  }

  return Object.freeze({ TEXT, whileAsking });
})();
