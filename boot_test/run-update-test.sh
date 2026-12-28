#!/usr/bin/bash
# Update test: an automatic update, then System Update twice with the full codecs on, after run-boot-test.sh.
set -uo pipefail

OUT=${RUNNER_TEMP:-/tmp}/update-test-results
# shellcheck source=boot_test/vm.sh
. "$(dirname "$0")/vm.sh"
STEP=/usr/libexec/evenkeel-os-update-step
DEVICES=(-device pvpanic -action "panic=shutdown")
mkdir -p "$OUT"
: > "$OUT/report.txt"
# A layer over the boot test's disk, so the rollback tests after this one still start from a clean disk.
LAYER=$VM/update-test.qcow2
trap 'sudo rm -f "$LAYER"; sudo chown -R "$(id -u):$(id -g)" "$OUT" || echo "The results in $OUT could not be handed back." >&2' EXIT
sudo qemu-img create -q -f qcow2 -F qcow2 -b "$DISK" "$LAYER"
DISK=$LAYER

summary() { [ -n "${GITHUB_STEP_SUMMARY:-}" ] && echo "$1" >> "$GITHUB_STEP_SUMMARY"; return 0; }
failed=0
pass() { say "PASS: $1"; }
fail() { say "FAIL: $1"; failed=1; }
finish() {
  vm_running && vm_stop
  if [ "$failed" = 0 ]; then
    say "Update test passed."
    summary "Update test passed: an automatic update installed a newer release; with the full codecs on, System Update \
installed another and then ran again with nothing new, and the computer kept working. The report is in the update-test download."
    exit 0
  fi
  say "Update test failed. Nothing is published."
  summary "Update test failed, so nothing is published. The report is in the update-test download."
  exit 1
}
stop() { fail "$1"; finish; }
step() { on sudo -n "$STEP" "$@"; }
shot() { vm_monitor "screendump $OUT/$1.png -f png" || say "  The screenshot $1.png couldn't be taken."; }
restart_failed() { stop "$1"; }
restart() {
  restart_by restart
  ready || stop "the computer wasn't ready within 15 minutes of starting."
  sleep 2
  shot "$1"
}
staged() { on "rpm-ostree status --json | jq -e '[.deployments[] | select(.staged)] | length > 0' >/dev/null"; }
# The full codecs in use: ffmpeg from RPM Fusion instead of ffmpeg-free, and an H.264 video made and played back.
codecs_work() {
  if ! on 'rpm -q ffmpeg && ! rpm -q ffmpeg-free'; then fail "$1: ffmpeg-free is back or ffmpeg is gone."
  elif ! on 'ffmpeg -v error -y -f lavfi -i testsrc=duration=2:size=320x240:rate=25 -c:v libx264 /tmp/test.mp4 &&
             ffmpeg -v error -i /tmp/test.mp4 -f null - && rm /tmp/test.mp4'; then
    fail "$1: the full codecs are installed, but an H.264 video couldn't be made and played back."
  else pass "$1: the full codecs are in use, and an H.264 video was made and played back."; fi
}
# One update's own service (its system part): $1 names its files, $2 is its step; uupd's log goes to uupd-$1.txt.
update() {
  local rc=0
  step "$2" > "$OUT/$1.txt" 2>&1 || rc=$?
  on "journalctl -b -u uupd.service -u uupd-manual.service -o cat" > "$OUT/uupd-$1.txt"
  [ "$rc" = 0 ] || step stop-updates >> "$OUT/$1.txt" 2>&1
  return "$rc"
}
# What updated in Wheelhouse: the newest entries ($2, a jq test on one) must have what just happened. $1 says it.
listed() {
  local list=/var/lib/evenkeel-os/update-history/computer.json
  if on "for _ in {1..30}; do
           new=\$(rpm-ostree status --json | jq -r '[.deployments[] | select(.staged)][0].checksum')
           jq -e --arg new \"\$new\" 'any(.entries[]; $2) and (.system.packages | length > 1000)' $list >/dev/null && exit
           sleep 2
         done; exit 1"; then pass "What updated lists $1."
  else
    fail "What updated doesn't list $1 (what-updated.txt)."
    on "jq 'del(.system.packages)' $list" > "$OUT/what-updated.txt"
  fi
}
newer_release() {
  step newer-release "$1" > "$OUT/release-$1.txt" 2>&1 || stop "the newer release couldn't be made (release-$1.txt)."
}
# After an update to newer_release $1: it must be staged, and running after a restart.
started_release() {
  staged || stop "the update finished but staged no new version."
  restart "$1"
  if step runs-release "$1"; then pass "the newer release started."
  else stop "the newer release didn't start."; fi
}

vm_start "$OUT/serial-first.log" "${DEVICES[@]}"
seen=$SECONDS
ready || stop "the computer didn't start."

step test-setup > "$OUT/test-setup.txt" 2>&1 ||
  stop "the daily update couldn't be turned off, or System Update set to the system part (test-setup.txt)."
say "Updates from the test's own release, so a newer one can be made here:"
step local-release > "$OUT/local-release.txt" 2>&1 || stop "updates couldn't be pointed at the test's release (local-release.txt)."
restart local-release
if on "rpm-ostree status --booted --json | jq -r '.deployments[0][\"container-image-reference\"]' |
       grep -q containers-storage:localhost/evenkeel-os-update-test"; then
  pass "updates now come from the test's own release."
else stop "the computer doesn't update from the test's release."; fi

say "An automatic update to a newer release, with nothing added to the system:"
newer_release automatic
if update automatic automatic-update; then pass "the automatic update finished without an error."
else stop "the automatic update failed (automatic.txt and uupd-automatic.txt)."; fi
listed "the automatic update" ".how == \"uupd\" and .system.to == \$new"
started_release automatic

say "Turning on the full codecs the way the setup window does:"
step full-codecs > "$OUT/full-codecs.txt" 2>&1 || stop "turning on the full codecs failed (full-codecs.txt)."
restart full-codecs
codecs_work "After turning them on"
listed "the codecs added to the system" 'any(.system.packages[]?; .[0] == "ffmpeg" and .[1] == null)'

say "Update 1, to a newer release:"
newer_release update-1
if update update-1 system-update; then pass "System Update finished without an error."
else stop "System Update failed (update-1.txt and uupd-update-1.txt)."; fi
listed "System Update" ".how == \"uupd-manual\" and .system.to == \$new"
started_release update-1
codecs_work "After update 1"
if "${SSH[@]}" /usr/libexec/evenkeel-os-boot-check > "$OUT/desktop-checks.txt" 2>&1; then
  pass "the desktop checks pass on the newer release (desktop-checks.txt)."
else fail "a desktop check failed on the newer release (desktop-checks.txt)."; fi

say "Update 2, with no newer release:"
if update update-2 system-update; then pass "System Update finished without an error."
else fail "System Update failed (update-2.txt and uupd-update-2.txt)."; fi
if step rpm-ostree-upgrade > "$OUT/rpm-ostree-upgrade.txt" 2>&1; then
  pass "rpm-ostree upgrade, which System Update runs on this computer, finished without an error."
else fail "rpm-ostree upgrade failed (rpm-ostree-upgrade.txt)."; fi
if staged; then fail "an update was staged with no newer release."
else pass "nothing was staged, as there was nothing new."; fi
codecs_work "After update 2"
if on 'rpm -q --dbpath /usr/lib/sysimage/rpm-ostree-base-db ffmpeg-free libavdevice-free'; then
  pass "rpm-ostree's list of the image's packages has ffmpeg-free and libavdevice-free."
else fail "rpm-ostree's list of the image's packages is missing ffmpeg-free or libavdevice-free."; fi
finish
