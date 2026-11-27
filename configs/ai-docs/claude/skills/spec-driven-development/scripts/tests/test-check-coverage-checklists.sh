#!/usr/bin/env bash
# test-check-coverage-checklists.sh - plain-bash test file for
# check-coverage-checklists.sh.
#
# Usage:
#   bash test-check-coverage-checklists.sh
#
# Exits 0 when every assertion passes, non-zero otherwise.
# No bats dependency by design, matching the other scripts in
# this skill's test suite.
#
# Fixtures use a small custom taxonomy file, not the real
# coverage-taxonomy.md.
#
# A fixture built against the real file would silently go stale
# (false "missing row" failures) the next time someone edits
# that file's row list, since it's a shared canonical doc this
# suite doesn't own.
#
# Fixtures use the reshaped layout: checklists sit under "##
# Coverage Checklists", after "# Appendix", not under the old
# nested "#### Corner cases" / "#### Failure modes" groups.

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$script_dir/check-coverage-checklists.sh"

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

# taxonomy_file - a small, fixed corner-cases/failure-modes
# taxonomy (with an Async delivery row nested under Failure
# modes, mirroring the real file's structure) so fixtures stay
# short and immune to drift in the real canonical taxonomy.
taxonomy_file="$work_dir/taxonomy.md"
cat > "$taxonomy_file" <<'EOF'
## Corner cases (data-shape boundaries)

- empty / single / many
- null / undefined / missing

## Failure modes (adverse interactions and dependencies)

- validation error (4xx)
- downstream timeout / never-responds

### Async delivery (event/message consumers)

- duplicate delivery (at-least-once redelivery)

## Classification note

Unrelated trailing note, not a row.
EOF

# run_script - invokes check-coverage-checklists.sh against a
# spec fixture and the fixed test taxonomy, capturing
# stderr/exit code into VERDICT_ERR/VERDICT_EXIT.
#
# stdout is discarded -- these tests assert on exit code and
# diagnostic presence only.
run_script() {
  local spec_file="$1"
  local err_file="$work_dir/stderr.txt"
  bash "$SCRIPT" "$spec_file" "$taxonomy_file" >/dev/null 2>"$err_file"
  VERDICT_EXIT=$?
  VERDICT_ERR=$(cat "$err_file")
}

# write_spec - writes a reshaped spec fixture (stub AC section,
# then "# Appendix" and "## Coverage Checklists").
#
# The two checklist bodies come from the caller.
write_spec() {
  local name="$1" boundary_body="$2" failure_body="$3"
  local path="$work_dir/$name.md"
  {
    printf '## Testable Acceptance Criteria\n\n'
    printf '### AC-1: When a request arrives, the system shall respond\n\n'
    printf -- '- **When** a request arrives\n- **Then** it succeeds\n\n'
    printf '# Appendix\n\n## Coverage Checklists\n\n'
    printf '### Boundary checklist\n\n%s\n\n' "$boundary_body"
    printf '### Failure category checklist\n\n%s\n' "$failure_body"
  } > "$path"
  printf '%s' "$path"
}

# write_spec_no_appendix - a fixture with no "# Appendix" /
# "## Coverage Checklists" section at all.
write_spec_no_appendix() {
  local name="$1"
  local path="$work_dir/$name.md"
  printf '## Testable Acceptance Criteria\n\n### AC-1: When a request arrives, the system shall respond\n\n- **When** a request arrives\n- **Then** it succeeds\n' > "$path"
  printf '%s' "$path"
}

it_should_pass_when_both_checklists_instantiate_every_taxonomy_row() {
  local fixture
  fixture=$(write_spec "complete" \
    '- empty / single / many: covered (AC-2)
- null / undefined / missing: N/A - irrelevant' \
    '- validation error (4xx): covered (AC-3)
- downstream timeout / never-responds: N/A - irrelevant
- duplicate delivery (at-least-once redelivery): N/A - irrelevant')
  run_script "$fixture"
  assert_eq "should pass when both checklists instantiate every taxonomy row" "0" "$VERDICT_EXIT"
}

it_should_fail_when_one_taxonomy_row_is_missing_from_a_checklist() {
  local fixture
  fixture=$(write_spec "missing-row" \
    '- empty / single / many: covered (AC-2)' \
    '- validation error (4xx): covered (AC-3)
- downstream timeout / never-responds: N/A - irrelevant
- duplicate delivery (at-least-once redelivery): N/A - irrelevant')
  run_script "$fixture"
  assert_eq "should fail when one taxonomy row is missing from a checklist (exit code)" "1" "$VERDICT_EXIT"
  if [ -n "$VERDICT_ERR" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - should fail when one taxonomy row is missing from a checklist (diagnostic present)\n'
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - should fail when one taxonomy row is missing from a checklist (diagnostic present)\n'
  fi
}

it_should_fail_when_a_row_has_malformed_grammar() {
  local fixture
  fixture=$(write_spec "malformed-row" \
    '- empty / single / many: covered (AC-2)
- null / undefined / missing: sometimes' \
    '- validation error (4xx): covered (AC-3)
- downstream timeout / never-responds: N/A - irrelevant
- duplicate delivery (at-least-once redelivery): N/A - irrelevant')
  run_script "$fixture"
  assert_eq "should fail when a row has malformed grammar (exit code)" "1" "$VERDICT_EXIT"
  if [ -n "$VERDICT_ERR" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - should fail when a row has malformed grammar (diagnostic present)\n'
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - should fail when a row has malformed grammar (diagnostic present)\n'
  fi
}

it_should_pass_when_the_whole_checklist_opt_out_marker_is_used() {
  local fixture
  fixture=$(write_spec "opt-out" \
    '**DECISION:** Skip boundary checklist because this is a one-line config change.' \
    '- validation error (4xx): covered (AC-3)
- downstream timeout / never-responds: N/A - irrelevant
- duplicate delivery (at-least-once redelivery): N/A - irrelevant')
  run_script "$fixture"
  assert_eq "should pass when the whole-checklist opt-out marker is used" "0" "$VERDICT_EXIT"
}

it_should_pass_trivially_when_the_spec_has_no_checklist_block_at_all() {
  local fixture
  fixture=$(write_spec_no_appendix "no-checklist")
  run_script "$fixture"
  assert_eq "should pass trivially when the spec has no checklist block at all" "0" "$VERDICT_EXIT"
}

it_should_report_a_usage_error_when_the_spec_file_is_missing() {
  run_script "$work_dir/absent.md"
  assert_eq "should report a usage error when the spec file is missing" "2" "$VERDICT_EXIT"
}

it_should_not_count_a_row_quoted_inside_a_fenced_code_block() {
  local fixture
  fixture=$(write_spec "fenced-row" \
    'Example format:

```markdown
- empty / single / many: covered (AC-2)
```

- null / undefined / missing: N/A - irrelevant' \
    '- validation error (4xx): covered (AC-3)
- downstream timeout / never-responds: N/A - irrelevant
- duplicate delivery (at-least-once redelivery): N/A - irrelevant')
  run_script "$fixture"
  assert_eq "should not count a row quoted inside a fenced code block (exit code)" "1" "$VERDICT_EXIT"
  case "$VERDICT_ERR" in
    *"missing: empty / single / many"*)
      pass_count=$((pass_count + 1))
      printf 'ok - should not count a row quoted inside a fenced code block (row still missing)\n'
      ;;
    *)
      fail_count=$((fail_count + 1))
      printf 'not ok - should not count a row quoted inside a fenced code block (row still missing)\n'
      ;;
  esac
}

it_should_not_count_a_row_quoted_inside_a_longer_fence_after_an_inner_opener() {
  local fixture
  fixture=$(write_spec "longer-fenced-row" \
    'Example format:

````markdown
```markdown
- empty / single / many: covered (AC-2)
````

- null / undefined / missing: N/A - irrelevant' \
    '- validation error (4xx): covered (AC-3)
- downstream timeout / never-responds: N/A - irrelevant
- duplicate delivery (at-least-once redelivery): N/A - irrelevant')
  run_script "$fixture"
  assert_eq "should not count a row quoted inside a four-backtick fence after an inner three-backtick opener (exit code)" "1" "$VERDICT_EXIT"
}

it_should_not_count_a_row_quoted_after_an_inner_bare_line_inside_a_longer_fence() {
  local fixture
  fixture=$(write_spec "longer-fenced-bare-inner-row" \
    'Example format:

````markdown
```
- empty / single / many: covered (AC-2)
````

- null / undefined / missing: N/A - irrelevant' \
    '- validation error (4xx): covered (AC-3)
- downstream timeout / never-responds: N/A - irrelevant
- duplicate delivery (at-least-once redelivery): N/A - irrelevant')
  run_script "$fixture"
  assert_eq "should not count a row quoted after an inner bare three-backtick line inside a four-backtick fence (exit code)" "1" "$VERDICT_EXIT"
}

it_should_not_count_a_row_quoted_inside_a_tilde_fenced_code_block() {
  local fixture
  fixture=$(write_spec "tilde-fenced-row" \
    'Example format:

~~~markdown
- empty / single / many: covered (AC-2)
~~~

- null / undefined / missing: N/A - irrelevant' \
    '- validation error (4xx): covered (AC-3)
- downstream timeout / never-responds: N/A - irrelevant
- duplicate delivery (at-least-once redelivery): N/A - irrelevant')
  run_script "$fixture"
  assert_eq "should not count a row quoted inside a ~~~-fenced code block (exit code)" "1" "$VERDICT_EXIT"
  case "$VERDICT_ERR" in
    *"missing: empty / single / many"*)
      pass_count=$((pass_count + 1))
      printf 'ok - should not count a row quoted inside a ~~~-fenced code block (row still missing)\n'
      ;;
    *)
      fail_count=$((fail_count + 1))
      printf 'not ok - should not count a row quoted inside a ~~~-fenced code block (row still missing)\n'
      ;;
  esac
}

it_should_fail_closed_when_a_backtick_fence_is_left_open_at_eof() {
  local fixture="$work_dir/unclosed-backtick.md"
  printf '## Testable Acceptance Criteria\n\n```\nunclosed fence in the spec\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when a \`\`\` fence is left open at EOF (exit code)" "2" "$VERDICT_EXIT"
}

it_should_fail_closed_when_a_tilde_fence_is_left_open_at_eof() {
  local fixture="$work_dir/unclosed-tilde.md"
  printf '## Testable Acceptance Criteria\n\n~~~\nunclosed fence in the spec\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when a ~~~ fence is left open at EOF (exit code)" "2" "$VERDICT_EXIT"
}

# Regression: under pipefail, grep -q quitting on an early
# match broke the pipe its printf writer still wrote to, so an
# opt-out marker followed by a checklist body past the 64KB
# pipe buffer (~280KB of prose here) read as no opt-out.
it_should_pass_when_the_whole_checklist_opt_out_marker_is_followed_by_a_very_long_explanation() {
  local fixture prose
  prose=$(awk 'BEGIN { for (i = 1; i <= 3000; i++) printf "Rollout note %d: the legacy consumer keeps draining its backlog meanwhile.\n", i }')
  fixture=$(write_spec "opt-out-long" \
    "$(printf '**DECISION:** Skip boundary checklist because this is a one-line config change.\n\n%s' "$prose")" \
    '- validation error (4xx): covered (AC-3)
- downstream timeout / never-responds: N/A - irrelevant
- duplicate delivery (at-least-once redelivery): N/A - irrelevant')
  run_script "$fixture"
  assert_eq "should pass when the whole-checklist opt-out marker is followed by a very long explanation" "0" "$VERDICT_EXIT"
}

it_should_pass_when_the_whole_checklist_opt_out_marker_is_followed_by_a_very_long_explanation
it_should_pass_when_both_checklists_instantiate_every_taxonomy_row
it_should_fail_when_one_taxonomy_row_is_missing_from_a_checklist
it_should_fail_when_a_row_has_malformed_grammar
it_should_pass_when_the_whole_checklist_opt_out_marker_is_used
it_should_pass_trivially_when_the_spec_has_no_checklist_block_at_all
it_should_report_a_usage_error_when_the_spec_file_is_missing
it_should_not_count_a_row_quoted_inside_a_fenced_code_block
it_should_not_count_a_row_quoted_inside_a_tilde_fenced_code_block
it_should_not_count_a_row_quoted_inside_a_longer_fence_after_an_inner_opener
it_should_not_count_a_row_quoted_after_an_inner_bare_line_inside_a_longer_fence
it_should_fail_closed_when_a_backtick_fence_is_left_open_at_eof
it_should_fail_closed_when_a_tilde_fence_is_left_open_at_eof

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
