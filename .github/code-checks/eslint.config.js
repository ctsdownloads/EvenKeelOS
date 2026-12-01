// The polkit rule files run in polkit's own engine, which only knows older JavaScript, so they're held to ES5.
const js = require("@eslint/js");
const globals = require("globals");

// Webcam Control never reaches the network or loads code: the usual ways a script could are refused here.
const NO_NETWORK = ["fetch", "XMLHttpRequest", "WebSocket", "WebTransport", "EventSource", "RTCPeerConnection",
  "Worker", "SharedWorker", "importScripts", "Image", "eval", "Function", "location", "open"].map((name) => ({
  name, message: "Webcam Control never reaches the network or runs code it didn't ship with.",
}));
const ADDRESS_FIELDS = "/^(innerHTML|outerHTML|src|srcdoc|href|action|formAction)$/";
const ADDRESS_ATTRIBUTES = "/^(src|srcdoc|href|action|formaction|on.*)$/i";
const GLOBALS = "/^(window|globalThis|self|document|navigator|chrome)$/";
const BUILD_SAFELY = "Build elements with createElement and textContent, never from text or addresses.";

module.exports = [
  js.configs.recommended,
  {
    linterOptions: { reportUnusedDisableDirectives: "error" },
    rules: {
      complexity: ["error", 10],
      "max-depth": ["error", 4],
      "max-params": ["error", 5],
      "max-statements": ["error", 50],
      "no-unused-vars": ["error", { args: "all", caughtErrors: "all" }],
      eqeqeq: ["error", "always", { null: "ignore" }],
      "max-len": ["error", { code: 120 }],
    },
  },
  {
    files: ["**/*.rules"],
    languageOptions: { ecmaVersion: 5, sourceType: "script", globals: { polkit: "readonly" } },
    rules: { eqeqeq: "off" },
  },
  {
    files: ["build_files/webcam-control/*.js"],
    languageOptions: {
      sourceType: "script",
      globals: { ...globals.browser, chrome: "readonly", EvenkeelWebcamControl: "readonly",
        EvenkeelWebcamControlNote: "readonly", WebcamControlView: "readonly" },
    },
    rules: {
      "no-restricted-globals": ["error", ...NO_NETWORK],
      "no-restricted-properties": ["error", ...["sendBeacon", "postMessage", "insertAdjacentHTML", "write", "writeln",
        "submit", "requestSubmit", ...NO_NETWORK.map((n) => n.name)]
        .map((property) => ({ property, message: "Webcam Control never sends anything out of the page." }))],
      "no-restricted-syntax": ["error",
        { selector: "ImportExpression", message: "Webcam Control never loads code." },
        { selector: `MemberExpression[property.name=${ADDRESS_FIELDS}]`, message: BUILD_SAFELY },
        { selector: `Property[key.name=${ADDRESS_FIELDS}]`, message: BUILD_SAFELY },
        { selector: "CallExpression[callee.property.name='setAttribute'][arguments.0.type!='Literal']",
          message: "Set only attributes named in the code." },
        { selector: `CallExpression[callee.property.name='setAttribute'][arguments.0.value=${ADDRESS_ATTRIBUTES}]`,
          message: BUILD_SAFELY },
        { selector: `MemberExpression[computed=true][property.type!='Literal'][object.name=${GLOBALS}]`,
          message: "Name what the code reaches, so the checks above can see it." }],
    },
  },
  // each shared file defines its own name instead of reading it
  ...[["settings.js", "EvenkeelWebcamControl"], ["note.js", "EvenkeelWebcamControlNote"],
    ["view.js", "WebcamControlView"]].map(([file, name]) => ({
    files: [`build_files/webcam-control/${file}`], languageOptions: { globals: { [name]: "off" } },
  })),
  {
    files: ["tests/**/*.js", ".github/code-checks/*.js"],
    languageOptions: { sourceType: "commonjs", globals: globals.node },
  },
];
