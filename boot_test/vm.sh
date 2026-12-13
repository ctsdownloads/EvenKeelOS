# shellcheck shell=bash
# The test virtual machine for the boot, update and rollback tests; sourced, needs OUT (and step, DEVICES, seen).
VM=${RUNNER_TEMP:-/tmp}/boot-test-vm
DISK=$VM/output/qcow2/disk.qcow2
SSH=(ssh -i "$VM/key" -p 2222 -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null
     -o ConnectTimeout=5 -o LogLevel=ERROR tester@127.0.0.1)

say() { echo "$1" | tee -a "$OUT/report.txt"; }
on() { "${SSH[@]}" "$@" 2>/dev/null; }
# $1: the start's message log; more QEMU options may follow.
vm_start() {
  local log=$1
  shift
  cp /usr/share/OVMF/OVMF_VARS_4M.fd "$VM/vars.fd"
  sudo rm -f "$VM/monitor.sock"
  sudo qemu-system-x86_64 -machine q35,accel=kvm -cpu host -smp 4 -m 6144 \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive if=pflash,format=raw,file="$VM/vars.fd" -drive file="$DISK",if=virtio,format=qcow2 \
    -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=net0 \
    -device virtio-vga -display none -monitor "unix:$VM/monitor.sock,server,nowait" \
    -serial "file:$log" -pidfile "$VM/qemu.pid" -daemonize "$@"
}
vm_monitor() { echo "$1" | sudo socat -t 5 - "UNIX-CONNECT:$VM/monitor.sock" >/dev/null; }
vm_running() { sudo test -s "$VM/qemu.pid" && sudo kill -0 "$(sudo cat "$VM/qemu.pid")" 2>/dev/null; }
vm_stop() { vm_running && sudo kill "$(sudo cat "$VM/qemu.pid")"; sleep 5; }

boot_id() { on cat /proc/sys/kernel/random/boot_id; }
# Exit 255 is SSH cut off by the restart itself; on failure restart_failed (the script's own) gets what went wrong.
restart_by() {
  local before end out rc now
  before=$(boot_id) || { restart_failed "the computer didn't answer"; return 1; }
  out=$(step "$@" 2>&1)
  rc=$?
  if [ "$rc" -ne 0 ] && [ "$rc" -ne 255 ]; then restart_failed "$1 was refused (exit $rc): $out"; return 1; fi
  end=$((SECONDS + 900))
  while [ "$SECONDS" -lt "$end" ]; do
    sleep 15
    keep_on
    now=$(boot_id) && [ -n "$now" ] && [ "$now" != "$before" ] && return 0
  done
  restart_failed "the computer didn't restart within 15 minutes"
  return 1
}
# A person's part: turn it on after a crash, and reset it when it stops answering for 20 minutes.
keep_on() {
  if ! vm_running; then
    say "  It was off after a crash; turning it on."
    vm_start "$OUT/serial-$(date +%s).log" "${DEVICES[@]}"
    seen=$SECONDS
  elif on true; then
    seen=$SECONDS
  elif [ $((SECONDS - seen)) -gt 1200 ]; then
    say "  No answer for 20 minutes; pressing reset."
    vm_monitor system_reset
    seen=$SECONDS
  fi
}
# "settled" means saved by this start, so nothing else asks rpm-ostreed afterwards (the control watches its idle exit).
ready() {
  local end=$((SECONDS + 900)) rec=/var/lib/evenkeel-os/health-record.json saved
  saved="test -s $rec"
  [ "${1:-}" = settled ] && saved="[ \"\$(stat -c %Y $rec)\" -gt \"\$(date -d \"\$(uptime -s)\" +%s)\" ]"
  while [ "$SECONDS" -lt "$end" ]; do
    keep_on
    on "! grep -q evenkeel_os.test_rollback= /proc/cmdline && systemctl -q is-active greenboot-healthcheck && $saved" &&
      return 0
    sleep 10
  done
  return 1
}
