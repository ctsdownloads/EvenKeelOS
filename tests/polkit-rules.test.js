// Each polkit rule file the image ships, run against made-up requests the way polkit calls it.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

// polkit's own values; NOT_HANDLED is null there, and a rule that returns nothing counts the same
const RESULT = { NO: "no", YES: "yes", AUTH_SELF: "auth_self", AUTH_ADMIN: "auth_admin", NOT_HANDLED: null };
const UNITS = "org.freedesktop.systemd1.manage-units";
const SAFE = "io.github.ctsdownloads.evenkeel-os.tools.safe";
const CODECS = "io.github.ctsdownloads.evenkeel-os.codecs.setup";

function loadRule(name) {
  const rules = [];
  const polkit = { Result: RESULT, addRule: (rule) => rules.push(rule) };
  const file = path.join(__dirname, "..", "build_files", name);
  vm.runInNewContext(fs.readFileSync(file, "utf8"), { polkit }, { filename: file });
  assert.equal(rules.length, 1, `${name} should add exactly one rule`);
  return (action, subject) => rules[0](action, subject) ?? null;
}

function request(id, details = {}) {
  return { id, lookup: (key) => details[key] };
}

function person({ local = true, active = true, groups = ["wheel"] } = {}) {
  return { local, active, isInGroup: (group) => groups.includes(group) };
}

const AWAY = [person({ local: false }), person({ active: false }), person({ local: false, active: false })];

test("updates start and stop without a password only for the person at the computer", () => {
  const rule = loadRule("40-evenkeel-os-uupd.rules");
  for (const unit of ["uupd.service", "uupd-manual.service"]) {
    for (const verb of ["start", "stop"]) {
      assert.equal(rule(request(UNITS, { unit, verb }), person()), RESULT.NOT_HANDLED);
      for (const away of AWAY) {
        assert.equal(rule(request(UNITS, { unit, verb }), away), RESULT.AUTH_ADMIN);
      }
    }
    assert.equal(rule(request(UNITS, { unit, verb: "restart" }), person()), RESULT.AUTH_ADMIN);
  }
});

test("the update rule leaves every other service and action alone", () => {
  const rule = loadRule("40-evenkeel-os-uupd.rules");
  assert.equal(rule(request(UNITS, { unit: "sshd.service", verb: "start" }), person({ local: false })),
    RESULT.NOT_HANDLED);
  assert.equal(rule(request(SAFE), person({ local: false })), RESULT.NOT_HANDLED);
});

test("the safe tools and codecs setup need no password only for an admin at the computer", () => {
  const rule = loadRule("50-evenkeel-os.rules");
  for (const id of [SAFE, CODECS]) {
    assert.equal(rule(request(id), person()), RESULT.YES);
    for (const someone of [...AWAY, person({ groups: [] })]) {
      assert.equal(rule(request(id), someone), RESULT.NOT_HANDLED);
    }
  }
});

test("the no-password rule leaves every other action to polkit's password prompt", () => {
  const rule = loadRule("50-evenkeel-os.rules");
  for (const id of ["io.github.ctsdownloads.evenkeel-os.tools.admin", UNITS]) {
    assert.equal(rule(request(id), person()), RESULT.NOT_HANDLED);
  }
});
