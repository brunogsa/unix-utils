#!/usr/bin/env bash
# test-filter-off-diff-findings.sh - plain-bash test suite for
# filter-off-diff-findings.sh, the Wave 4 off-diff filter.
#
# Writes a findings JSON file and a commentable-lines file to a
# fresh mktemp dir per test, then runs the real script on them.
#
# No bats dependency, matching every other bash suite
# run-tests.py discovers.
#
# Exits 0 when every assertion passes, non-zero otherwise.

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$script_dir/filter-off-diff-findings.sh"

pass_count=0
fail_count=0

# assert_eq - inline assert helper: compares expected vs
# actual, prints ok/not-ok.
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

# run_filter <findings-json> <commentable-lines> - runs the
# script on the two contents, leaving the kept findings in
# $kept_json and the stderr drop log in $drop_log.
run_filter() {
  local dir
  dir="$(mktemp -d)"
  printf '%s' "$1" > "$dir/findings.json"
  printf '%s' "$2" > "$dir/lines.txt"
  kept_json="$(bash "$SCRIPT" "$dir/findings.json" "$dir/lines.txt" 2> "$dir/stderr.txt")"
  drop_log="$(cat "$dir/stderr.txt")"
  rm -rf "$dir"
}

commentable=$'src/order.ts:41\nsrc/order.ts:42\nsrc/order.ts:43\n'

# --- single-line findings with a null start_line ---

run_filter '[{"path":"src/order.ts","start_line":null,"line":42,"body":"Missing null check on the CNPJ"}]' "$commentable"
assert_eq "a null start_line on a commentable line keeps the finding" \
  "1" "$(jq 'length' <<<"$kept_json")"
assert_eq "a kept null-start_line finding is emitted with start_line equal to line" \
  "42" "$(jq '.[0].start_line' <<<"$kept_json")"

run_filter '[{"path":"src/order.ts","start_line":null,"line":99,"body":"Unused import of the logger"}]' "$commentable"
assert_eq "a null start_line on a line outside the diff drops the finding" \
  "0" "$(jq 'length' <<<"$kept_json")"
assert_eq "the drop log prints a null-start_line finding as the single-line range line-line" \
  "src/order.ts:99-99 - Unused import of the logger" "$drop_log"

run_filter '[{"path":"src/order.ts","line":43,"body":"Magic number for the retry cap"}]' "$commentable"
assert_eq "an absent start_line on a commentable line keeps the finding" \
  "1" "$(jq 'length' <<<"$kept_json")"
assert_eq "a kept absent-start_line finding is emitted with start_line equal to line" \
  "43" "$(jq '.[0].start_line' <<<"$kept_json")"

run_filter '[{"path":"src/order.ts","line":99,"body":"Magic number for the retry cap"}]' "$commentable"
assert_eq "an absent start_line on a line outside the diff drops the finding" \
  "0" "$(jq 'length' <<<"$kept_json")"

# --- findings with no line at all ---

run_filter '[{"path":"src/order.ts","start_line":42,"line":null,"body":"File-level note on naming"}]' "$commentable"
assert_eq "a null line drops the finding even when start_line is commentable" \
  "0" "$(jq 'length' <<<"$kept_json")"

# --- multi-line findings, unchanged by the null tolerance ---

run_filter '[{"path":"src/order.ts","start_line":41,"line":43,"body":"Extract the payment block"}]' "$commentable"
assert_eq "a multi-line finding whose whole range is commentable is kept as written" \
  '[{"path":"src/order.ts","start_line":41,"line":43,"body":"Extract the payment block"}]' \
  "$(jq -c '.' <<<"$kept_json")"

run_filter '[{"path":"src/order.ts","start_line":42,"line":44,"body":"Extract the payment block"}]' "$commentable"
assert_eq "a multi-line finding with one line outside the diff drops" \
  "0" "$(jq 'length' <<<"$kept_json")"

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
