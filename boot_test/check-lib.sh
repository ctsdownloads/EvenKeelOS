# shellcheck shell=bash
# Shared by boot-check and boot-check-root: one PASS or FAIL line per check; finish exits 1 after any failure.
failed=0
pass() { echo "PASS: $1"; }
mark_failed() { failed=1; }
fail() { echo "FAIL: $1"; mark_failed; }
finish() { exit "$failed"; }
wait_for() {      # $1: seconds; the rest: a command, tried once a second until it succeeds
  local seconds=$1
  shift
  for _ in $(seq "$seconds"); do
    "$@" && return 0
    sleep 1
  done
  return 1
}
