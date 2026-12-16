#!/usr/bin/bash
# Prints the installed kernel's version; removes a kernel folder an update left behind, if no package owns it.
set -euo pipefail
MODULES=/usr/lib/modules

kver=$(rpm -q --qf '%{VERSION}-%{RELEASE}.%{ARCH}\n' kernel-core) || { echo "ERROR: no kernel is installed" >&2; exit 1; }
[ "$(wc -l <<< "$kver")" = 1 ] || { echo "ERROR: expected exactly one installed kernel, found: ${kver//$'\n'/ }" >&2; exit 1; }
[ -d "$MODULES/$kver" ] || { echo "ERROR: the installed kernel $kver has no folder in $MODULES" >&2; exit 1; }

for dir in "$MODULES"/*/; do
  dir=${dir%/}
  [ "${dir##*/}" = "$kver" ] && continue
  while IFS= read -r -d '' file; do
    if rpm -qf "$file" >/dev/null 2>&1; then
      echo "ERROR: $dir is not the installed kernel's, but an installed package owns $file" >&2
      exit 1
    fi
  done < <(find "$dir" ! -type d -print0)
  echo "Removing $dir: a kernel update during the build left it behind" >&2
  rm -rf "$dir"
done
echo "$kver"
