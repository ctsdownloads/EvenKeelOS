#!/usr/bin/bash
# Builds Ghostty (the terminal) from its makers' signed source on Fedora's image, installed under /out for the image.
set -euo pipefail
# shellcheck source=build_files/locked.sh
. /ctx/locked.sh /ctx/locked-versions.txt
dnf5 -y install --setopt=install_weak_deps=False minisign git ncurses pandoc gettext gtk4-devel gtk4-layer-shell-devel \
  libadwaita-devel libglvnd-devel fontconfig-devel freetype-devel harfbuzz-devel bzip2-devel
cd /tmp
signed_file zig zig.tar.xz
signed_file ghostty ghostty.tar.gz
# Each file must also carry its makers' signature; the keys are the ones on ziglang.org and ghostty.org.
minisign -Vqm zig.tar.xz -P RWSGOq2NVecA2UPNdBUZykf1CCb147pkmdtYxgb3Ti+JO/wCYvhbAb/U
minisign -Vqm ghostty.tar.gz -P RWQlAjJC23149WL2sEpT/l0QKy7hMIFhYdQOFy0Z7z7PbneUgvlsnYcV
mkdir zig ghostty
tar -xJf zig.tar.xz -C zig --strip-components=1
tar -xzf ghostty.tar.gz -C ghostty --strip-components=1
cd ghostty
export ZIG_GLOBAL_CACHE_DIR=/tmp/zig-cache
# Git-hosted libraries via Fedora's git (Zig's git client fails on Codeberg here; arocc from its GitHub copy).
while read -r url; do
  repo=${url#git+}; repo=${repo%'#'*}
  [ "$repo" != https://codeberg.org/ziglang/arocc ] || repo=https://github.com/Vexu/arocc
  git init -q /tmp/dep
  for try in 1 2 3 4 5; do
    git -C /tmp/dep fetch -q --depth 1 "$repo" "${url##*'#'}" && break
    [ "$try" -lt 5 ] || { echo "ERROR: couldn't fetch $repo" >&2; exit 1; }
    sleep 10
  done
  git -C /tmp/dep checkout -q FETCH_HEAD
  rm -rf /tmp/dep/.git
  # Zig keeps it under its fingerprint; build.zig.zon.json must list that fingerprint, so it's the same library.
  hash=$(../zig/zig fetch /tmp/dep)
  grep -q "\"$hash\"" build.zig.zon.json || { echo "ERROR: $repo gave $hash, which Ghostty doesn't list" >&2; exit 1; }
  rm -rf /tmp/dep
done < <(grep '^git+' build.zig.zon.txt)
# Zig downloads the rest from Ghostty's server by fingerprint; fonts use Fedora's libraries, as GTK does.
read -r version _ < <(locked signed ghostty)      # the tarball has no git history to read it from
DESTDIR=/out ../zig/zig build --prefix /usr -Doptimize=ReleaseFast -Dcpu=baseline -Dversion-string="$version" \
  -Dpie=true -Demit-docs -fsys=fontconfig -fsys=freetype -fsys=harfbuzz
[ -x /out/usr/bin/ghostty ] || { echo "ERROR: Ghostty built, but /usr/bin/ghostty is missing" >&2; exit 1; }
about=$(/out/usr/bin/ghostty +version)
if ! { grep -qx "  - version: $version" <<<"$about" && grep -qx "  - channel: stable" <<<"$about"; }; then
  echo "ERROR: Ghostty doesn't call itself the stable $version release" >&2; exit 1
fi
# The image remakes these shared caches with every app in them; Ghostty's own copies would replace them.
rm -f /out/usr/share/icons/hicolor/icon-theme.cache /out/usr/share/applications/mimeinfo.cache
# Ghostty's library for other programs (nothing here uses it), and terminfo Fedora's ncurses-term already has.
rm -rf /out/usr/include /out/usr/lib/libghostty-vt* /out/usr/share/pkgconfig /out/usr/share/terminfo/g/ghostty
[ -f /out/usr/share/man/man1/ghostty.1 ] || { echo "ERROR: Ghostty's man page is missing" >&2; exit 1; }
