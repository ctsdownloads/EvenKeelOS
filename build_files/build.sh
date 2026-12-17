#!/usr/bin/bash
set -ouex pipefail

fail() { echo "ERROR: $*"; exit 1; }

# Outside packages install at the exact versions in locked-versions.txt.
# shellcheck source=build_files/locked.sh
. /ctx/locked.sh /ctx/locked-versions.txt
locked_failed() { fail "$1 did not install at its locked version (see docs/building.md)"; }
user_unit() {     # $1: target; the rest: user units, on for every account from /usr (not /etc)
  local target=$1 u
  shift
  install -Dm644 -t /usr/lib/systemd/user "${@/#//ctx/}"
  mkdir -p "/usr/lib/systemd/user/$target.wants"
  for u in "$@"; do ln -sfn "../$u" "/usr/lib/systemd/user/$target.wants/$u"; done
}
gpg_home() {      # runs a command with a temporary gpg home folder: the image's /root doesn't exist during the build
  local home rc=0
  home=$(mktemp -d)
  GNUPGHOME=$home "$@" || rc=$?
  rm -rf "$home"
  return $rc
}
schemas() {       # grep finding nothing but deprecation notes is fine; a schema error still stops the build
  glib-compile-schemas /usr/share/glib-2.0/schemas 2>&1 | { grep -v 'deprecated' || [ $? -eq 1 ]; }
}

# The image, step by step (build-steps/): each step uses the helpers above.
# shellcheck source=build_files/build-steps/10-packages.sh
. /ctx/build-steps/10-packages.sh
# shellcheck source=build_files/build-steps/20-programs.sh
. /ctx/build-steps/20-programs.sh
# shellcheck source=build_files/build-steps/30-startup.sh
. /ctx/build-steps/30-startup.sh
# shellcheck source=build_files/build-steps/40-desktop.sh
. /ctx/build-steps/40-desktop.sh
