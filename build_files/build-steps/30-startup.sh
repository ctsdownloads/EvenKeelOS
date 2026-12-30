# shellcheck shell=bash
# Starting safely: greenboot's automatic rollback, the settings repair, the rollback tests and the boot image.

# Automatic rollback: greenboot with our own checks. Fedora's default checks fail offline, so they stay out.
dnf5 -y install greenboot
# 2 bad starts in a row, then back to the previous version (greenboot's default is 4).
sed -i 's/^GREENBOOT_MAX_BOOT_ATTEMPTS=.*/GREENBOOT_MAX_BOOT_ATTEMPTS=1/' /etc/greenboot/greenboot.conf
grep -qx 'GREENBOOT_MAX_BOOT_ATTEMPTS=1' /etc/greenboot/greenboot.conf || fail "greenboot's retry count isn't 1"
# greenboot's boot menu file lacks a final line break, so bootupd joins its last command to the next line.
gbcfg=/usr/lib/bootupd/grub2-static/configs.d/08_greenboot.cfg
[ -z "$(tail -c1 "$gbcfg")" ] || echo >>"$gbcfg"
# Build the boot menu the way bootupd does at install, and check it.
menu=$(mktemp)
{ cat /usr/lib/bootupd/grub2-static/grub-static-pre.cfg
  for f in /usr/lib/bootupd/grub2-static/configs.d/*.cfg; do
    printf '\n### BEGIN %s ###\n' "${f##*/}"; cat "$f"; printf '### END %s ###\n' "${f##*/}"
  done; } >"$menu"
grep -q '[^[:space:]]### END' "$menu" && fail "a boot menu file runs into the next one"
grep -qx 'save_env boot_success' "$menu" || fail "the boot menu doesn't save boot_success"
grub2-script-check "$menu" || fail "the boot menu bootupd would write fails GRUB's syntax check"
rm -f "$menu"
! rpm -q greenboot-default-health-checks >/dev/null || fail "Fedora's default greenboot checks are installed; they fail offline"
install -Dm755 -t /usr/lib/greenboot/check/required.d /ctx/greenboot/00-evenkeel-os-test-quick.sh \
  /ctx/greenboot/05-evenkeel-os-settings.sh /ctx/greenboot/10-evenkeel-os-login-screen.sh \
  /ctx/greenboot/20-evenkeel-os-networking.sh /ctx/greenboot/25-evenkeel-os-graphics.sh \
  /ctx/greenboot/30-evenkeel-os-desktop.sh \
  /ctx/greenboot/40-evenkeel-os-still-works.sh
# The save (95) runs last: the rollback note (90) reads the settings test's marker, which the save clears.
install -Dm755 -t /usr/lib/greenboot/green.d /ctx/greenboot/90-evenkeel-os-rolled-back.sh \
  /ctx/greenboot/93-evenkeel-os-health-record.sh /ctx/greenboot/94-evenkeel-os-sleep-offer.sh \
  /ctx/greenboot/95-evenkeel-os-settings-save.sh
install -Dm755 /ctx/greenboot/evenkeel-os-health /usr/libexec/evenkeel-os-health
install -Dm755 /ctx/greenboot/evenkeel-os-wait-started /usr/libexec/evenkeel-os-wait-started
# The sleep test (the live USB's fit check and Wheelhouse), and after each wake the sleep rollback test or a note.
install -Dm755 /ctx/evenkeel-os-sleep-test /usr/libexec/evenkeel-os-sleep-test
install -Dm755 /ctx/greenboot/evenkeel-os-sleep-hook /usr/lib/systemd/system-sleep/evenkeel-os-sleep-hook
command -v rtcwake >/dev/null || fail "rtcwake is missing; the sleep test wakes the computer with it"
install -Dm644 -t /usr/lib/systemd/system /ctx/greenboot/evenkeel-os-health-record.service
# The trial check against a made-up computer: what must count as broken, and what (unplugged, switched off) mustn't.
python3 -I /ctx/check-health.py /usr/lib/evenkeel-os
python3 -I /ctx/check-graphics-messages.py /usr/lib/modules /usr/lib/evenkeel-os /usr/lib64
# The window it opens before a restart: the answers, the countdown and the password, with a made-up zenity.
python3 -I /ctx/check-restart-question.py /usr/lib/evenkeel-os
# What the trial check asks must be in the image, under the names it uses.
for c in lpstat busctl uupd rpm-ostree flatpak firewall-cmd resolvectl testparm udevadm journalctl mount loginctl \
         systemd-run; do
  command -v "$c" >/dev/null || fail "the trial check needs $c"
done
grep -qx 'BusName=org.freedesktop.UPower.PowerProfiles' /usr/lib/systemd/system/tuned-ppd.service \
  || fail "tuned-ppd has a new bus name; update evenkeel_os_health.py"
for f in org.freedesktop.fwupd net.reactivated.Fprint; do
  [ -f "/usr/share/dbus-1/system-services/$f.service" ] \
    || fail "the trial check asks $f, which isn't in the image"
done
readers=$(python3 -I /ctx/build-values.py fingerprint-readers)
[ "$readers" -gt 50 ] || fail "the trial check finds only $readers fingerprint readers in the udev lists"
# Settings repair: a copy of /etc saved after each good start, put back from when important settings go missing.
install -Dm755 -t /usr/lib/greenboot/red.d /ctx/greenboot/50-evenkeel-os-settings-repair.sh
install -Dm755 /ctx/greenboot/evenkeel-os-settings /usr/libexec/evenkeel-os-settings
fb=/usr/lib/systemd/system/systemd-firstboot.service.d/50-evenkeel-os.conf
install -Dm644 /ctx/50-evenkeel-os-firstboot.conf "$fb"
[ "$(sed -n 's/^ExecStart=//p' "$fb" | tail -1)" = /usr/bin/systemd-firstboot ] \
  || fail "the first-start setup can still stop startup to ask questions"
# Wheelhouse's settings test runs as its own polkit action (in the tools policy), with the password every time.
install -Dm755 /ctx/greenboot/evenkeel-os-settings-test /usr/libexec/evenkeel-os-settings-test
for c in rsync unshare findmnt; do
  command -v "$c" >/dev/null || fail "the settings repair needs $c"
done
# greenboot writes its status file before any check, so a missing /etc/motd.d stops it (our drop-in makes it).
grep -aqF /etc/motd.d/boot-status /usr/libexec/greenboot/greenboot \
  || fail "greenboot no longer writes /etc/motd.d/boot-status; check 50-evenkeel-os-greenboot.conf"
install -Dm644 /ctx/greenboot/50-evenkeel-os-greenboot.conf /usr/lib/systemd/system/greenboot-healthcheck.service.d/50-evenkeel-os.conf
install -Dm755 /ctx/greenboot/evenkeel-os-greenboot-arm /usr/libexec/evenkeel-os-greenboot-arm
install -Dm755 /ctx/greenboot/evenkeel-os-boot-writable /usr/libexec/evenkeel-os-boot-writable
# Boot menus written before the fix above get the line break once, at the next start.
install -Dm755 /ctx/greenboot/evenkeel-os-boot-menu-repair /usr/libexec/evenkeel-os-boot-menu-repair
install -Dm644 /ctx/greenboot/evenkeel-os-boot-menu-repair.service /usr/lib/systemd/system/evenkeel-os-boot-menu-repair.service
systemctl enable evenkeel-os-boot-menu-repair.service
install -Dm644 /ctx/greenboot/50-evenkeel-os-arm.conf /usr/lib/systemd/system/greenboot-set-rollback-trigger.service.d/50-evenkeel-os.conf
# The arming step must run after greenboot's own (it reads greenboot's trial marker).
[ "$(systemctl cat greenboot-set-rollback-trigger.service | sed -n 's/^ExecStop=\([^ ]*\).*/\1/p' | tr '\n' ' ')" \
  = "/usr/libexec/greenboot/greenboot /usr/libexec/evenkeel-os-greenboot-arm " ] \
  || fail "greenboot-set-rollback-trigger's stop steps aren't greenboot then evenkeel-os-greenboot-arm"
# rpm-ostreed stays running once started (it quits after 60 idle seconds otherwise), so greenboot can mark a trial.
sed -i 's/^#\?IdleExitTimeout=.*/IdleExitTimeout=0/' /etc/rpm-ostreed.conf
grep -qx "IdleExitTimeout=0" /etc/rpm-ostreed.conf || fail "rpm-ostreed.conf has no IdleExitTimeout"
# Test automatic rollback: each test copy breaks one real thing, switched on by its kernel argument only.
install -Dm755 /ctx/greenboot/evenkeel-os-test-fail /usr/libexec/evenkeel-os-test-fail
install -Dm644 /ctx/greenboot/50-evenkeel-os-test-gdm.conf /usr/lib/systemd/system/gdm.service.d/50-evenkeel-os-test.conf
install -Dm644 /ctx/greenboot/50-evenkeel-os-test-networkmanager.conf \
  /usr/lib/systemd/system/NetworkManager.service.d/50-evenkeel-os-test.conf
install -Dm644 /ctx/greenboot/50-evenkeel-os-test-shell.conf /usr/lib/systemd/user/org.gnome.Shell@user.service.d/50-evenkeel-os-test.conf
install -Dm644 /ctx/greenboot/50-evenkeel-os-test-cups.conf \
  /usr/lib/systemd/system/cups.service.d/50-evenkeel-os-test.conf
install -Dm644 /ctx/greenboot/50-evenkeel-os-test-firewalld.conf \
  /usr/lib/systemd/system/firewalld.service.d/50-evenkeel-os-test.conf
mapfile -t test_services < <(python3 -I /ctx/build-values.py test-services)
[ "${#test_services[@]}" -gt 0 ] || fail "the trial check's list of test services couldn't be read"
for u in "${test_services[@]}"; do
  install -Dm644 /ctx/greenboot/50-evenkeel-os-test-service.conf "/usr/lib/systemd/system/$u.d/50-evenkeel-os-test.conf"
done
# The "A system service fails" test breaks one of these, whichever runs; one must be switched on.
for u in "${test_services[@]}"; do systemctl -q is-enabled "$u" && break; done \
  || fail "none of ${test_services[*]} is switched on; pick another test service"
install -Dm644 -t /usr/lib/systemd/system /ctx/greenboot/evenkeel-os-test-stuck.service \
  /ctx/greenboot/evenkeel-os-test-freeze.service /ctx/greenboot/evenkeel-os-test-lockup.service \
  /ctx/greenboot/evenkeel-os-test-graphics-hang.service \
  /ctx/greenboot/evenkeel-os-test-black-screen.service /ctx/greenboot/evenkeel-os-test-update.service \
  /ctx/greenboot/evenkeel-os-sleep-offer.service /ctx/greenboot/evenkeel-os-sleep-follow-up.service
systemctl enable evenkeel-os-test-stuck.service evenkeel-os-test-freeze.service evenkeel-os-test-lockup.service \
  evenkeel-os-test-graphics-hang.service evenkeel-os-test-black-screen.service evenkeel-os-test-update.service evenkeel-os-sleep-follow-up.service
[ -x /usr/bin/false ] && [ -x /usr/bin/uupd ] \
  || fail "the update program test needs /usr/bin/false and /usr/bin/uupd"
for u in gdm.service NetworkManager.service evenkeel-os-test-stuck.service evenkeel-os-test-freeze.service \
         evenkeel-os-test-lockup.service evenkeel-os-test-graphics-hang.service \
         evenkeel-os-test-black-screen.service evenkeel-os-sleep-offer.service \
         evenkeel-os-sleep-follow-up.service \
         greenboot-healthcheck.service cups.service firewalld.service "${test_services[@]}" \
         evenkeel-os-test-update.service evenkeel-os-health-record.service; do
  systemd-analyze verify "$u" 2>&1 | grep -iE "evenkeel|greenboot" && fail "$u has a unit problem"
done
# The login-loop test needs the user desktop's own shell unit (the login screen uses org.gnome.Shell@gdm).
grep -qx 'Requires=org.gnome.Shell@user.service' /usr/lib/systemd/user/gnome-session@gnome.target.d/gnome.session.conf \
  || fail "GNOME's desktop no longer starts org.gnome.Shell@user.service; update the login-loop test"
# Also switched on from /usr, as their [Install] lines say, so deleting /etc can't switch them off.
for l in multi-user.target.wants/greenboot-healthcheck.service \
         greenboot-success.target.requires/greenboot-healthcheck.service \
         ostree-finalize-staged.service.requires/greenboot-set-rollback-trigger.service \
         multi-user.target.wants/evenkeel-os-boot-menu-repair.service \
         multi-user.target.wants/evenkeel-os-test-stuck.service \
         multi-user.target.wants/evenkeel-os-test-freeze.service \
         multi-user.target.wants/evenkeel-os-test-lockup.service \
         multi-user.target.wants/evenkeel-os-test-graphics-hang.service \
         multi-user.target.wants/evenkeel-os-test-black-screen.service \
         multi-user.target.wants/evenkeel-os-sleep-follow-up.service \
         multi-user.target.wants/evenkeel-os-test-update.service; do
  mkdir -p "/usr/lib/systemd/system/${l%/*}"
  ln -sfn "../${l##*/}" "/usr/lib/systemd/system/$l"
  [ -f "/usr/lib/systemd/system/$l" ] || fail "/usr/lib/systemd/system/$l doesn't lead to its unit"
  u=${l##*/}; t=${l%/*}; t=${t%.*}; kind=${l%/*}; kind=${kind##*.}
  want=$([ "$kind" = wants ] && echo WantedBy || echo RequiredBy)
  grep -qx "$want=${t}" "/usr/lib/systemd/system/$u" || fail "$u's [Install] has no $want=$t"
done
python3 -I /ctx/check-settings-repair.py
# Normal starts never trip a test: with no test kernel argument every test step passes.
python3 -I /ctx/check-rollback-tests.py
for f in /usr/lib/greenboot/check/required.d/*-evenkeel-os-*.sh /usr/lib/greenboot/green.d/*-evenkeel-os-*.sh \
         /usr/lib/greenboot/red.d/*-evenkeel-os-*.sh \
         /usr/libexec/evenkeel-os-test-fail /usr/libexec/evenkeel-os-greenboot-arm /usr/libexec/evenkeel-os-boot-menu-repair \
         /usr/libexec/evenkeel-os-wait-started /usr/libexec/evenkeel-os-boot-writable; do
  bash -n "$f" || fail "$f has a syntax error"
done
systemctl enable greenboot-healthcheck.service
for u in greenboot-healthcheck.service greenboot-set-rollback-trigger.service; do
  [ "$(systemctl is-enabled "$u")" = enabled ] || fail "$u is not enabled"
done
# bootupd copies this into the boot menu at install; without it nothing counts failed starts.
grep -q boot_counter /usr/lib/bootupd/grub2-static/configs.d/08_greenboot.cfg || fail "greenboot's boot menu counter is missing"
# The rollback note looks for these lines in greenboot's log.
for t in 'Rollback successful' 'Rollback to previous deployment completed' 'deployment has been rolled back'; do
  grep -aqF "$t" /usr/libexec/greenboot/greenboot || fail "greenboot no longer logs \"$t\"; update 90-evenkeel-os-rolled-back.sh"
done
# TPM support in the boot image, for automatic disk unlock.
dnf5 -y install tpm2-tss
printf 'add_dracutmodules+=" tpm2-tss "\n' > /usr/lib/dracut/dracut.conf.d/90-evenkeel-os-tpm.conf
# An update can bring a newer libzstd without the matching zstd tool (Fedora's 1.6.0); match the tool first.
zv=$(rpm -q --qf '%{version}-%{release}\n' libzstd | head -1)
[ "$(rpm -q --qf '%{version}-%{release}\n' zstd | head -1)" = "$zv" ] || dnf5 -y install "zstd-$zv"
[ "$(echo ok | zstd -q | zstd -dq)" = ok ] || fail "zstd $zv does not run: no boot files"
bash /ctx/initramfs.sh
install -Dm755 /ctx/evenkeel-os-boot-label /usr/bin/evenkeel-os-boot-label
install -Dm644 /ctx/NOTICE /usr/share/doc/evenkeel-os/NOTICE
