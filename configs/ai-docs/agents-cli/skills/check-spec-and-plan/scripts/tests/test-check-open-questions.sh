#!/usr/bin/env bash
set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$script_dir/check-open-questions.py"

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

run_script() {
  local err_file="$work_dir/stderr.txt"
  "$SCRIPT" "$@" >/dev/null 2>"$err_file"
  VERDICT_EXIT=$?
  VERDICT_ERR=$(cat "$err_file")
}

# A body of "-" writes a doc with no Open Questions section at all.
write_doc() {
  local name="$1" body="$2"
  local path="$work_dir/$name.md"
  if [ "$body" = "-" ]; then
    printf '## Some Other Section\n\nbody\n' > "$path"
  else
    printf '## Open Questions\n\n%s\n' "$body" > "$path"
  fi
  printf '%s' "$path"
}

it_should_pass_when_the_plans_open_questions_section_reads_none() {
  local fixture
  fixture=$(write_doc "settled" 'None')
  run_script "$fixture"
  assert_eq "should pass when the plan's Open Questions section reads None" "0" "$VERDICT_EXIT"
}

it_should_fail_when_a_question_marker_survives_in_the_plan() {
  local fixture
  fixture=$(write_doc "unsettled" '- **QUESTION:** which cache backend? ?')
  run_script "$fixture"
  assert_eq "should fail when a QUESTION marker survives in the plan (exit code)" "1" "$VERDICT_EXIT"
  if [ -n "$VERDICT_ERR" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - should fail when a QUESTION marker survives in the plan (diagnostic present)\n'
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - should fail when a QUESTION marker survives in the plan (diagnostic present)\n'
  fi
}

it_should_fail_when_the_plan_is_settled_but_the_spec_still_holds_a_question() {
  local plan spec
  plan=$(write_doc "plan-settled" 'None')
  spec=$(write_doc "spec-unsettled" '- **QUESTION:** is the retry budget per call or per request? ?')
  run_script "$plan" "$spec"
  assert_eq "should fail when the plan is settled but the spec still holds a question" "1" "$VERDICT_EXIT"
}

it_should_ignore_a_question_marker_quoted_inside_a_fenced_code_block() {
  local fixture
  fixture=$(write_doc "fenced-example" 'None

The template writes its placeholder as:

```markdown
- **QUESTION:** ... ?
```')
  run_script "$fixture"
  assert_eq "should ignore a QUESTION marker quoted inside a fenced code block" "0" "$VERDICT_EXIT"
}

it_should_ignore_a_question_marker_quoted_inside_a_tilde_fenced_code_block() {
  local fixture
  fixture=$(write_doc "tilde-fenced-example" 'None

The template writes its placeholder as:

~~~markdown
- **QUESTION:** ... ?
~~~')
  run_script "$fixture"
  assert_eq "should ignore a QUESTION marker quoted inside a ~~~-fenced code block" "0" "$VERDICT_EXIT"
}

it_should_ignore_a_question_marker_quoted_inside_a_longer_fence_after_an_inner_opener() {
  local fixture
  fixture=$(write_doc "longer-fenced-example" 'None

The template writes its placeholder as:

````markdown
```markdown
- **QUESTION:** ... ?
````')
  run_script "$fixture"
  assert_eq "should ignore a QUESTION marker quoted inside a four-backtick fence after an inner three-backtick opener" "0" "$VERDICT_EXIT"
}

it_should_ignore_a_question_marker_after_an_inner_bare_line_inside_a_longer_fence() {
  local fixture
  fixture=$(write_doc "longer-fenced-bare-inner" 'None

The template writes its placeholder as:

````markdown
```
- **QUESTION:** ... ?
````')
  run_script "$fixture"
  assert_eq "should ignore a QUESTION marker after an inner bare three-backtick line inside a four-backtick fence" "0" "$VERDICT_EXIT"
}

it_should_ignore_a_question_marker_after_an_inner_info_string_line_inside_a_same_length_fence() {
  local fixture
  fixture=$(write_doc "info-string-example" 'None

The template writes its placeholder as:

```
```markdown
- **QUESTION:** ... ?
```')
  run_script "$fixture"
  assert_eq "should ignore a QUESTION marker after an inner info-string line, which never closes a three-backtick fence" "0" "$VERDICT_EXIT"
}

it_should_ignore_a_question_marker_inside_a_tab_indented_fence_under_a_list_item() {
  local fixture
  fixture=$(write_doc "tab-indented-example" "$(printf -- '- The template writes its placeholder as:\n\t```md\n\t- **QUESTION:** ... ?\n\t```')")
  run_script "$fixture"
  assert_eq "should ignore a QUESTION marker inside a tab-indented fence nested under a list item" "0" "$VERDICT_EXIT"
}

it_should_ignore_a_question_marker_inside_a_space_indented_tilde_fence_under_a_list_item() {
  local fixture
  fixture=$(write_doc "space-indented-example" '- The template writes its placeholder as:
  ~~~md
  - **QUESTION:** ... ?
  ~~~')
  run_script "$fixture"
  assert_eq "should ignore a QUESTION marker inside a space-indented ~~~ fence nested under a list item" "0" "$VERDICT_EXIT"
}

it_should_count_a_question_marker_after_a_form_feed_led_marker_line_because_a_form_feed_is_not_indentation() {
  local fixture
  fixture=$(write_doc "form-feed" "$(printf '\f```\n- **QUESTION:** which cache backend? ?\n\f```')")
  run_script "$fixture"
  assert_eq "should treat a form-feed-led backtick line as prose and fail on the QUESTION marker after it" "1" "$VERDICT_EXIT"
}

it_should_pass_trivially_when_the_document_has_no_open_questions_section() {
  local fixture
  fixture=$(write_doc "no-section" '-')
  run_script "$fixture"
  assert_eq "should pass trivially when the document has no Open Questions section" "0" "$VERDICT_EXIT"
}

it_should_not_read_a_question_marker_from_a_later_section() {
  local fixture="$work_dir/later-section.md"
  printf '## Open Questions\n\nNone\n\n## Risks\n\n- **QUESTION:** stray marker outside the section ?\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should not read a QUESTION marker from a section after Open Questions" "0" "$VERDICT_EXIT"
}

it_should_fail_closed_when_a_backtick_fence_is_left_open_at_eof() {
  local fixture="$work_dir/unclosed-backtick.md"
  printf '## Open Questions\n\n```\n- **QUESTION:** still open?\n## Next\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when a \`\`\` fence is left open at EOF (exit code)" "2" "$VERDICT_EXIT"
}

it_should_fail_closed_when_a_tilde_fence_is_left_open_at_eof() {
  local fixture="$work_dir/unclosed-tilde.md"
  printf '## Open Questions\n\n~~~~~~~~~~~~\n- **QUESTION:** still open?\n## Next\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when a ~~~ fence is left open at EOF (exit code)" "2" "$VERDICT_EXIT"
}

it_should_fail_closed_when_a_column_zero_fence_is_left_open_in_a_later_section() {
  local fixture="$work_dir/unclosed-later-column-zero.md"
  printf '## Open Questions\nNone\n## Next\n~~~\ntext\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when a column-zero fence is left open in a section after Open Questions" "2" "$VERDICT_EXIT"
}

it_should_name_the_plan_path_and_its_file_line_when_an_indented_fence_is_left_open() {
  local fixture="$work_dir/unclosed-indented.md"
  printf '# P\n\n## Open Questions\n\n  ```\nunclosed\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when an indented fence is left open in the Open Questions section (exit code)" "2" "$VERDICT_EXIT"
  assert_eq "should name the plan path and the fence's line in the file, not in the extracted section" \
    "error: unclosed code fence opened at line 5 in $fixture" "$VERDICT_ERR"
}

it_should_name_the_file_line_of_an_unclosed_indented_tilde_fence_when_the_heading_has_no_blank_line_after_it() {
  local fixture="$work_dir/unclosed-indented-tilde.md"
  printf '# Plan\n\n## Open Questions\nprose\n  ~~~md\n  **QUESTION:** Example?\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when an indented ~~~ fence is left open right under the heading (exit code)" "2" "$VERDICT_EXIT"
  assert_eq "should name the plan path and the indented fence's line in the file" \
    "error: unclosed code fence opened at line 5 in $fixture" "$VERDICT_ERR"
}

it_should_name_the_plan_path_when_an_indented_fence_opened_in_the_section_only_closes_in_a_later_section() {
  local fixture="$work_dir/indented-fence-spans-sections.md"
  printf '## Open Questions\n\n  ```\nx\n## Next\n\n  ```\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when an indented fence opened in the section closes only after it (exit code)" "2" "$VERDICT_EXIT"
  assert_eq "should name the plan path and the opening line for a fence that spans past the section" \
    "error: unclosed code fence opened at line 3 in $fixture" "$VERDICT_ERR"
}

it_should_pass_when_the_section_is_clean_and_an_indented_fence_is_left_open_in_another_section() {
  local fixture="$work_dir/unclosed-elsewhere.md"
  printf '# P\n\n## Open Questions\n\nNone\n\n## Other\n\n  ```\nunclosed\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should pass when the Open Questions section is clean and an indented fence is left open in another section" "0" "$VERDICT_EXIT"
}

it_should_pass_when_the_section_is_clean_and_an_indented_fence_is_left_open_right_after_it() {
  local fixture="$work_dir/unclosed-indented-next.md"
  printf '## Open Questions\nNone\n## Next\n  ~~~\n  text\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should pass when the next section, not Open Questions, leaves an indented fence open" "0" "$VERDICT_EXIT"
}

it_should_report_a_usage_error_when_the_named_file_is_missing() {
  run_script "$work_dir/absent.md"
  assert_eq "should report a usage error when the named file is missing" "2" "$VERDICT_EXIT"
}

it_should_print_its_usage_on_stdout_and_exit_zero_when_asked_for_help() {
  local out
  out=$("$SCRIPT" -h 2>/dev/null)
  assert_eq "should exit 0 when asked for help" "0" "$?"
  assert_eq "should start its help text with the usage line" "Usage:" "${out%% *}"
}

it_should_pass_when_the_plans_open_questions_section_reads_none
it_should_fail_when_a_question_marker_survives_in_the_plan
it_should_fail_when_the_plan_is_settled_but_the_spec_still_holds_a_question
it_should_ignore_a_question_marker_quoted_inside_a_fenced_code_block
it_should_ignore_a_question_marker_quoted_inside_a_tilde_fenced_code_block
it_should_ignore_a_question_marker_quoted_inside_a_longer_fence_after_an_inner_opener
it_should_ignore_a_question_marker_after_an_inner_bare_line_inside_a_longer_fence
it_should_ignore_a_question_marker_after_an_inner_info_string_line_inside_a_same_length_fence
it_should_ignore_a_question_marker_inside_a_tab_indented_fence_under_a_list_item
it_should_ignore_a_question_marker_inside_a_space_indented_tilde_fence_under_a_list_item
it_should_count_a_question_marker_after_a_form_feed_led_marker_line_because_a_form_feed_is_not_indentation
it_should_pass_trivially_when_the_document_has_no_open_questions_section
it_should_not_read_a_question_marker_from_a_later_section
it_should_fail_closed_when_a_backtick_fence_is_left_open_at_eof
it_should_fail_closed_when_a_tilde_fence_is_left_open_at_eof
it_should_fail_closed_when_a_column_zero_fence_is_left_open_in_a_later_section
it_should_name_the_plan_path_and_its_file_line_when_an_indented_fence_is_left_open
it_should_name_the_file_line_of_an_unclosed_indented_tilde_fence_when_the_heading_has_no_blank_line_after_it
it_should_name_the_plan_path_when_an_indented_fence_opened_in_the_section_only_closes_in_a_later_section
it_should_pass_when_the_section_is_clean_and_an_indented_fence_is_left_open_in_another_section
it_should_pass_when_the_section_is_clean_and_an_indented_fence_is_left_open_right_after_it
it_should_report_a_usage_error_when_the_named_file_is_missing
it_should_print_its_usage_on_stdout_and_exit_zero_when_asked_for_help

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
