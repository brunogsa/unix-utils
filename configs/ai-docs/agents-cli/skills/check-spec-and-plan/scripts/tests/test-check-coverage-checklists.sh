#!/usr/bin/env bash
# Fixtures use a small custom taxonomy file, not the real
# coverage-taxonomy.md.
#
# A fixture built against the real file would silently go stale
# (false "missing row" failures) the next time someone edits
# that file's row list, since it's a shared canonical doc this
# suite doesn't own.

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$script_dir/check-coverage-checklists.py"

if [ "${PLAN_READER_TEST_ISOLATED-}" != 1 ]; then
  exec env -i PLAN_READER_TEST_ISOLATED=1 PATH="$PATH" LC_ALL=C bash "${BASH_SOURCE[0]}" "$@"
fi

work_dir=$(mktemp -d)
trap 'rm -rf "$work_dir"' EXIT
export HOME="$work_dir/home"
mkdir "$HOME"

pass_count=0
fail_count=0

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

# The Async delivery row nested under Failure modes mirrors the
# real file's structure.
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

run_script() {
  local spec_file="$1" taxonomy="${2:-$taxonomy_file}"
  local err_file="$work_dir/stderr.txt"
  "$SCRIPT" "$spec_file" "$taxonomy" >/dev/null 2>"$err_file"
  VERDICT_EXIT=$?
  VERDICT_ERR=$(cat "$err_file")
}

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

complete_failure_body='- validation error (4xx): covered (AC-3)
- downstream timeout / never-responds: N/A - irrelevant
- duplicate delivery (at-least-once redelivery): N/A - irrelevant'

it_should_exit_two_when_the_taxonomy_lists_no_corner_case_rows() {
  local fixture taxonomy="$work_dir/taxonomy-empty-corner.md"
  printf '## Corner cases\n\nNo rows yet.\n\n## Failure modes\n\n- validation error (4xx)\n' > "$taxonomy"
  fixture=$(write_spec "empty-corner-taxonomy" '- empty / single / many: covered (AC-2)' '- validation error (4xx): covered (AC-3)')
  run_script "$fixture" "$taxonomy"
  assert_eq "should refuse a taxonomy whose Corner cases section lists no rows (exit code)" "2" "$VERDICT_EXIT"
  assert_eq "should name the taxonomy section that lists no rows" \
    "error: coverage taxonomy $taxonomy lists no '- ' rows under its '## Corner cases' section" "$VERDICT_ERR"
}

it_should_exit_two_when_the_taxonomy_has_no_failure_modes_section() {
  local fixture taxonomy="$work_dir/taxonomy-no-failure.md"
  printf '## Corner cases\n\n- empty / single / many\n' > "$taxonomy"
  fixture=$(write_spec "no-failure-taxonomy" '- empty / single / many: covered (AC-2)' '- validation error (4xx): covered (AC-3)')
  run_script "$fixture" "$taxonomy"
  assert_eq "should refuse a taxonomy with no Failure modes section (exit code)" "2" "$VERDICT_EXIT"
  assert_eq "should name the missing taxonomy section" \
    "error: coverage taxonomy $taxonomy lists no '- ' rows under its '## Failure modes' section" "$VERDICT_ERR"
}

it_should_exit_two_when_the_taxonomy_file_is_empty_even_for_a_spec_with_no_checklists() {
  local fixture taxonomy="$work_dir/taxonomy-empty.md"
  : > "$taxonomy"
  fixture=$(write_spec_no_appendix "no-checklist-empty-taxonomy")
  run_script "$fixture" "$taxonomy"
  assert_eq "should refuse an empty taxonomy file before reading the spec's checklists" "2" "$VERDICT_EXIT"
}

it_should_exit_two_when_the_taxonomy_file_is_missing() {
  local fixture
  fixture=$(write_spec_no_appendix "no-checklist-missing-taxonomy")
  run_script "$fixture" "$work_dir/absent-taxonomy.md"
  assert_eq "should report a usage error when the taxonomy file is missing" "2" "$VERDICT_EXIT"
}

it_should_not_read_an_indented_row_under_a_bullet_as_a_checklist_row() {
  local fixture
  fixture=$(write_spec "indented-example" \
    '- empty / single / many: covered (AC-2)
  ~~~md
  - null / undefined / missing: covered (AC-9)
  ~~~
- null / undefined / missing: N/A - optional' "$complete_failure_body")
  run_script "$fixture"
  assert_eq "should pass when a nested ~~~md example under a bullet quotes a row" "0" "$VERDICT_EXIT"
}

it_should_not_require_a_row_the_taxonomy_only_quotes_inside_a_fence() {
  local fixture taxonomy="$work_dir/taxonomy-fenced.md"
  printf '## Corner cases\n\n- empty / single / many\n\n```md\n- quoted example row\n```\n\n## Failure modes\n\n- validation error (4xx)\n' > "$taxonomy"
  fixture=$(write_spec "fenced-taxonomy" '- empty / single / many: covered (AC-2)' '- validation error (4xx): covered (AC-3)')
  run_script "$fixture" "$taxonomy"
  assert_eq "should pass when the taxonomy quotes an example row inside a fence" "0" "$VERDICT_EXIT"
}

it_should_fail_closed_when_a_fence_is_left_open_in_a_section_after_the_checklists() {
  local fixture
  fixture=$(write_spec "later-unclosed" \
    '- empty / single / many: covered (AC-2)
- null / undefined / missing: N/A - irrelevant' "$complete_failure_body")
  printf '\n## Later\n~~~\ntext\n' >> "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when a section after the checklists leaves a fence open" "2" "$VERDICT_EXIT"
}

it_should_name_an_unrecognized_row_and_a_duplicated_row() {
  local fixture
  fixture=$(write_spec "extra-rows" \
    '- empty / single / many: covered (AC-2)
- empty / single / many: covered (AC-4)
- null / undefined / missing: N/A - irrelevant
- invented row: covered (AC-5)' "$complete_failure_body")
  run_script "$fixture"
  assert_eq "should fail on duplicated and unrecognized rows (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should list each violation under the boundary checklist" \
    "  - extra (instantiated 2 times): empty / single / many
  - extra (unrecognized row): invented row: covered (AC-5)
FAIL: boundary checklist has violations (above)." "$VERDICT_ERR"
}

it_should_exit_two_when_the_taxonomy_lists_no_corner_case_rows
it_should_exit_two_when_the_taxonomy_has_no_failure_modes_section
it_should_exit_two_when_the_taxonomy_file_is_empty_even_for_a_spec_with_no_checklists
it_should_exit_two_when_the_taxonomy_file_is_missing
it_should_not_read_an_indented_row_under_a_bullet_as_a_checklist_row
it_should_fail_closed_when_a_fence_is_left_open_in_a_section_after_the_checklists
it_should_name_an_unrecognized_row_and_a_duplicated_row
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
it_should_not_require_a_row_the_taxonomy_only_quotes_inside_a_fence

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
