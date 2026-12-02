#!/usr/bin/env bash
# Plain-bash test file for check-script-references-before-stop.sh.
#
# Usage:
#   bash test-check-script-references-before-stop.sh
#
# Exits 0 when every assertion passes, non-zero otherwise.
#
# Same no-bats rationale as the sibling test files.
#
# How the hook is exercised: it forwards its own extra
# args straight to check-rename-references.py, so each
# case pins --repo/--settings to an isolated fixture
# instead of this machine's real corpus.
#
# The one exception is the real-corpus case below,
# matching the checker's own time-budget test's
# fixtures-only exception.
#
# The checker itself is NOT stubbed: these tests assert
# the hook's exit-code-to-JSON translation and its
# loop/fail-open guards, and a stubbed checker would
# assert that translation away.

set -uo pipefail

hooks_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOOK="$hooks_dir/check-script-references-before-stop.sh"

work_dir=$(mktemp -d)
trap 'rm -rf "$work_dir"' EXIT

pass_count=0
fail_count=0

# assert_eq - inline assert helper: compares expected vs actual,
# prints ok/not-ok.
assert_eq() {
  local description="$1" expected="$2" actual="$3"
  if [ "$expected" = "$actual" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - %s\n' "$description"
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - %s\n  expected: %s\n  actual:   %s\n' "$description" "$expected" "$actual"
  fi
}

# assert_true - inline assert helper: fails unless condition (a
# shell test expression string, eval'd) is true.
assert_true() {
  local description="$1" condition="$2"
  if eval "$condition"; then
    pass_count=$((pass_count + 1))
    printf 'ok - %s\n' "$description"
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - %s\n  condition: %s\n' "$description" "$condition"
  fi
}

# no_settings - a --settings path that never exists, so a case
# not about settings.json content gets a clean, empty scan of
# that source.
# Mirrors check-rename-references.test.py's _no_settings helper.
no_settings() {
  printf '%s' "$work_dir/no-settings.json"
}

# run_hook - runs the real hook with the given stdin JSON,
# forwarding any extra args straight through to
# check-rename-references.py.
# Captures stdout in HOOK_OUT.
run_hook() {
  local stdin_json="$1"; shift
  HOOK_OUT=$(printf '%s' "$stdin_json" | bash "$HOOK" "$@" 2>/dev/null)
}

it_should_stay_silent_when_the_repo_has_no_dangling_reference() {
  local repo="$work_dir/clean-repo"
  mkdir -p "$repo/hooks"
  printf '#!/usr/bin/env bash\necho one\n' > "$repo/hooks/foo.sh"
  printf 'See hooks/foo.sh for details.\n' > "$repo/README.md"

  run_hook '{"session_id": "sess-rg-clean", "stop_hook_active": false}' \
    --repo "$repo" --settings "$(no_settings)"

  assert_eq "should stay silent when the repo has no dangling reference" "" "$HOOK_OUT"
}

it_should_stay_silent_when_only_a_markdown_warn_finding_exists() {
  local repo="$work_dir/warn-only-repo"
  mkdir -p "$repo"

  # The backticks are literal markdown inline-code syntax
  # written into the fixture file, not a shell command
  # substitution.
  # shellcheck disable=SC2016
  printf 'Prose example: run `example-script.sh` to see how it works.\n' > "$repo/README.md"

  run_hook '{"session_id": "sess-rg-warn", "stop_hook_active": false}' \
    --repo "$repo" --settings "$(no_settings)"

  assert_eq "should stay silent when only a markdown WARN finding exists (AC2 pass-through)" "" "$HOOK_OUT"
}

it_should_block_when_the_checker_finds_a_dangling_fail_reference() {
  local repo="$work_dir/fail-repo"
  local settings="$repo/settings.json"
  mkdir -p "$repo"
  printf '{"hooks": {}, "note": "%s/hooks/renamed-away.sh"}' "$repo" > "$settings"

  run_hook '{"session_id": "sess-rg-fail", "stop_hook_active": false}' \
    --repo "$repo" --settings "$settings"

  assert_eq "should block when the checker finds a dangling FAIL reference (decision)" \
    "block" "$(printf '%s' "$HOOK_OUT" | jq -r '.decision // empty')"
  assert_true "should block when the checker finds a dangling FAIL reference (reason names the path)" \
    "printf '%s' \"\$HOOK_OUT\" | jq -r '.reason' | grep -qF 'renamed-away.sh'"
}

it_should_stay_silent_when_its_own_block_caused_this_stop() {
  local repo="$work_dir/fail-repo-loop"
  local settings="$repo/settings.json"
  mkdir -p "$repo"
  printf '{"hooks": {}, "note": "%s/hooks/renamed-away.sh"}' "$repo" > "$settings"

  run_hook '{"session_id": "sess-rg-loop", "stop_hook_active": true}' \
    --repo "$repo" --settings "$settings"

  assert_eq "should stay silent when its own block caused this stop, even with a FAIL fixture" "" "$HOOK_OUT"
}

it_should_stay_silent_when_the_checker_script_is_missing() {
  local isolated_dir="$work_dir/isolated-hooks"
  mkdir -p "$isolated_dir"
  cp "$HOOK" "$isolated_dir/check-script-references-before-stop.sh"

  # No check-rename-references.py copied alongside -- the
  # wrapper's own dirname-based resolution must find it missing
  # and fail open.

  local repo="$work_dir/fail-repo-missing-checker"
  local settings="$repo/settings.json"
  mkdir -p "$repo"
  printf '{"hooks": {}, "note": "%s/hooks/renamed-away.sh"}' "$repo" > "$settings"

  HOOK_OUT=$(printf '%s' '{"session_id": "sess-rg-nochecker", "stop_hook_active": false}' \
    | bash "$isolated_dir/check-script-references-before-stop.sh" --repo "$repo" --settings "$settings" 2>/dev/null)

  assert_eq "should stay silent (fail open) when the checker script is missing beside the wrapper" "" "$HOOK_OUT"
}

it_should_scan_the_real_corpus_once_per_stop_and_stay_silent() {
  # [Fixtures exception] runs against THIS machine's real
  # unix-utils checkout, with no --repo/--settings override, so
  # the real checker reads the actual ~240-WARN corpus.
  #
  # The scan's time budget is gated by
  # check-rename-references.test.py, not here: CPU time moves
  # with kernel contention, so a time assertion in this file
  # flaked under load.
  #
  # This case pins the hook's own workload instead: a counting
  # shim stands in for the checker beside an isolated copy of
  # the hook, appends one line per run, then execs the real
  # checker with the same args.
  local isolated_dir="$work_dir/counting-hooks"
  local invocations_file="$work_dir/checker-invocations.txt"
  mkdir -p "$isolated_dir"
  cp "$HOOK" "$isolated_dir/check-script-references-before-stop.sh"
  : > "$invocations_file"

  cat > "$isolated_dir/check-rename-references.py" <<SHIM
import os
import sys

with open("$invocations_file", "a") as invocations:
    invocations.write("run\n")

real_checker = "$hooks_dir/check-rename-references.py"
os.execv(sys.executable, [sys.executable, real_checker] + sys.argv[1:])
SHIM

  HOOK_OUT=$(printf '%s' '{"session_id": "sess-rg-real", "stop_hook_active": false}' \
    | bash "$isolated_dir/check-script-references-before-stop.sh" 2>/dev/null)

  assert_eq "should stay silent on the real corpus's current WARN-only state" "" "$HOOK_OUT"
  assert_eq "should run the checker exactly once per stop on the real corpus" "1" "$(wc -l < "$invocations_file" | tr -d ' ')"
}

it_should_stay_silent_when_the_repo_has_no_dangling_reference
it_should_stay_silent_when_only_a_markdown_warn_finding_exists
it_should_block_when_the_checker_finds_a_dangling_fail_reference
it_should_stay_silent_when_its_own_block_caused_this_stop
it_should_stay_silent_when_the_checker_script_is_missing
it_should_scan_the_real_corpus_once_per_stop_and_stay_silent

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
