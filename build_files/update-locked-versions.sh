#!/usr/bin/bash
# Daily version check: writes the newest versions into locked-versions.txt; run from the repo root with NOTES-FILE.
set -euo pipefail

lock=build_files/locked-versions.txt
notes=$1
fedora=$(build_files/fedora-version.sh)

# Newest version of each locked package, asked from Copr by Fedora's own package tool.
declare -A newest
newest_of() {    # the arguments go to dnf5 repoquery; each package's newest version-release goes into newest[]
  local found name version
  found=$(docker run --rm "quay.io/fedora/fedora:$fedora" dnf5 -q repoquery --latest-limit=1 --arch=x86_64,noarch \
    --qf '%{name} %{version}-%{release}\n' "$@")
  while read -r name version; do
    [ -n "$name" ] && newest[$name]=$version
  done <<< "$found"
}
mapfile -t projects < <(awk '$1 == "copr" {print $2}' "$lock" | sort -u)
for project in "${projects[@]}"; do
  mapfile -t names < <(awk -v p="$project" '$1 == "copr" && $2 == p {print $3}' "$lock")
  url="https://download.copr.fedorainfracloud.org/results/$project/fedora-$fedora-x86_64/"
  newest_of --disablerepo='*' --repofrompath="copr,$url" --enablerepo=copr "${names[@]}"
done

# Newest Fedora version of each locked Fedora package, and the GNOME version extensions must support.
mapfile -t fedora_names < <(awk '$1 == "fedora" {print $3}' "$lock")
newest_of gnome-shell "${fedora_names[@]}"
gnome=${newest[gnome-shell]%%.*}

: > "$notes"
new_lock=$(mktemp)
while IFS= read -r line; do
  read -r kind source name version _ <<< "$line"
  case $kind in
    copr) new=${newest[$name]:-}; label=$name; link="https://copr.fedorainfracloud.org/coprs/$source/package/$name/" ;;
    fedora) new=${newest[$name]:-}; label=$name
            link="https://koji.fedoraproject.org/koji/packageinfo?packageID=$name" ;;
    gnome-extension)
      # source is the extension's uuid, name its version on extensions.gnome.org, version its sha256
      ego=https://extensions.gnome.org; label=$source; link="$ego/extension-info/?uuid=$source"
      latest=$(curl -fsSL "$ego/extension-info/?uuid=$source&shell_version=$gnome" | jq -r .version)
      [[ $latest =~ ^[0-9]+$ ]] \
        || { echo "ERROR: extensions.gnome.org gave $source an unexpected version: $latest"; exit 1; }
      if [ "$latest" != "$name" ]; then
        sha=$(curl -fsSL "$ego/extension-data/${source//@/}.v$latest.shell-extension.zip" | sha256sum)
        echo "- **$label**: version $name to $latest, $link" >> "$notes"
        line="$kind $source $latest ${sha%% *}"
      fi
      printf '%s\n' "$line" >> "$new_lock"; continue ;;
    git) ref="refs/heads/$name"; label=${source#*/}
         new=$(git ls-remote "https://github.com/$source" "$ref" | awk -v r="$ref" '$2 == r {print $1}')
         link="https://github.com/$source/compare/$version...$new" ;;
    release)
      # source is a GitHub repository, name its newest x.y.z tag, version that tag's commit
      tag=$(git ls-remote --tags --refs "https://github.com/$source" \
        | awk '{sub("refs/tags/", "", $2)} $2 ~ /^v?[0-9]+\.[0-9]+\.[0-9]+$/ {print $2}' | sort -V | tail -1)
      [ -n "$tag" ] || { echo "ERROR: no release tag found in $source"; exit 1; }
      if [ "$tag" != "$name" ]; then
        new=$(git ls-remote "https://github.com/$source" "refs/tags/$tag" "refs/tags/$tag^{}" | awk 'END {print $1}')
        [[ $new =~ ^[0-9a-f]{40}$ ]] || { echo "ERROR: $source gave $tag an unexpected commit: $new"; exit 1; }
        echo "- **${source#*/}**: version $name to $tag, https://github.com/$source/releases/tag/$tag" >> "$notes"
        line="$kind $source $tag $new"
      fi
      printf '%s\n' "$line" >> "$new_lock"; continue ;;
    signed)
      # Ghostty's newest x.y.z release; Zig follows at the version that Ghostty release asks for
      case $source in
        ghostty)
          latest=$(git ls-remote --tags --refs https://github.com/ghostty-org/ghostty \
            | awk '{sub("refs/tags/v", "", $2)} $2 ~ /^[0-9]+\.[0-9]+\.[0-9]+$/ {print $2}' | sort -V | tail -1)
          link=https://github.com/ghostty-org/ghostty/releases/tag/v$latest
          if [ "$latest" != "$name" ]; then
            gz=$(mktemp)
            # A new tag can come before its release file; then the check keeps this version until the next day.
            if curl -fsSL "https://release.files.ghostty.org/$latest/ghostty-$latest.tar.gz" -o "$gz"; then
              zig_needed=$(tar -xzOf "$gz" "ghostty-$latest/build.zig.zon" \
                | awk -F'"' '/minimum_zig_version/ {print $2}')
              [ -n "$zig_needed" ] || { echo "ERROR: Ghostty $latest names no Zig version"; exit 1; }
              sha=$(sha256sum "$gz")
            else
              latest=$name
            fi
            rm -f "$gz"
          fi ;;
        zig)
          # No new Ghostty: Zig stays where it is
          latest=${zig_needed:-$name}; link=https://ziglang.org/download/
          [ "$latest" = "$name" ] || sha=$(curl -fsSL https://ziglang.org/download/index.json \
            | jq -r --arg v "$latest" '.[$v]["x86_64-linux"].shasum') ;;
        *) echo "ERROR: no signed file called $source"; exit 1 ;;
      esac
      [[ $latest =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "ERROR: unexpected $source version: $latest"; exit 1; }
      if [ "$latest" != "$name" ]; then
        [[ ${sha%% *} =~ ^[0-9a-f]{64}$ ]] || { echo "ERROR: no sha256 for $source $latest"; exit 1; }
        echo "- **$source**: version $name to $latest, $link (the build checks its makers' signature)" >> "$notes"
        line="$kind $source $latest ${sha%% *}"
      fi
      printf '%s\n' "$line" >> "$new_lock"; continue ;;
    *) printf '%s\n' "$line" >> "$new_lock"; continue ;;
  esac
  [ -n "$new" ] || { echo "ERROR: no version of $label found in $source"; exit 1; }
  if [ "$kind" = git ]; then format='^[0-9a-f]{40}$'; else format='^[A-Za-z0-9._+~^]+-[A-Za-z0-9._+~^]+$'; fi
  [[ $new =~ $format ]] || { echo "ERROR: $source gave $label an unexpected version: $new"; exit 1; }
  if [ "$new" != "$version" ]; then
    echo "- **$label** ($source): $version to $new, $link" >> "$notes"
    line="$kind $source $name $new"
  fi
  printf '%s\n' "$line" >> "$new_lock"
done < "$lock"
mv "$new_lock" "$lock"
if [ -s "$notes" ]; then cat "$notes"; else echo "Everything is at the newest version"; fi
