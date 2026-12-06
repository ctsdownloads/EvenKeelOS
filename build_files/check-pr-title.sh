#!/usr/bin/bash
# A pull request's title is shown translated under "What is new", or is one it hides (README, Build, the daily update).
set -euo pipefail
if [ "${1:-}" = --commit ]; then
  # On GitHub, translations.yml checks the pull request's own title instead.
  [ -n "${GITHUB_ACTIONS:-}" ] && exit 0
  # Bots' changes aren't listed under "What is new", so their titles need no translation.
  case $(git log -1 --format=%an) in dependabot\[bot\] | github-actions\[bot\]) exit 0 ;; esac
  title=$(git log -1 --format=%s)
  # A squash merge on main adds " (#123)"; the list holds the title without it.
  [[ $title =~ ^(.*)\ \(#[0-9]+\)$ ]] && title=${BASH_REMATCH[1]}
else
  title=${1:?usage: check-pr-title.sh TITLE, or --commit for the latest commit\'s title}
fi
hidden='^(README|Build)\b'
[[ $title =~ $hidden || $title == "Update locked versions" ]] && exit 0
grep -Fxq -- "$title" po/whats-new.txt && exit 0
echo "ERROR: add this PR's title to po/whats-new.txt and translate it (or start it with Build: if users can't see it)"
exit 1
