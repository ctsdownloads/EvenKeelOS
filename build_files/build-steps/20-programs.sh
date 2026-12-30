# shellcheck shell=bash
# EvenKeelOS's own programs (Wheelhouse and its tools, network places, sharing, Windows Program), then its name and logo.

# The shell tools show their words through gettext, in the person's language (domain evenkeel-os).
dnf5 -y install /usr/bin/gettext /usr/bin/msgfmt
command -v gettext >/dev/null || fail "gettext is missing: the shell tools can't show their words"
# Shared modules (windows, network places, what works, startup room, program paths) and every Wheelhouse job file.
install -Dm644 -t /usr/lib/evenkeel-os /ctx/evenkeel_os_ui.py /ctx/evenkeel_os_network.py /ctx/evenkeel_os_health.py /ctx/evenkeel_os_trial.py /ctx/evenkeel_os_sleep.py /ctx/evenkeel_os_crashes.py /ctx/evenkeel_os_screen.py /ctx/evenkeel_os_history.py \
  /ctx/evenkeel_os_bootspace.py /ctx/evenkeel_os_jobs.py /ctx/evenkeel_os_paths.py /ctx/evenkeel_os_tool_*.py
python3 -I /ctx/check-modules-load.py shared || fail "the shared modules do not load"
# Started from Wheelhouse, a tool's windows show inside it through evenkeel-os-dialog.
install -Dm755 /ctx/evenkeel-os-dialog /usr/libexec/evenkeel-os-dialog
install -Dm644 /ctx/evenkeel-os-dialog-lib.sh /usr/libexec/evenkeel-os-dialog-lib.sh
python3 -I /ctx/check-dialogs.py /ctx /usr/libexec/evenkeel-os-dialog
# System Update: uupd with a progress window, no password (uupd's polkit rule, narrowed to the person at the computer).
install -Dm644 /ctx/40-evenkeel-os-uupd.rules /usr/share/polkit-1/rules.d/40-evenkeel-os-uupd.rules
install -Dm755 /ctx/evenkeel-os-update /usr/bin/evenkeel-os-update
install -Dm755 /ctx/evenkeel-os-update-helper /usr/libexec/evenkeel-os-update-helper
/usr/libexec/evenkeel-os-update-helper failed-parts </dev/null || fail "the System Update helper does not run"
install -Dm644 /ctx/evenkeel-os-update.desktop /usr/share/applications/evenkeel-os-update.desktop
# Install Package File: .rpm and .deb apps go into Fedora and Ubuntu boxes; reading Windows programs needs pefile.
dnf5 -y install msitools python3-pefile
install -Dm755 /ctx/evenkeel-os-packages /usr/bin/evenkeel-os-packages
install -d /usr/lib/evenkeel-os/evenkeel_os_packages
install -m644 /ctx/evenkeel_os_packages/*.py /usr/lib/evenkeel-os/evenkeel_os_packages/
# Its root helpers (hardware rules, VPNs) go in first: its parts read their rules and lists from them.
install -Dm755 /ctx/evenkeel-os-hwrules /usr/libexec/evenkeel-os-hwrules
install -Dm755 /ctx/evenkeel-os-vpn /usr/libexec/evenkeel-os-vpn
python3 -I /ctx/check-modules-load.py packages || fail "Install Package File's parts do not load"
# Starts box apps from Show Apps and stops them on Quit.
install -Dm755 /ctx/evenkeel-os-box-run /usr/libexec/evenkeel-os-box-run
install -Dm644 /ctx/io.github.ctsdownloads.evenkeel-os.hwrules.policy /usr/share/polkit-1/actions/io.github.ctsdownloads.evenkeel-os.hwrules.policy
# Get a VPN: Mullvad, Proton, IVPN and NordVPN from their companies' own download sources, signed by pinned keys.
install -Dm644 -t /usr/share/evenkeel-os /ctx/vpns.json /ctx/branding/layout-{current,windows}.png
install -Dm644 -t /usr/share/evenkeel-os/vpn-keys /ctx/vpn-keys/*.asc
install -Dm644 /ctx/io.github.ctsdownloads.evenkeel-os.vpn.policy \
  /usr/share/polkit-1/actions/io.github.ctsdownloads.evenkeel-os.vpn.policy
gpg_home python3 -I /ctx/check-vpns.py || fail 'Get a VPN is not set up right'
# Webcam Control for Brave and Chrome, packed and signed before the build; off until its switch turns it on.
install -Dm644 -t /usr/lib/evenkeel-os /ctx/evenkeel_os_webcam.py
for f in webcam-control.crx update.xml; do
  [ -s "/ctx/webcam-control-packed/$f" ] || fail "Webcam Control isn't packed: run build_files/pack-webcam-control.py"
  install -Dm644 "/ctx/webcam-control-packed/$f" "/usr/share/evenkeel-os/webcam-control/$f"
done
install -Dm644 /ctx/evenkeel-os-webcam-control.service /usr/lib/systemd/system/evenkeel-os-webcam-control.service
ln -sfn ../evenkeel-os-webcam-control.service \
  /usr/lib/systemd/system/multi-user.target.wants/evenkeel-os-webcam-control.service
[ -f /usr/lib/systemd/system/multi-user.target.wants/evenkeel-os-webcam-control.service ] \
  || fail "Webcam Control isn't copied to /etc at every start"
! grep -rqs webcam-control /etc/brave /etc/opt/chrome || fail "Webcam Control is turned on in the image; only its switch may"
# Apps added to the system by name (VPNs, codecs) are checked daily for newer versions in their download sources.
install -Dm755 /ctx/evenkeel-os-app-updates /usr/libexec/evenkeel-os-app-updates
install -Dm644 /ctx/evenkeel-os-app-updates.service /usr/lib/systemd/system/evenkeel-os-app-updates.service
install -Dm644 /ctx/evenkeel-os-app-updates.timer /usr/lib/systemd/system/evenkeel-os-app-updates.timer
# A newly picked language: Flatpak apps get its translations within minutes, not at the next daily update.
install -Dm755 /ctx/evenkeel-os-flatpak-languages /usr/libexec/evenkeel-os-flatpak-languages
install -Dm644 -t /usr/lib/systemd/system \
  /ctx/evenkeel-os-flatpak-languages.service /ctx/evenkeel-os-flatpak-languages.timer \
  /ctx/evenkeel-os-flatpak-languages.path
# Dates, times and month names follow the account's language after a change.
install -Dm755 /ctx/evenkeel-os-language-follow /usr/libexec/evenkeel-os-language-follow
user_unit graphical-session.target evenkeel-os-language-follow.service
user_unit graphical-session-pre.target evenkeel-os-bazaar-language.service
# The start menu's button and icons grow with the text size, as the rest of the desktop does.
install -Dm755 /ctx/evenkeel-os-text-size /usr/libexec/evenkeel-os-text-size
user_unit graphical-session.target evenkeel-os-text-size.service
# Wheelhouse, with a root helper for the jobs that change the system.
install -Dm755 /ctx/evenkeel-os-tools /usr/bin/evenkeel-os-tools
python3 -I /ctx/check-modules-load.py jobs || fail "Wheelhouse's jobs do not load"
install -Dm755 /ctx/evenkeel-os-tools-admin /usr/libexec/evenkeel-os-tools-admin
install -Dm644 /ctx/io.github.ctsdownloads.evenkeel-os.tools.policy /usr/share/polkit-1/actions/io.github.ctsdownloads.evenkeel-os.tools.policy
# The trusted certificate list follows Fedora's at every start, even after a certificate was added.
install -Dm644 /ctx/evenkeel-os-ca-trust.service /usr/lib/systemd/system/evenkeel-os-ca-trust.service
ln -sfn ../evenkeel-os-ca-trust.service /usr/lib/systemd/system/multi-user.target.wants/evenkeel-os-ca-trust.service
[ -f /usr/lib/systemd/system/multi-user.target.wants/evenkeel-os-ca-trust.service ] && [ -x /usr/bin/update-ca-trust ] \
  || fail "the trusted certificate list isn't rebuilt at every start"
# Harmless Wheelhouse jobs need no password for an admin at the computer.
install -Dm755 /ctx/evenkeel-os-tools-safe /usr/libexec/evenkeel-os-tools-safe
# Automatic updates pause for 3 days after an undo; System Update itself is never paused.
install -Dm755 /ctx/evenkeel-os-updates-pause-check /usr/libexec/evenkeel-os-updates-pause-check
install -Dm644 /ctx/50-evenkeel-os-pause.conf /usr/lib/systemd/system/uupd.service.d/50-evenkeel-os-pause.conf
grep -qx 'ExecCondition=/usr/libexec/evenkeel-os-updates-pause-check' /usr/lib/systemd/system/uupd.service.d/50-evenkeel-os-pause.conf || fail "automatic updates do not check for a pause"
# uupd sends every pop-up through machinectl, which its automatic run can't reach: no pop-ups.
install -Dm644 /ctx/51-evenkeel-os-quiet.conf /usr/lib/systemd/system/uupd.service.d/51-evenkeel-os-quiet.conf
grep -qx 'InaccessiblePaths=-/usr/bin/machinectl' /usr/lib/systemd/system/uupd.service.d/51-evenkeel-os-quiet.conf \
  || fail "automatic updates can still make pop-ups"
if [ "$(grep -aoc notify-send /usr/bin/uupd)" != 1 ] || [ "$(grep -aoc /usr/bin/machinectl /usr/bin/uupd)" != 1 ] \
  || grep -aqE 'org\.freedesktop\.Notifications|systemd-run' /usr/bin/uupd; then
  fail "uupd's program changed how it names notify-send or machinectl; check that every pop-up still goes through machinectl"
fi
# A note after 3 days of failures: a timer looks while one is noted, and uupd's own words tell when an update worked.
install -Dm755 /ctx/evenkeel-os-updates-stuck /usr/libexec/evenkeel-os-updates-stuck
install -Dm644 -t /usr/lib/systemd/system /ctx/evenkeel-os-updates-stuck.service /ctx/evenkeel-os-updates-stuck.timer
worked=$(python3 -I /ctx/build-values.py update-worked)
grep -aqF "$worked" /usr/bin/uupd || fail "uupd no longer says when an update worked"
# What updated in Wheelhouse: each updater notes what was installed before and after it, and each start its version.
install -Dm755 /ctx/evenkeel-os-update-history /usr/libexec/evenkeel-os-update-history
install -Dm644 -t /usr/lib/systemd/system /ctx/evenkeel-os-update-history.service /ctx/evenkeel-os-update-history@.service
ln -sfn ../evenkeel-os-update-history.service \
  /usr/lib/systemd/system/multi-user.target.wants/evenkeel-os-update-history.service
mapfile -t updaters < <(python3 -I /ctx/build-values.py updaters)
[ "${#updaters[@]}" = 3 ] || fail "the updaters that note what they changed couldn't be read"
for u in "${updaters[@]}"; do
  [ -f "/usr/lib/systemd/system/$u.service" ] || fail "$u.service is missing, so What updated would not list its updates"
  install -Dm644 /ctx/52-evenkeel-os-history.conf "/usr/lib/systemd/system/$u.service.d/52-evenkeel-os-history.conf"
done
[ "$(ls /usr/lib/systemd/system/uupd-manual.service.d)" = 52-evenkeel-os-history.conf ] \
  || fail "System Update's own run has another drop-in; check it is not paused"
pause=/var/lib/evenkeel-os/updates-paused-until
mkdir -p "${pause%/*}"
echo $(( $(date +%s) + 3600 )) > "$pause"
! /usr/libexec/evenkeel-os-updates-pause-check || fail "a pause does not stop automatic updates"
echo $(( $(date +%s) - 1 )) > "$pause"
/usr/libexec/evenkeel-os-updates-pause-check && [ ! -e "$pause" ] || fail "an ended pause is not cleared"
rmdir --ignore-fail-on-non-empty "${pause%/*}"
install -Dm644 /ctx/50-evenkeel-os.rules /usr/share/polkit-1/rules.d/50-evenkeel-os.rules
python3 -I /ctx/check-xml.py /ctx/io.github.ctsdownloads.evenkeel-os.tools.policy /ctx/io.github.ctsdownloads.evenkeel-os.codecs.policy \
  /ctx/io.github.ctsdownloads.evenkeel-os.vpn.policy \
  || fail "a Wheelhouse, codecs or VPN polkit policy is not valid XML"
# Keep the disk unlock note in step with the disk at every start.
install -Dm644 /ctx/evenkeel-os-disk-unlock-check.service /usr/lib/systemd/system/evenkeel-os-disk-unlock-check.service
systemctl enable evenkeel-os-disk-unlock-check.service
install -Dm644 /ctx/evenkeel-os-tools.desktop /usr/share/applications/evenkeel-os-tools.desktop
install -Dm644 -t /usr/share/icons/hicolor/scalable/apps /ctx/branding/evenkeel-os-wheelhouse.svg
install -Dm644 -t /usr/share/icons/hicolor/scalable/actions /ctx/branding/evenkeel-os-ships-wheel-symbolic.svg
gtk-update-icon-cache -f /usr/share/icons/hicolor
for icon in evenkeel-os-wheelhouse evenkeel-os-ships-wheel-symbolic net.nokyan.Resources; do
  grep -qa "$icon" /usr/share/icons/hicolor/icon-theme.cache || fail "The icon $icon isn't in the icon cache"
done
if ! { grep -qx "Icon=evenkeel-os-wheelhouse" /usr/share/applications/evenkeel-os-tools.desktop && grep -qx "Name=Wheelhouse" \
  /usr/share/applications/evenkeel-os-tools.desktop; }; then fail "Wheelhouse's launcher has the wrong name or icon"; fi
# The setup checklist opens once at a new user's first login.
install -Dm644 /ctx/evenkeel-os-setup-checklist.desktop /etc/xdg/autostart/evenkeel-os-setup-checklist.desktop
install -Dm644 /ctx/evenkeel-os-rolled-back.desktop /etc/xdg/autostart/evenkeel-os-rolled-back.desktop
# Change list for System Update (empty in local builds).
install -Dm644 /dev/null /usr/share/evenkeel-os/changes.txt
[ -f /ctx/changes.txt ] && install -Dm644 /ctx/changes.txt /usr/share/evenkeel-os/changes.txt
# Microphones start at 50%; fail if WirePlumber drops the setting.
install -Dm644 /ctx/60-evenkeel-os-mic.conf /usr/share/wireplumber/wireplumber.conf.d/60-evenkeel-os-mic.conf
grep -q 'device.routes.default-source-volume' /usr/share/wireplumber/wireplumber.conf || fail "WirePlumber no longer has device.routes.default-source-volume"
for c in fwupdmgr systemd-cryptenroll cryptsetup chattr flatpak podman gnome-control-center; do command -v "$c" >/dev/null || fail "Wheelhouse needs $c"; done
install -Dm644 /ctx/evenkeel-os-install-package.desktop /usr/share/applications/evenkeel-os-install-package.desktop
install -Dm644 /ctx/evenkeel-os-windows-program.desktop /usr/share/applications/evenkeel-os-windows-program.desktop
install -Dm644 /ctx/evenkeel-os-zoom-link.desktop /usr/share/applications/evenkeel-os-zoom-link.desktop
install -Dm644 /ctx/evenkeel-os-remove-apps.desktop /usr/share/applications/evenkeel-os-remove-apps.desktop
install -Dm644 /ctx/evenkeel-os-repair-boxes.desktop /usr/share/applications/evenkeel-os-repair-boxes.desktop
install -Dm644 /ctx/evenkeel-os-login-apps.desktop /usr/share/applications/evenkeel-os-login-apps.desktop
# At login, once: say when a package added to the system is ready.
install -Dm644 /ctx/evenkeel-os-packages-after-restart.desktop /etc/xdg/autostart/evenkeel-os-packages-after-restart.desktop
# Network safety: each network is Home, Work or a Public place (its firewall zone); a new one is a Public place.
for z in home work public; do install -Dm644 "/ctx/firewall/evenkeel-$z.xml" "/usr/lib/firewalld/zones/evenkeel-$z.xml"; done
firewall-offline-cmd --set-default-zone=evenkeel-public
# Let an app in, Open a port: what each place lets in beyond its own settings, and the list of apps to pick from.
install -Dm644 -t /usr/lib/evenkeel-os /ctx/evenkeel_os_letin.py
python3 -I /ctx/make-let-in-apps.py /usr/lib/evenkeel-os /ctx/let-in-checked.txt
# Once, on computers installed earlier: Work lets nothing in, like a Public place.
install -Dm644 /ctx/evenkeel-os-work-update.service /usr/lib/systemd/system/evenkeel-os-work-update.service
ln -sfn ../evenkeel-os-work-update.service \
  /usr/lib/systemd/system/multi-user.target.wants/evenkeel-os-work-update.service
# Look and feel: light and dark on a schedule and the wallpaper slideshow, applied at login and every 5 minutes.
install -Dm644 -t /usr/lib/evenkeel-os /ctx/evenkeel_os_appearance.py /ctx/evenkeel_os_yours.py
install -Dm755 /ctx/evenkeel-os-appearance /usr/bin/evenkeel-os-appearance
install -Dm644 -t /usr/lib/systemd/user /ctx/evenkeel-os-appearance.service
user_unit timers.target evenkeel-os-appearance.timer
install -Dm644 /ctx/evenkeel-os-appearance.desktop /etc/xdg/autostart/evenkeel-os-appearance.desktop
python3 -I /ctx/check-appearance.py /usr/lib/evenkeel-os
install -Dm755 /ctx/evenkeel-os-network-ask /usr/libexec/evenkeel-os-network-ask
install -Dm644 /ctx/evenkeel-os-network-ask.desktop /etc/xdg/autostart/evenkeel-os-network-ask.desktop
python3 -I /ctx/check-network.py
# The Network safety switches run these.
for f in /usr/bin/firewall-cmd /usr/bin/cupsctl /usr/lib/systemd/system/sshd.service; do
  [ -e "$f" ] || fail "Network safety needs $f"
done
# Shared folders: Samba, found through Avahi (Macs, Linux) and wsdd (Windows); off until turned on.
dnf5 -y install avahi wsdd policycoreutils
install -Dm644 /ctx/samba/smb.conf /etc/samba/smb.conf
install -Dm644 /dev/null /etc/samba/evenkeel-shares.conf
install -Dm644 /ctx/firewall/evenkeel-sharing.xml /usr/lib/firewalld/services/evenkeel-sharing.xml
install -Dm644 /ctx/samba/wsdd-evenkeel-os.conf /usr/lib/systemd/system/wsdd.service.d/50-evenkeel-os.conf
install -Dm755 /ctx/samba/50-evenkeel-os-sharing /usr/lib/NetworkManager/dispatcher.d/50-evenkeel-os-sharing
install -Dm644 /ctx/evenkeel_os_sharing.py /usr/lib/evenkeel-os/evenkeel_os_sharing.py
for u in smb nmb wsdd; do
  if state=$(systemctl is-enabled "$u.service" 2>/dev/null) || [ "$state" != disabled ]; then
    fail "$u.service must be installed and start off (systemctl says: ${state:-nothing})"
  fi
done
for f in /usr/bin/smbpasswd /usr/bin/smbcontrol /usr/bin/testparm /usr/sbin/setsebool /usr/sbin/avahi-daemon \
         /usr/lib/systemd/system/smb.service /usr/lib/systemd/system/wsdd.service; do
  [ -e "$f" ] || fail "Shared folders needs $f"
done
python3 -I /ctx/check-sharing.py
# Boot options: kernel settings changed in Wheelhouse, through rpm-ostree.
install -Dm644 /ctx/evenkeel_os_bootopts.py /usr/lib/evenkeel-os/evenkeel_os_bootopts.py
install -Dm755 /ctx/evenkeel-os-boot-options /usr/libexec/evenkeel-os-boot-options
python3 -I /ctx/check-boot-options.py
# GNOME never runs autostart entries that name a startup phase; fail if ours do.
if grep -l '^X-GNOME-Autostart-Phase=' /etc/xdg/autostart/evenkeel-os-*.desktop 2>/dev/null; then
  fail "the autostart entries above name a GNOME startup phase, so they would never run at login"
fi
# Our default apps go in /etc/xdg; Fedora's gnome-mimeapps.list stays as is.
install -Dm644 /ctx/gnome-mimeapps.list /etc/xdg/gnome-mimeapps.list
grep -q '^text/plain=org.gnome.TextEditor.desktop$' /usr/share/applications/gnome-mimeapps.list || fail "Fedora's GNOME default apps file is missing or changed"
update-desktop-database /usr/share/applications
opens_in() {     # $1: the launcher; the rest: the file and link types it must open
  local app=$1 t
  shift
  for t in "$@"; do
    [[ "$(XDG_CURRENT_DESKTOP=GNOME gio mime "$t" | sed -n 1p)" == *"$app"* ]] || fail "$t does not open in $app"
  done
}
opens_in evenkeel-os-install-package.desktop application/x-rpm application/vnd.debian.binary-package
opens_in evenkeel-os-windows-program.desktop application/vnd.microsoft.portable-executable application/x-msi
opens_in evenkeel-os-zoom-link.desktop x-scheme-handler/zoommtg x-scheme-handler/zoomus
python3 -I /ctx/check-zoom-links.py || fail 'Zoom links do not turn into the right web addresses'
for c in distrobox podman flatpak rpm2archive pkexec zenity dnf5; do command -v "$c" >/dev/null || fail "$c is missing: Install Package File needs it"; done
# distrobox 1.8.2.5 wrote "ro:rslave", which podman rejects; 1.8.2.6 fixed it, so fail if it comes back.
if grep -qF ":ro\${rslave}" /usr/bin/distrobox-create; then
  fail 'distrobox-create writes "ro:rslave" again, which podman rejects'
fi
mkdir -p /tmp/pkgtest && (cd /tmp/pkgtest && dnf5 -q download gnome-mines openvpn solaar-udev fedora-repos-archive)
python3 -I /ctx/check-packages.py /tmp/pkgtest || fail 'Install Package File does not read packages correctly'
python3 -I /ctx/check-printer-drivers.py /usr/lib/evenkeel-os || fail 'printer drivers are not recognized'
python3 -I /ctx/check-flatpak-places.py /usr/lib/evenkeel-os/evenkeel_os_packages /usr/bin /usr/libexec \
  || fail 'a flatpak install or uninstall does not say where it goes'
rm -rf /tmp/pkgtest
# Windows Program: an .exe or .msi offers a Linux replacement, from a list made fresh each build.
mkdir -p /tmp/winlist /usr/share/evenkeel-os
# ArtCraft apps install only when signed by ArtCraft's release key, pinned here by its fingerprint.
gpg_home gpg --batch --quiet --dearmor -o /usr/share/evenkeel-os/artcraft-keyring.gpg /ctx/artcraft-release-key.asc
gpg_home gpg --batch --show-keys --with-colons /usr/share/evenkeel-os/artcraft-keyring.gpg \
  | grep -qx "fpr:::::::::$(python3 -I /ctx/build-values.py artcraft-fingerprint):" \
  || fail "the ArtCraft release key is not the pinned one"
# The workflow downloads these (keeping the last copy if a site is down); a local build downloads them here.
data=/ctx/windows-data
[ -d "$data" ] || { data=/tmp/winlist/data; /ctx/fetch-windows-data.sh "$data"; }
python3 -I -m zipfile -e "$data/source.msix" /tmp/winlist/msix
python3 -I /ctx/make-windows-list.py /tmp/winlist/msix/Public/index.db "$data/flathub.xml.gz" \
  /usr/share/swcatalog/xml/fedora.xml.gz /ctx/windows-replacements.json \
  "$data/ubuntu-main.yml.gz" "$data/ubuntu-universe.yml.gz" /usr/share/evenkeel-os/windows-apps.json
python3 -I /ctx/check-windows-programs.py "$data" \
  || fail 'Windows Program does not read installers correctly'
rm -rf /tmp/winlist
# Services on by default, including after the first boot; the ones below are switched on where they are installed.
units=(tailscaled.service podman-auto-update.timer uupd.timer brew-setup.service evenkeel-os-app-updates.timer
       evenkeel-os-flatpak-languages.timer evenkeel-os-flatpak-languages.path evenkeel-os-updates-stuck.timer)
{ printf 'enable %s\n' "${units[@]}" evenkeel-os-codecs-setup.service evenkeel-os-flathub.service \
    evenkeel-os-flatpak-apps.service evenkeel-os-disk-unlock-check.service greenboot-healthcheck.service \
    greenboot-set-rollback-trigger.service
  echo 'disable flatpak-add-fedora-repos.service'; } > /usr/lib/systemd/system-preset/80-evenkeel-os.preset
systemctl enable "${units[@]}"
for u in "${units[@]}"; do [ "$(systemctl is-enabled "$u")" = enabled ] || fail "$u is not enabled"; done
bash /ctx/rebrand.sh
