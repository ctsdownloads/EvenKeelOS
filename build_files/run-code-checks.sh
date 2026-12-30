#!/usr/bin/env bash
# Every code check, run from the top of the repository; each one's findings go in one report file.
set -uo pipefail

# The checks find files and changed lines through git, so work not yet committed would be missed without a word.
if [ -n "$(git status --porcelain --untracked-files=all)" ]; then
  echo "Commit every change first, so every check sees it. Not committed:"
  git status --short --untracked-files=all
  exit 1
fi

report=${1:-code-checks-report.txt}
: > "$report"
failed=0
listed=$(python3 build_files/check-rules.py --list python) || exit 1
mapfile -t python <<<"$listed"
listed=$(python3 build_files/check-rules.py --list shell) || exit 1
mapfile -t shell <<<"$listed"
listed=$(python3 build_files/check-rules.py --list js) || exit 1
mapfile -t js <<<"$listed"
root_helpers=(evenkeel-os-tools-admin evenkeel-os-tools-safe evenkeel-os-hwrules evenkeel-os-vpn evenkeel-os-app-updates
  evenkeel-os-updates-stuck evenkeel-os-boot-options evenkeel_os_health.py evenkeel_os_trial.py evenkeel_os_sleep.py
  greenboot/evenkeel-os-settings greenboot/evenkeel-os-settings-test greenboot/evenkeel-os-health check-root-helpers.py check-polkit.py check-vpns.py
  check-settings-repair.py check-locked-versions.py check-health.py check-graphics-messages.py check_health_computer.py
  evenkeel_os_sharing.py evenkeel_os_letin.py evenkeel_os_ui.py evenkeel_os_network.py)

check() {     # $1: what is checked; the rest: the command
  local name=$1
  shift
  printf '\n== %s\n' "$name" >> "$report"
  if "$@" >> "$report" 2>&1; then
    echo "Passed: $name"
  else
    echo "Failed: $name"
    failed=1
  fi
}

check "House rules" python3 build_files/check-rules.py
# The latest commit's title, which the merge block uses as the pull request's title (skipped on GitHub).
check "Pull request title" build_files/check-pr-title.sh --commit
check "Python code (Ruff)" ruff check --output-format concise "${python[@]}"
check "Copied code (Pylint)" pylint --score=n "${python[@]}"
check "Unused code (Vulture)" vulture "${python[@]}"
check "Security (Bandit)" bandit -q -ll "${root_helpers[@]/#/build_files/}" iso/src/evenkeel-os-install-engine
check "Shell scripts (ShellCheck)" shellcheck -x -s bash "${shell[@]}"
check "JavaScript (ESLint)" eslint --config .github/code-checks/eslint.config.js "${js[@]}"
check "Workflows (actionlint)" go run github.com/rhysd/actionlint/cmd/actionlint@v1.7.12
check "Tests (pytest)" coverage run --source=build_files,iso/src -m pytest -q tests
check "JavaScript tests (Node)" node --test "tests/**/*.test.js"
# A pull request is checked by main's copy of the design check and the file list, so it can't loosen them for itself.
design=(build_files/check-design.py)
if [ -n "${BASE:-}" ] && git cat-file -e "$BASE:build_files/check-design.py" 2>/dev/null; then
  mains=$(mktemp -d)
  git show "$BASE:build_files/check-design.py" > "$mains/check-design.py"
  git show "$BASE:build_files/check-rules.py" > "$mains/check-rules.py"
  design=("$mains/check-design.py" --rules "$mains/check-rules.py")
fi
check "Design" python3 "${design[@]}" ${BASE:+--base "$BASE"}
if [ -n "${BASE:-}" ]; then
  check "Changed lines have tests" python3 build_files/check-tests.py "$BASE"
else
  echo "Skipped: Changed lines have tests (it compares a pull request with main)"
fi

[ "$failed" = 0 ] || printf '\nThe findings are in %s, one line per problem, with its file and line.\n' "$report"
exit "$failed"
