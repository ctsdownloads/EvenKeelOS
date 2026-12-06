#!/usr/bin/bash
# Builds Resources (the task manager) from its locked source on Fedora's image, installed under /out for the image.
set -euo pipefail
# shellcheck source=build_files/locked.sh
. /ctx/locked.sh /ctx/locked-versions.txt
read -r tag commit < <(locked release nokyan/resources) \
  || { echo "ERROR: no release line for nokyan/resources in locked-versions.txt" >&2; exit 1; }
dnf5 -y install --setopt=install_weak_deps=False \
  cargo rust gcc git meson gtk4-devel libadwaita-devel desktop-file-utils gettext
git clone --quiet --depth 1 --branch "$tag" https://github.com/nokyan/resources /tmp/resources
[ "$(git -C /tmp/resources rev-parse HEAD)" = "$commit" ] \
  || { echo "ERROR: Resources $tag is not the locked commit $commit" >&2; exit 1; }
meson setup /tmp/build /tmp/resources --prefix=/usr -Dprofile=default
meson compile -C /tmp/build
DESTDIR=/out meson install -C /tmp/build
# The image remakes these shared caches with every app in them; Resources' own copies would replace them.
rm -f /out/usr/share/glib-2.0/schemas/gschemas.compiled /out/usr/share/icons/hicolor/icon-theme.cache \
  /out/usr/share/applications/mimeinfo.cache
[ -x /out/usr/bin/resources ] || { echo "ERROR: Resources built, but /usr/bin/resources is missing" >&2; exit 1; }
