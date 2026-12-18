# shellcheck shell=bash
# Packages: Fedora's, spell check, Ghostty replacing Ptyxis, and uupd, Homebrew and Bazaar replacing GNOME Software.

# Toolbox and the RPM Fusion keys too: Silverblue shipped them, Fedora Remix GNOME doesn't.
dnf5 -y install firefox v4l-utils toolbox distribution-gpg-keys
xargs -a /ctx/bluefin-packages.txt dnf5 -y install
# Default apps from Fedora (default-apps.txt); fails if any is missing.
grep -v '^#' /ctx/default-apps.txt | xargs dnf5 -y install
# Spell check in every translated language that has a dictionary (spellcheck-packages.txt); fails if any is missing.
grep -v '^#' /ctx/spellcheck-packages.txt | xargs dnf5 -y install
grep -v '^#' /ctx/spellcheck-packages.txt | xargs rpm -q >/dev/null || fail "a spell-check dictionary is missing"
# The Tajik dictionary Fedora doesn't package (extra-dictionaries.txt), sha256-checked.
grep -v '^#' /ctx/extra-dictionaries.txt | while read -r file sha url; do
  curl -fsSL --retry 3 -o "/tmp/$file" "$url"
  [[ $url == *format=TEXT ]] && base64 -d "/tmp/$file" > "/tmp/$file.d" && mv "/tmp/$file.d" "/tmp/$file"
  echo "$sha  /tmp/$file" | sha256sum -c -
  case $file in *README.txt) dir=/usr/share/licenses/evenkeel-os-dictionaries ;; *) dir=/usr/share/hunspell ;; esac
  install -Dm644 "/tmp/$file" "$dir/$file" && rm "/tmp/$file"
done
for d in bs_BA tg_TG; do [ -f "/usr/share/hunspell/$d.dic" ] || fail "no $d spell check"; done
# Ghostty (built from source, copied in by the Containerfile) replaces Ptyxis; it needs Fedora's gtk4-layer-shell.
dnf5 -y install gtk4-layer-shell
! ldd /usr/bin/ghostty | grep 'not found' || fail "Ghostty needs a library the image doesn't have (above)"
dnf5 -y remove ptyxis
rpm -q ptyxis >/dev/null 2>&1 && fail "Ptyxis is still installed"
install -Dm644 /ctx/xdg-terminals.list /etc/xdg/xdg-terminals.list
[ -s /usr/share/applications/com.mitchellh.ghostty.desktop ] || fail "Ghostty's launcher is missing, so xdg-terminal-exec has no terminal"
for p in $(grep -v '^#' /ctx/default-apps.txt) firefox nautilus nautilus-python gnome-control-center orca; do
  rpm -q "$p" >/dev/null || fail "default app $p is not installed"
done
# uupd, Homebrew and Bazaar from Universal Blue; Bazaar replaces GNOME Software.
curl -fsSL --retry 3 "https://copr.fedorainfracloud.org/coprs/ublue-os/packages/repo/fedora-$(rpm -E %fedora)/ublue-os-packages-fedora-$(rpm -E %fedora).repo" -o /etc/yum.repos.d/ublue-os-packages.repo
mapfile -t pkgs < <(locked copr ublue-os/packages | tr ' ' -)
dnf5 -y install "${pkgs[@]}" || locked_failed "uupd, Homebrew, ujust or Bazaar"
rm -f /etc/yum.repos.d/ublue-os-packages.repo
dnf5 -y remove gnome-software gnome-software-rpm-ostree
# No GNOME tour (its Welcome popup would cover the setup checklist); no System Monitor, Resources replaces it.
dnf5 -y remove gnome-tour gnome-system-monitor
for p in gnome-software gnome-software-rpm-ostree; do rpm -q "$p" >/dev/null 2>&1 && fail "$p is still installed"; done
rpm -q bazaar >/dev/null || fail "Bazaar is not installed"
# Bazaar's Curated tab (EvenKeelOS's app picks under its banner), settings and hidden apps; this Bazaar reads them here.
for f in content main blocklist; do install -Dm644 "/ctx/bazaar-$f.yaml" "/usr/share/ublue-os/bazaar/$f.yaml"; done
install -Dm644 /ctx/branding/bazaar-banner-light.png /usr/share/evenkeel-os/bazaar/banner-light.png
install -Dm644 /ctx/branding/bazaar-banner-dark.png /usr/share/evenkeel-os/bazaar/banner-dark.png
for f in /usr/share/ublue-os/bazaar/{content,main,blocklist}.yaml /usr/share/evenkeel-os/bazaar/banner-{light,dark}.png; do
  [ -s "$f" ] || fail "Bazaar's settings are missing $f"
done
[ -f /usr/share/gnome-shell/search-providers/io.github.kolunmi.Bazaar.search-provider.ini ] && [ -f /usr/share/dbus-1/services/io.github.kolunmi.Bazaar.SearchProvider.service ] || fail "Bazaar's Super-search provider is missing"
command -v ujust >/dev/null || fail 'ujust is missing'
