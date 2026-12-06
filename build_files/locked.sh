# shellcheck shell=bash
# Reads locked-versions.txt; sourced by build.sh, build-resources.sh and app-texts.sh with its path.
LOCKED=$1

locked() {        # $1: kind, $2: source or name; each matching line's fields 3 and 4
  awk -v k="$1" -v n="$2" '$1 == k && ($2 == n || $3 == n) {print $3, $4}' "$LOCKED"
}

download() {      # $1: web address, $2: file; retries "not found" too, as servers sometimes answer that
  curl -fsSL --retry 5 --retry-all-errors --retry-delay 10 -o "$2" "$1" \
    || { echo "ERROR: couldn't download $1" >&2; return 1; }
}

extension_zip() { # $1: uuid, $2: folder; extensions.gnome.org's zip at its locked version, sha256-checked, unpacked
  local version sha zip
  read -r version sha < <(locked gnome-extension "$1")
  zip=$(mktemp)
  download "https://extensions.gnome.org/extension-data/${1//@/}.v$version.shell-extension.zip" "$zip"
  echo "$sha  $zip" | sha256sum -c --quiet -
  python3 -I -m zipfile -e "$zip" "$2"
  rm "$zip"
}
