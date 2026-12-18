# shellcheck shell=bash
# The desktop (fingerprint login, Flathub, codecs, wallpapers, icons, menus, login screen, Firefox), translations, checks.

# Fingerprint login on (Silverblue ships it off).
authselect enable-feature with-fingerprint
mkdir -p /usr/lib/systemd/system/fprintd.service.d
printf '[Install]\nWantedBy=graphical.target\n' > /usr/lib/systemd/system/fprintd.service.d/10-evenkeel-os-enable.conf
systemctl enable fprintd.service
if rpm -q fedora-flathub-remote >/dev/null 2>&1; then dnf5 -y remove fedora-flathub-remote; fi
install -Dm644 /ctx/flathub.flatpakrepo /usr/share/evenkeel-os/flathub.flatpakrepo
install -Dm644 /ctx/evenkeel-os-flathub.service /usr/lib/systemd/system/evenkeel-os-flathub.service
# Default apps from Flathub, installed on the first start with internet.
install -Dm644 -t /usr/share/evenkeel-os /ctx/flathub-apps.txt /ctx/flathub-app-changes.txt
[ -x /usr/bin/resources ] || fail "Resources (the task manager) isn't built into the image"
install -Dm755 /ctx/evenkeel-os-flathub-apps /usr/libexec/evenkeel-os-flathub-apps
systemctl disable flatpak-add-fedora-repos.service
install -Dm644 /ctx/evenkeel-os-flatpak-apps.service /usr/lib/systemd/system/evenkeel-os-flatpak-apps.service
install -Dm755 /ctx/evenkeel-os-codecs /usr/bin/evenkeel-os-codecs
ln -sf evenkeel-os-codecs /usr/bin/codecs
ln -sf evenkeel-os-codecs /usr/bin/install-codecs
install -Dm644 /ctx/evenkeel-os-codecs.desktop /usr/share/applications/evenkeel-os-codecs.desktop
install -Dm644 /ctx/evenkeel-os-codecs-lib.sh /usr/libexec/evenkeel-os-codecs-lib.sh
install -Dm755 /ctx/evenkeel-os-codecs-setup /usr/libexec/evenkeel-os-codecs-setup
install -Dm755 /ctx/evenkeel-os-codecs-admin /usr/libexec/evenkeel-os-codecs-admin
install -Dm755 /ctx/evenkeel-os-requested /usr/libexec/evenkeel-os-requested
install -Dm644 /ctx/io.github.ctsdownloads.evenkeel-os.codecs.policy /usr/share/polkit-1/actions/io.github.ctsdownloads.evenkeel-os.codecs.policy
# RPM Fusion for full codecs, copied in only when chosen; fail without its key.
install -Dm644 -t /usr/share/evenkeel-os /ctx/rpmfusion-free.repo /ctx/rpmfusion-free-updates.repo
[ -s "/usr/share/distribution-gpg-keys/rpmfusion/RPM-GPG-KEY-rpmfusion-free-fedora-$(rpm -E %fedora)" ] || fail 'the RPM Fusion signing key is missing'
# Test-run both codec swaps so a new Fedora can't ship them broken.
# shellcheck source=build_files/evenkeel-os-codecs-lib.sh
( . /ctx/evenkeel-os-codecs-lib.sh   # subshell: keeps its PATH and umask to itself
  keys_before=$(rpm -qa gpg-pubkey --qf '%{VERSION}\n')
  cp /usr/share/evenkeel-os/rpmfusion-free.repo /usr/share/evenkeel-os/rpmfusion-free-updates.repo /etc/yum.repos.d/
  swap_ok=1
  read -ra free_now <<< "$(present "${FREE[@]}")"
  dnf5 -y --setopt=tsflags=test --setopt=clean_requirements_on_remove=0 'do' \
    --action=remove "${free_now[@]}" \
    --action=install --from-repo=rpmfusion-free,rpmfusion-free-updates "${FULL[@]}" || swap_ok=0
  rm -f /etc/yum.repos.d/rpmfusion-free.repo /etc/yum.repos.d/rpmfusion-free-updates.repo
  # Same test for Web video only.
  web_ok=1
  rpm -q "$STAND_IN" >/dev/null && dnf5 -y --setopt=tsflags=test 'do' --action=remove "$STAND_IN" --action=install "${WEB[@]}" \
    || web_ok=0
  for k in $(rpm -qa gpg-pubkey --qf '%{VERSION}\n'); do
    grep -qx "$k" <<<"$keys_before" || rpmkeys --delete "$k"
  done
  [ "$swap_ok" = 1 ] || fail "RPM Fusion's codecs do not install on Fedora $(rpm -E %fedora) yet, so \"Everything\" would fail for users. Wait for RPM Fusion, then rebuild."
  [ "$web_ok" = 1 ] || fail "Cisco's OpenH264 does not install in place of $STAND_IN, so \"Web video only\" would fail for users" )
install -Dm644 /ctx/evenkeel-os-codecs-setup.service /usr/lib/systemd/system/evenkeel-os-codecs-setup.service
systemctl enable evenkeel-os-flathub.service evenkeel-os-flatpak-apps.service evenkeel-os-codecs-setup.service
# Wallpapers: 7, each with a day and a night picture; the default is Main (sorts after Fedora's overrides).
install -Dm644 /ctx/branding/wallpaper.png /usr/share/backgrounds/evenkeel-os/wallpaper.png  # the default before Nov 16, 2026
install -Dm644 -t /usr/share/backgrounds/evenkeel-os /ctx/branding/wallpapers/*.jpg
install -Dm644 /ctx/branding/evenkeel-os.xml /usr/share/gnome-background-properties/evenkeel-os.xml
while IFS= read -r f; do
  [ -s "$f" ] || fail "Settings lists the wallpaper $f, which is missing"
done < <(grep -o '/usr/share/backgrounds/[^<]*' /usr/share/gnome-background-properties/evenkeel-os.xml)
[ "$(grep -c '<filename-dark>' /usr/share/gnome-background-properties/evenkeel-os.xml)" = 7 ] \
  || fail "not every wallpaper has a night picture for dark mode"
# New users' picture: the logo (AccountsService uses ~/.face); also offered in Settings, Users.
install -Dm644 /ctx/branding/evenkeel-os-user-picture.png /etc/skel/.face
install -Dm644 /ctx/branding/evenkeel-os-user-picture.png /usr/share/pixmaps/faces/evenkeel-os.png
# Lock screen password box in the accent color (one added rule; the tools are only needed while building).
dnf5 -y install glib2-devel
bash /ctx/evenkeel-os-shell-theme.sh
dnf5 -y remove glib2-devel
install -Dm644 /ctx/branding/zz-evenkeel-os-background.gschema.override /usr/share/glib-2.0/schemas/zz-evenkeel-os-background.gschema.override
install -Dm644 -t /usr/share/glib-2.0/schemas /ctx/zz-evenkeel-os-{windows,no-tour,desktop,login}.gschema.override
install -Dm644 /ctx/branding/evenkeel-os-gdm-logo.png /usr/share/pixmaps/evenkeel-os-gdm-logo.png
schemas
got=$(GSETTINGS_BACKEND=memory gsettings get org.gnome.desktop.background picture-uri)
[ "$got" = "'file:///usr/share/backgrounds/evenkeel-os/main-day.jpg'" ] || fail "the default wallpaper is $got, not the EvenKeelOS one"
got=$(GSETTINGS_BACKEND=memory gsettings get org.gnome.desktop.background picture-uri-dark)
[ "$got" = "'file:///usr/share/backgrounds/evenkeel-os/main-night.jpg'" ] || fail "the default dark-mode wallpaper is $got, not the EvenKeelOS one"
got=$(GSETTINGS_BACKEND=memory gsettings get org.gnome.desktop.wm.preferences button-layout)
[ "$got" = "'appmenu:minimize,maximize,close'" ] || fail "windows have no minimize button by default ($got)"
got=$(GSETTINGS_BACKEND=memory gsettings get org.gnome.shell welcome-dialog-last-shown-version)
[ "$got" = "'4294967295'" ] || fail "GNOME's welcome popup would still open at first login ($got)"
for a in $(GSETTINGS_BACKEND=memory gsettings get org.gnome.shell favorite-apps | tr -d "[],'"); do
  [ -s "/usr/share/applications/$a" ] || fail "the dock lists $a, which is not installed"
done
rpm -q gnome-tour >/dev/null 2>&1 && fail "GNOME's tour app is still installed"
[ "$(. /usr/lib/os-release; echo "$PRETTY_NAME")" = "EvenKeelOS" ] || fail "the system's display name is not EvenKeelOS"
got=$(GSETTINGS_BACKEND=memory gsettings get org.gnome.desktop.interface enable-hot-corners)
[ "$got" = "false" ] || fail "the hot corner is still on by default ($got)"
got=$(GSETTINGS_BACKEND=memory gsettings get org.gnome.desktop.interface accent-color)
[ "$got" = "'teal'" ] || fail "the default accent color is $got, not teal"
got=$(GSETTINGS_BACKEND=memory gsettings get org.gnome.desktop.interface show-battery-percentage)
[ "$got" = "true" ] || fail "the battery percentage is not shown by default ($got)"
got=$(GSETTINGS_BACKEND=memory gsettings get org.gnome.login-screen logo)
[ "$got" = "'/usr/share/pixmaps/evenkeel-os-gdm-logo.png'" ] && [ -s /usr/share/pixmaps/evenkeel-os-gdm-logo.png ] || fail "the login screen does not show the EvenKeelOS logo ($got)"

# Folder icons in the accent color (teal by default): Adwaita Colors at a pinned commit.
git clone --quiet https://github.com/dpejoh/Adwaita-colors /tmp/adwaita-colors
git -C /tmp/adwaita-colors -c advice.detachedHead=false checkout --quiet 7d838af258da4ca05040760301d05140aa858145
[ "$(git -C /tmp/adwaita-colors rev-parse HEAD)" = 7d838af258da4ca05040760301d05140aa858145 ] \
  || fail "Adwaita Colors is not at the pinned commit"
/tmp/adwaita-colors/setup -i -p /usr/share/icons blue teal green yellow orange red pink purple slate
install -Dm644 /tmp/adwaita-colors/LICENSE /usr/share/licenses/adwaita-colors/LICENSE
rm -rf /tmp/adwaita-colors
install -Dm755 /ctx/evenkeel-os-accent-icons /usr/libexec/evenkeel-os-accent-icons
install -Dm644 /ctx/evenkeel-os-accent-icons.desktop /etc/xdg/autostart/evenkeel-os-accent-icons.desktop
bash /ctx/check-accent-icons.sh

# Logo Menu, sha256-checked; its own schemas/ folder must go or it fails to load.
extension() {     # $1: uuid, $2: its schema file
  local dir=/usr/share/gnome-shell/extensions/$1
  install -d "$dir"
  extension_zip "$1" "$dir"
  chmod -R u=rwX,go=rX "$dir"
  install -Dm644 "$dir/schemas/$2" "/usr/share/glib-2.0/schemas/$2"
  rm -r "$dir/schemas"
}
extension logomenu@aryan_k org.gnome.shell.extensions.logo-menu.gschema.xml
# Wheelhouse in place of Extensions; Logo Menu has no setting for its entries. Fails if its menu code changes.
python3 -I /ctx/patch-extensions.py logo-menu /usr/share/gnome-shell/extensions/logomenu@aryan_k/extension.js
grep -qF "new MenuItem('Wheelhouse'," /usr/share/gnome-shell/extensions/logomenu@aryan_k/extension.js \
  || fail 'the Logo Menu has no Wheelhouse entry'
gnome_shell=$(rpm -q --qf '%{VERSION}' gnome-shell | cut -d. -f1)
grep -q "\"$gnome_shell\"" /usr/share/gnome-shell/extensions/logomenu@aryan_k/metadata.json || fail "Logo Menu does not support GNOME $gnome_shell"
install -Dm644 /ctx/branding/logo-EvenKeel-mark.svg /usr/share/evenkeel-os/logo-menu-icon.svg
install -Dm644 /ctx/evenkeel-os-logo-menu.dconf /etc/dconf/db/distro.d/50-evenkeel-os-logo-menu
if ! { command -v bazaar >/dev/null && command -v ghostty >/dev/null; }; then fail "Logo Menu's software center (bazaar) or terminal (ghostty) is missing"; fi

# Windows-style layout: Dash to Panel (from Fedora's build archive, signature checked) and ArcMenu, at locked versions.
read -r _ d2p < <(locked fedora gnome-shell-extension-dash-to-panel)
key=$(gpg_home gpg --batch --show-keys --with-colons "/usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-$(rpm -E %fedora)-primary" \
  | awk -F: '/^fpr/ {print tolower(substr($10, 33)); exit}')
[[ $key =~ ^[0-9a-f]{8}$ ]] || fail "can't read the Fedora signing key's id (got '$key')"
curl -fsSL --retry 3 -o /tmp/dash-to-panel.rpm "https://kojipkgs.fedoraproject.org/packages/\
gnome-shell-extension-dash-to-panel/${d2p%-*}/${d2p##*-}/data/signed/$key/noarch/gnome-shell-extension-dash-to-panel-$d2p.noarch.rpm"
rpmkeys --import "/usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-$(rpm -E %fedora)-primary"
rpmkeys --checksig /tmp/dash-to-panel.rpm | grep -q 'signatures OK' \
  || fail "Dash to Panel does not carry Fedora's signature"
dnf5 -y install /tmp/dash-to-panel.rpm
rm /tmp/dash-to-panel.rpm
[ "$(rpm -q --qf '%{VERSION}-%{RELEASE}' gnome-shell-extension-dash-to-panel)" = "$d2p" ] || locked_failed "Dash to Panel"
extension arcmenu@arcmenu.com org.gnome.shell.extensions.arcmenu.gschema.xml
# ArcMenu's user picture and Back arrow grow with the icons whose size setting they share. Fails if that code changes.
python3 -I /ctx/patch-extensions.py arcmenu /usr/share/gnome-shell/extensions/arcmenu@arcmenu.com/menuWidgets.js
grep -qF 'iconSizeSetting * 2 : USER_AVATAR_SIZE' /usr/share/gnome-shell/extensions/arcmenu@arcmenu.com/menuWidgets.js \
  || fail "ArcMenu's user picture doesn't follow the text size"
schemas
for e in arcmenu@arcmenu.com dash-to-panel@jderose9.github.com; do
  grep -q "\"$gnome_shell\"" "/usr/share/gnome-shell/extensions/$e/metadata.json" || fail "$e does not support GNOME $gnome_shell"
done
install -Dm644 /ctx/evenkeel-os-windows-layout.dconf /etc/dconf/db/distro.d/50-evenkeel-os-windows-layout
install -Dm755 /ctx/evenkeel-os-layout /usr/bin/evenkeel-os-layout

# Wheelhouse in Show Apps' Utilities folder; the other tools' launchers are hidden but still open their files.
install -Dm644 /ctx/evenkeel-os-app-folders.dconf /etc/dconf/db/distro.d/50-evenkeel-os-app-folders
dconf update
HOME=/tmp dconf read /org/gnome/desktop/app-folders/folders/Utilities/apps | grep -q "'evenkeel-os-tools.desktop'" \
  || fail "Wheelhouse is not in the Utilities folder"
for folder in Utilities System; do
  apps=$(HOME=/tmp dconf read "/org/gnome/desktop/app-folders/folders/$folder/apps" | tr -d "[],'")
  [ -n "$apps" ] || fail "the $folder folder has no apps"
  for a in $apps; do
    [ -f "/usr/share/applications/$a" ] || fail "the $folder folder names $a, which the image doesn't have"
  done
done
for a in evenkeel-os-update evenkeel-os-install-package evenkeel-os-remove-apps evenkeel-os-repair-boxes \
         evenkeel-os-login-apps evenkeel-os-codecs; do
  grep -qx 'NoDisplay=true' "/usr/share/applications/$a.desktop" \
    || fail "$a still shows in Show Apps; it belongs inside Wheelhouse"
done
# Expert tools (and Extensions, where one switch can turn off the start menu) stay installed but out of Show Apps.
sed -i -e '/^NoDisplay=/d' -e '/^\[Desktop Entry\]/a NoDisplay=true' \
  /usr/share/applications/{firewall-config,htop,nvtop,input-remapper-gtk,org.gnome.tweaks,org.gnome.Extensions}.desktop
install -Dm644 -t /usr/lib/evenkeel-os /ctx/evenkeel_os_dialogs.py /ctx/evenkeel_os_panel*.py /ctx/evenkeel_os_window_*.py \
  /ctx/evenkeel_os_home.py /ctx/evenkeel_os_tiles.py /ctx/evenkeel_os_answers.py /ctx/evenkeel_os_gtk.py /ctx/evenkeel_os_*_page.py
# The EvenKeelOS guide in Wheelhouse, Help; New to EvenKeelOS? at login after the setup checklist until ticked.
install -Dm644 /ctx/evenkeel_os_guide.py /usr/lib/evenkeel-os/evenkeel_os_guide.py
install -Dm644 /ctx/evenkeel-os-guide.desktop /etc/xdg/autostart/evenkeel-os-guide.desktop
python3 -I /ctx/check-panel.py \
  || fail 'the Wheelhouse window is missing a tool, an icon or a command'
# The login screen reads its settings through the gdm profile; nothing there may undo the teal accent.
got=$(HOME=/tmp DCONF_PROFILE=gdm gsettings get org.gnome.desktop.interface accent-color)
[ "$got" = "'teal'" ] || fail "the login screen's accent color is $got, not teal"
# Check Logo Menu's defaults through its schema (path has a capital L).
defaults() {      # $1: whose defaults; the rest: "schema key value", read through dconf
  local what=$1 k schema key want got
  shift
  for k in "$@"; do
    read -r schema key want <<<"$k"
    got=$(HOME=/tmp gsettings get "$schema" "$key")
    [ "$got" = "$want" ] || fail "$what default $schema $key is $got, not $want"
  done
}
defaults "Logo Menu" "org.gnome.shell enabled-extensions ['logomenu@aryan_k']" \
         "org.gnome.shell.extensions.logo-menu menu-button-software-center 'bazaar'" \
         "org.gnome.shell.extensions.logo-menu menu-button-terminal 'ghostty'" \
         "org.gnome.shell.extensions.logo-menu menu-button-system-monitor 'resources'" \
         "org.gnome.shell.extensions.logo-menu use-custom-icon true" \
         "org.gnome.shell.extensions.logo-menu custom-icon-path '/usr/share/evenkeel-os/logo-menu-icon.svg'" \
         "org.gnome.shell.extensions.logo-menu show-activities-button false" \
         "org.gnome.shell.extensions.logo-menu hide-forcequit true"

# Check the Windows-style layout defaults and the switch.
defaults "Windows layout" "org.gnome.shell.extensions.arcmenu menu-layout 'arcmenu'" \
         "org.gnome.shell.extensions.arcmenu default-menu-view 'Categories_List'" \
         "org.gnome.shell.extensions.arcmenu menu-button-icon '/usr/share/evenkeel-os/logo-menu-icon.svg'" \
         "org.gnome.shell.extensions.arcmenu update-notifier-enabled false" \
         "org.gnome.shell.extensions.dash-to-panel stockgs-keep-top-panel false" \
         "org.gnome.shell.extensions.dash-to-panel hide-overview-on-startup true"
HOME=/tmp gsettings get org.gnome.shell.extensions.dash-to-panel panel-element-positions | grep -q '"showAppsButton","visible":false' || fail "the bottom bar would show its own app-grid button"
shortcuts=$(HOME=/tmp gsettings get org.gnome.shell.extensions.arcmenu application-shortcuts | grep -o "'[^']*[.]desktop'" | tr -d "'")
[ "$(wc -w <<<"$shortcuts")" = 3 ] || fail "the start menu does not have its three shortcuts"
for a in $shortcuts; do
  [ -s "/usr/share/applications/$a" ] || fail "the start menu lists $a, which is not installed"
done
t=$(mktemp -d)
HOME=$t GSETTINGS_BACKEND=keyfile evenkeel-os-layout windows
[ "$(HOME=$t GSETTINGS_BACKEND=keyfile evenkeel-os-layout)" = windows ] || fail "evenkeel-os-layout does not switch to the Windows layout"
HOME=$t GSETTINGS_BACKEND=keyfile evenkeel-os-layout current
[ "$(HOME=$t GSETTINGS_BACKEND=keyfile evenkeel-os-layout)" = current ] || fail "evenkeel-os-layout does not switch back"
echo 1 | HOME=$t GSETTINGS_BACKEND=keyfile evenkeel-os-tools layout >/dev/null
[ "$(HOME=$t GSETTINGS_BACKEND=keyfile evenkeel-os-layout)" = windows ] || fail "Wheelhouse's Desktop layout does not switch the layout"
rm -rf "$t"

# Keep tuned from running bootc on every power-mode switch.
install -Dm644 /ctx/evenkeel-os-no-bootc.tuned.conf /usr/lib/tuned/profiles/evenkeel-os-no-bootc/tuned.conf
printf '%s\n' evenkeel-os-no-bootc > /etc/tuned/post_loaded_profile
python3 -I /ctx/check-tuned.py

authselect current | grep -qw with-fingerprint || fail "authselect does not have with-fingerprint, so GNOME would not offer fingerprint login"
grep -qw pam_fprintd.so /etc/pam.d/system-auth || fail "pam_fprintd is not in the PAM stack, so fingerprint would not be used"
[ "$(systemctl is-enabled fprintd.service)" = enabled ] || fail "fprintd is not enabled, so it would not be running at login"

# Firefox: Mozilla's home page and name, not Fedora's; fail if that changes.
ffprefs=/usr/lib64/firefox/browser/defaults/preferences/firefox-redhat-default-prefs.js
ffdist=/usr/lib64/firefox/distribution/distribution.ini
grep -q '^pref("browser.startup.homepage", *"https://start.fedoraproject.org/");' "$ffprefs" || fail "Firefox's Fedora home page setting was not found"
grep -q '^pref("browser.newtabpage.pinned",' "$ffprefs" || fail "Firefox's Fedora tile setting was not found"
sed -i -e 's|^pref("browser.startup.homepage", *"https://start.fedoraproject.org/");|pref("browser.startup.homepage", "about:home");|' \
       -e 's|^pref("browser.newtabpage.pinned",.*|pref("browser.newtabpage.pinned", "[]");|' "$ffprefs"
grep -q '^about=Mozilla Firefox for Fedora$' "$ffdist" || fail "Firefox's About text was not found"
sed -i 's/^about=Mozilla Firefox for Fedora$/about=Mozilla Firefox/' "$ffdist"
grep -qi 'fedoraproject' "$ffprefs" && fail "Firefox still points at Fedora's pages"
grep -qi '^about=.*fedora' "$ffdist" && fail "Firefox's About window still says Fedora"

# fastfetch shows the EvenKeelOS logo.
install -Dm644 /ctx/fastfetch-logo.txt /usr/share/evenkeel-os/fastfetch-logo.txt
install -Dm644 /ctx/fastfetch-config.jsonc /etc/xdg/fastfetch/config.jsonc
out=$(HOME=/tmp fastfetch --pipe false -s OS 2>&1)
if ! { printf '%s' "$out" | grep -qF '_____________________' && printf '%s' "$out" | grep -qF 'EvenKeelOS'; }; then
  fail "fastfetch does not show the EvenKeelOS logo: $(head -5 <<<"$out")"
fi

# EvenKeelOS's own translations (po/): message files, plus the translated names in its launchers and password prompts.
while read -r lang; do
  install -d "/usr/share/locale/$lang/LC_MESSAGES"
  msgfmt -c -o "/usr/share/locale/$lang/LC_MESSAGES/evenkeel-os.mo" "/ctx/po/$lang.po"
done < /ctx/po/LINGUAS
for f in /usr/share/applications/evenkeel-os-*.desktop /etc/xdg/autostart/evenkeel-os-*.desktop; do
  msgfmt --desktop -d /ctx/po --template="$f" -o "$f.new"
  mv "$f.new" "$f"
done
for f in /usr/share/polkit-1/actions/io.github.ctsdownloads.evenkeel-os.*.policy; do
  GETTEXTDATADIRS=/ctx/po msgfmt --xml -d /ctx/po --template="$f" -o "$f.new"
  mv "$f.new" "$f"
done
# Dash to Panel, ArcMenu, Logo Menu, Bazaar and Ghostty: their makers' translations, with ours filling the gaps.
bash /ctx/install-app-translations.sh /ctx/po
langs=$(grep -c . /ctx/po/LINGUAS)
shopt -s nullglob
mo=(/usr/share/locale/*/LC_MESSAGES/evenkeel-os.mo)
shopt -u nullglob
[ "${#mo[@]}" -eq "$langs" ] \
  || fail "not every language in po/LINGUAS has its messages"
grep -q '^Name\[de\]=' /usr/share/applications/evenkeel-os-tools.desktop \
  || fail "the launchers have no translated names"
grep -q 'xml:lang="de"' /usr/share/polkit-1/actions/io.github.ctsdownloads.evenkeel-os.tools.policy \
  || fail "the password prompts have no translated text"

# Updates must carry our signature.
NAME=evenkeel-os
install -Dm644 /ctx/$NAME.pub /etc/pki/containers/$NAME.pub
mkdir -p /etc/containers/registries.d
printf 'docker:\n  ghcr.io/ctsdownloads/%s:\n    use-sigstore-attachments: true\n' "$NAME" > /etc/containers/registries.d/$NAME.yaml
# Fedora 45 ships the default policy in /usr/share/containers; /etc overrides it.
[ -f /etc/containers/policy.json ] || cp /usr/share/containers/policy.json /etc/containers/policy.json
# Require our signature for our image; rpm-ostree refuses an accept-anything default.
jq --arg n "ghcr.io/ctsdownloads/$NAME" --arg k "/etc/pki/containers/$NAME.pub" '
  .default = [{"type":"reject"}]
  | reduce ("docker","docker-daemon","containers-storage","oci","oci-archive","dir","docker-archive","tarball","sif","atomic") as $t (.; .transports[$t][""] = [{"type":"insecureAcceptAnything"}])
  | .transports.docker[$n] = [{"type":"sigstoreSigned","keyPath":$k,"signedIdentity":{"type":"matchRepository"}}]
' /etc/containers/policy.json > /tmp/policy.json
mv /tmp/policy.json /etc/containers/policy.json
jq -e --arg n "ghcr.io/ctsdownloads/$NAME" '(.default | length == 1 and .[0].type == "reject") and (.transports.docker[$n][0].type == "sigstoreSigned") and (.transports.docker[""][0].type == "insecureAcceptAnything")' /etc/containers/policy.json > /dev/null || fail "the container policy is not what the signed rebase needs"

# Fedora ships shim twice; some firmware makes shim.efi an extra boot entry. bootupd and the USB use shimx64.efi.
rm -f /usr/lib/efi/shim/*/EFI/fedora/shim.efi
ls /usr/lib/efi/shim/*/EFI/fedora/shimx64.efi >/dev/null || fail "Fedora's signed shim is missing"
[ -z "$(ls /usr/lib/efi/shim/*/EFI/fedora/shim.efi 2>/dev/null)" ] || fail "the second shim (shim.efi) is still there"

# Every package not signed by Fedora's key is on the locked list, at exactly that version.
python3 -I /ctx/check-locked-versions.py /ctx/locked-versions.txt \
  "/usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-$(rpm -E %fedora)-primary"

# Root helpers refuse hostile input, and no-password permissions stay with the person at the computer.
python3 -I /ctx/check-root-helpers.py
python3 -I /ctx/check-polkit.py

# rpm-ostree's base package list matches the image, so the full codecs can remove packages installed here too.
{ rm -rf /usr/lib/sysimage/rpm-ostree-base-db && cp -al /usr/share/rpm /usr/lib/sysimage/rpm-ostree-base-db && [ "$(rpm -qa --dbpath /usr/lib/sysimage/rpm-ostree-base-db | sort)" = "$(rpm -qa | sort)" ]; } || fail "rpm-ostree's base package list does not match the image"
