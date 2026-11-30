// The polkit rule files run in polkit's own engine, which only knows older JavaScript, so they're held to ES5.
const js = require("@eslint/js");
const globals = require("globals");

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
    },
  },
  {
    files: ["**/*.rules"],
    languageOptions: { ecmaVersion: 5, sourceType: "script", globals: { polkit: "readonly" } },
    rules: { eqeqeq: "off" },
  },
  {
    files: ["tests/**/*.js", ".github/code-checks/*.js"],
    languageOptions: { sourceType: "commonjs", globals: globals.node },
  },
];
