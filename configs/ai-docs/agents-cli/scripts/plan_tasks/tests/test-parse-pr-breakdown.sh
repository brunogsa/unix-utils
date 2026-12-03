#!/usr/bin/env bash

set -uo pipefail

# Rerun under an allowlisted environment, so no inherited
# credential or user configuration reaches the scripts under test.
if [ "${PLAN_READER_TEST_ISOLATED-}" != 1 ]; then
  exec env -i PLAN_READER_TEST_ISOLATED=1 PATH="$PATH" LC_ALL=C bash "${BASH_SOURCE[0]}" "$@"
fi

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$script_dir/parse-pr-breakdown.py"
PLAN_READER="$script_dir/../read-plan-tasks"

work_dir=$(mktemp -d)
trap 'rm -rf "$work_dir"' EXIT
export HOME="$work_dir/home"
mkdir "$HOME"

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

run_script() {
  local out_file="$work_dir/stdout.txt"
  local err_file="$work_dir/stderr.txt"
  VERDICT_EXIT=0
  "$SCRIPT" "$@" >"$out_file" 2>"$err_file" || VERDICT_EXIT=$?
  VERDICT_OUT=$(cat "$out_file")
}

# run_reader - invokes the read-plan-tasks pr-breakdown
# operation, capturing the same VERDICT_OUT/VERDICT_EXIT pair.
run_reader() {
  local out_file="$work_dir/stdout.txt"
  local err_file="$work_dir/stderr.txt"
  VERDICT_EXIT=0
  "$PLAN_READER" pr-breakdown "$@" >"$out_file" 2>"$err_file" || VERDICT_EXIT=$?
  VERDICT_OUT=$(cat "$out_file")
}

# write_plan - writes the given PR-Breakdown-section body to a
# fresh plan fixture under work_dir, returns its path via
# stdout.
write_plan() {
  local name="$1" body="$2"
  local path="$work_dir/$name.md"
  printf '## PR Breakdown\n\n%s\n' "$body" > "$path"
  printf '%s' "$path"
}

it_should_fail_closed_when_a_backtick_fence_is_left_open_at_eof() {
  local fixture="$work_dir/unclosed-backtick.md"
  printf '## PR Breakdown\n\n1. **PR-1** - Naming and validators. Tasks: 1.\n\n```\nunclosed fence\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when a \`\`\` fence is left open at EOF (exit code)" "2" "$VERDICT_EXIT"
}

it_should_fail_closed_when_a_tilde_fence_is_left_open_at_eof() {
  local fixture="$work_dir/unclosed-tilde.md"
  printf '## PR Breakdown\n\n1. **PR-1** - Naming and validators. Tasks: 1.\n\n~~~\nunclosed fence\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when a ~~~ fence is left open at EOF (exit code)" "2" "$VERDICT_EXIT"
}

it_should_emit_one_tsv_line_per_pr_n_entry_for_a_normal_multi_pr_plan() {
  local fixture
  fixture=$(write_plan "happy-multi-pr" '1. **PR-1** - Naming and validators. Tasks: 1, 2, 3. Depends on: none.
2. **PR-2** - Worktree hygiene. Tasks: 4. Depends on: none.
3. **PR-3** - Core loop. Tasks: 5, 6, 7. Depends on: PR-1, PR-2.')
  run_script "$fixture"
  assert_eq "should emit one TSV line per PR-N entry for a normal multi-PR plan (exit code)" "0" "$VERDICT_EXIT"
  local expected
  expected=$(printf 'PR-1\t1, 2, 3\t\t\nPR-2\t4\t\t\nPR-3\t5, 6, 7\tPR-1,PR-2\t')
  assert_eq "should emit one TSV line per PR-N entry for a normal multi-PR plan (TSV body)" "$expected" "$VERDICT_OUT"
}

it_should_report_nothing_to_parse_for_a_single_pr_plan() {
  local path="$work_dir/single-pr.md"
  printf '## PR Breakdown\n\nSingle PR.\n' > "$path"
  run_script "$path"
  assert_eq "should report nothing to parse for a Single PR. plan (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should report nothing to parse for a Single PR. plan (no stdout)" "" "$VERDICT_OUT"
}

it_should_emit_an_empty_deps_field_for_a_pr_with_no_dependencies() {
  local fixture
  fixture=$(write_plan "corner-no-deps" '1. **PR-1** - Naming and validators. Tasks: 1. Depends on: none.')
  run_script "$fixture"
  assert_eq "should emit an empty deps field for a PR with no dependencies (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should emit an empty deps field for a PR with no dependencies (TSV body)" "$(printf 'PR-1\t1\t\t')" "$VERDICT_OUT"
}

it_should_emit_every_dependency_for_a_pr_with_a_diamond_dependency() {
  local fixture
  fixture=$(write_plan "corner-diamond" '1. **PR-1** - First slice. Tasks: 1. Depends on: none.
2. **PR-2** - Second slice. Tasks: 2. Depends on: none.
3. **PR-3** - Diamond merge. Tasks: 3. Depends on: PR-1, PR-2.')
  run_script "$fixture"
  assert_eq "should emit every dependency for a PR with a diamond dependency (exit code)" "0" "$VERDICT_EXIT"
  local diamond_line
  diamond_line=$(printf '%s\n' "$VERDICT_OUT" | awk -F'\t' '$1 == "PR-3" { print; exit }')
  assert_eq "should emit every dependency for a PR with a diamond dependency (deps field)" "$(printf 'PR-3\t3\tPR-1,PR-2\t')" "$diamond_line"
}

it_should_emit_the_branch_name_from_a_pushed_prs_branch_clause() {
  local fixture
  fixture=$(write_plan "happy-branch-clause" '1. **[Done] PR-1** - Naming and validators. Tasks: 1. Depends on: none. Branch: `feat-naming/pr1`.
2. **PR-2** - Core loop. Tasks: 2. Depends on: PR-1.')
  run_script "$fixture"
  assert_eq "should emit the branch name from a pushed PR Branch: clause (exit code)" "0" "$VERDICT_EXIT"
  local expected
  expected=$(printf 'PR-1\t1\t\tfeat-naming/pr1\nPR-2\t2\tPR-1\t')
  assert_eq "should emit the branch name from a pushed PR Branch: clause, and an empty branch field for a PR that has not pushed (TSV body)" "$expected" "$VERDICT_OUT"
}

it_should_keep_a_branch_name_containing_periods_intact() {
  local fixture
  fixture=$(write_plan "corner-branch-with-periods" '1. **[Done] PR-1** - Release cut. Tasks: 1. Depends on: none. Branch: `release/1.2.3`.')
  run_script "$fixture"
  assert_eq "should keep a branch name containing periods intact (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should keep a branch name containing periods intact (branch field)" "$(printf 'PR-1\t1\t\trelease/1.2.3')" "$VERDICT_OUT"
}

it_should_exit_1_when_no_pr_breakdown_section_exists() {
  local path="$work_dir/no-section.md"
  printf '## Other Section\n\nsome content\n' > "$path"
  run_script "$path"
  assert_eq "should exit 1 when no PR Breakdown section exists (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should exit 1 when no PR Breakdown section exists (no stdout)" "" "$VERDICT_OUT"
}

it_should_exit_2_when_pr_breakdown_exists_but_no_pr_entries() {
  local path="$work_dir/no-pr-entries.md"
  printf '## PR Breakdown\n\nSome prose without PR entries.\n' > "$path"
  run_script "$path"
  assert_eq "should exit 2 when PR Breakdown exists but no PR-N entries (exit code)" "2" "$VERDICT_EXIT"
}

it_should_exit_2_on_wrong_arg_count() {
  run_script
  assert_eq "should exit 2 when called with 0 arguments" "2" "$VERDICT_EXIT"

  run_script "$work_dir/dummy1.md" "$work_dir/dummy2.md"
  assert_eq "should exit 2 when called with 2 arguments" "2" "$VERDICT_EXIT"
}

it_should_exit_2_when_the_plan_file_does_not_exist() {
  run_script "$work_dir/does-not-exist.md"
  assert_eq "should exit 2 when the plan file does not exist" "2" "$VERDICT_EXIT"
}

it_should_parse_a_pr_entry_with_no_tasks_or_depends_clauses() {
  local fixture
  fixture=$(write_plan "pr-with-minimal-format" '1. **PR-1** - A simple PR.')
  run_script "$fixture"
  assert_eq "should parse PR with no Tasks or Depends fields (exit code)" "0" "$VERDICT_EXIT"
  local expected
  expected=$(printf 'PR-1\t\t\t')
  assert_eq "should parse PR with no Tasks or Depends fields (TSV body)" "$expected" "$VERDICT_OUT"
}

it_should_emit_one_tsv_line_per_pr_when_each_pr_is_its_own_heading() {
  local fixture
  fixture=$(write_plan "happy-heading-grammar" '### PR-1. Naming and validators

**Tasks**: 1, 2, 3

**Depends on**: none

### PR-2. [Done] Core loop

**Tasks**: 4

**Depends on**: PR-1

**Branch**: `feat-core/pr2`')
  run_script "$fixture"
  assert_eq "should emit one TSV line per PR when each PR is its own heading (exit code)" "0" "$VERDICT_EXIT"
  local expected
  expected=$(printf 'PR-1\t1, 2, 3\t\t\nPR-2\t4\tPR-1\tfeat-core/pr2')
  assert_eq "should emit one TSV line per PR when each PR is its own heading, with every field on its own line (TSV body)" "$expected" "$VERDICT_OUT"
}

it_should_ignore_a_bolded_pr_label_inside_an_entrys_prose() {
  local fixture
  fixture=$(write_plan "corner-bolded-pr-in-prose" '### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

Sequenced ahead of **PR-4** so the validators land first. Depends on: PR-7 is the shape we rejected.')
  run_script "$fixture"
  assert_eq "should ignore a bolded PR label inside an entry prose paragraph (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should ignore a bolded PR label inside an entry prose paragraph, and the dependency it names (TSV body)" "$(printf 'PR-1\t1\t\t')" "$VERDICT_OUT"
}

it_should_read_a_legacy_one_line_entry_whose_clauses_wrap_to_the_next_line() {
  local fixture
  fixture=$(write_plan "corner-legacy-wrapped-entry" '1. **PR-1** - Decision tooling, grouped so the riskiest conversion lands first.
Tasks: 3, 4, 10. Depends on: PR-2.')
  run_script "$fixture"
  assert_eq "should read a legacy one-line entry whose clauses wrap to the next physical line (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should read a legacy one-line entry whose clauses wrap to the next physical line (TSV body)" "$(printf 'PR-1\t3, 4, 10\tPR-2\t')" "$VERDICT_OUT"
}

it_should_keep_reading_prs_after_a_fenced_line_that_starts_with_a_section_heading_marker() {
  local fixture
  fixture=$(write_plan "fenced-section-heading" '1. **PR-1** - Naming and validators. Tasks: 1, 2, 3. Depends on: none.

```
## Not a real heading, just sample doc text quoted in the fence
```

2. **PR-2** - Worktree hygiene. Tasks: 4. Depends on: none.')
  run_script "$fixture"
  assert_eq "should keep reading PRs after a fenced line that starts with a section heading marker (exit code)" "0" "$VERDICT_EXIT"
  local expected
  expected=$(printf 'PR-1\t1, 2, 3\t\t\nPR-2\t4\t\t')
  assert_eq "should keep reading PRs after a fenced line that starts with a section heading marker (TSV body)" "$expected" "$VERDICT_OUT"
}

it_should_ignore_a_fenced_pr_n_heading_shown_as_sample_markup() {
  local fixture
  fixture=$(write_plan "fenced-entry-heading" '### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

Written like:
```
### PR-9. Example heading shown as sample markup

**Tasks**: 9
```
')
  run_script "$fixture"
  assert_eq "should ignore a fenced PR-N heading shown as sample markup (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should ignore a fenced PR-N heading shown as sample markup, emitting only the real entry (TSV body)" "$(printf 'PR-1\t1\t\t')" "$VERDICT_OUT"
}

it_should_keep_reading_prs_after_a_longer_fence_that_wraps_a_shorter_fenced_sample() {
  local fixture
  fixture=$(write_plan "nested-longer-fence-heading" '### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

`````markdown
````mermaid
## Heading quoted as sample markup inside the nested block
````
`````

### PR-2. Core loop

**Tasks**: 2

**Depends on**: PR-1')
  run_script "$fixture"
  assert_eq "should keep reading PRs after a five-backtick fence wrapping a four-backtick sample that quotes a '## ' line (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should keep reading PRs after a five-backtick fence wrapping a four-backtick sample that quotes a '## ' line (TSV body)" "$(printf 'PR-1\t1\t\t\nPR-2\t2\tPR-1\t')" "$VERDICT_OUT"
}

it_should_ignore_a_pr_n_heading_quoted_inside_a_longer_fence_wrapping_a_shorter_sample() {
  local fixture
  fixture=$(write_plan "nested-longer-fence-entry" '### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

`````markdown
````mermaid
### PR-9. Phantom entry quoted as sample markup

**Tasks**: 9
````
`````
')
  run_script "$fixture"
  assert_eq "should ignore a PR-N heading quoted inside a nested four-backtick sample within a five-backtick fence (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should ignore a PR-N heading quoted inside a nested four-backtick sample within a five-backtick fence (TSV body)" "$(printf 'PR-1\t1\t\t')" "$VERDICT_OUT"
}

it_should_not_close_a_fence_on_an_inner_line_that_carries_an_info_string() {
  local fixture
  fixture=$(write_plan "info-string-closer" '### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

```
```mermaid
### PR-9. Phantom entry quoted as sample markup

**Tasks**: 9
```

### PR-2. Core loop

**Tasks**: 2

**Depends on**: PR-1')
  run_script "$fixture"
  assert_eq "should not close a fence on a line carrying an info string, so the quoted PR-N heading stays ignored (TSV body)" "$(printf 'PR-1\t1\t\t\nPR-2\t2\tPR-1\t')" "$VERDICT_OUT"
}

legacy_list_with_fenced_heading='1. **PR-1** - Naming and validators. Tasks: 1, 2. Depends on: none.

Each later PR could also be written as its own heading:
```
### PR-9. Example heading shown as sample markup
```

2. **PR-2** - Core loop. Tasks: 3. Depends on: PR-1. Branch: `feat-core/pr2`.'

it_should_keep_reading_a_numbered_pr_list_when_a_fenced_example_shows_a_pr_heading() {
  local fixture
  fixture=$(write_plan "legacy-fenced-heading" "$legacy_list_with_fenced_heading")
  run_script "$fixture"
  assert_eq "should keep reading a numbered PR list when a fenced example shows a PR heading (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should keep reading a numbered PR list when a fenced example shows a PR heading (TSV body)" "$(printf 'PR-1\t1, 2\t\t\nPR-2\t3\tPR-1\tfeat-core/pr2')" "$VERDICT_OUT"
}

it_should_give_the_same_numbered_pr_rows_through_the_plan_reader_when_a_fenced_example_shows_a_pr_heading() {
  local fixture
  fixture=$(write_plan "legacy-fenced-heading-reader" "$legacy_list_with_fenced_heading")
  run_reader "$fixture"
  assert_eq "should give the same numbered PR rows through the plan reader when a fenced example shows a PR heading (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should give the same numbered PR rows through the plan reader when a fenced example shows a PR heading (TSV body)" "$(printf 'PR-1\t1, 2\t\t\nPR-2\t3\tPR-1\tfeat-core/pr2')" "$VERDICT_OUT"
}

it_should_keep_reading_pr_headings_when_an_entrys_prose_bolds_another_pr() {
  local fixture
  fixture=$(write_plan "heading-with-bold-reference" '### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

### PR-2. Core loop

Builds on **PR-1** once it merges.

**Tasks**: 2

**Depends on**: PR-1')
  run_reader "$fixture"
  assert_eq "should keep reading PR headings through the plan reader when an entry's prose bolds another PR (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should keep reading PR headings through the plan reader when an entry's prose bolds another PR (TSV body)" "$(printf 'PR-1\t1\t\t\nPR-2\t2\tPR-1\t')" "$VERDICT_OUT"
}

it_should_fail_closed_naming_the_opener_when_a_fence_after_the_pr_breakdown_never_closes() {
  local fixture="$work_dir/unclosed-after-section.md"
  printf '## PR Breakdown\n\n1. **PR-1** - Naming and validators. Tasks: 1. Depends on: none.\n\n## Risks\n\nSample:\n~~~\nnever closed\n' > "$fixture"
  run_script "$fixture"
  assert_eq "should fail closed when a fence after the PR Breakdown never closes (exit code)" "2" "$VERDICT_EXIT"
  assert_eq "should print no PR rows when a fence after the PR Breakdown never closes (stdout)" "" "$VERDICT_OUT"
  assert_eq "should name the fence opener line and plan path when a fence after the PR Breakdown never closes (stderr)" "error: unclosed code fence opened at line 8 in $fixture" "$(cat "$work_dir/stderr.txt")"
}

it_should_emit_one_tsv_line_per_pr_n_entry_for_a_normal_multi_pr_plan
it_should_emit_one_tsv_line_per_pr_when_each_pr_is_its_own_heading
it_should_ignore_a_bolded_pr_label_inside_an_entrys_prose
it_should_read_a_legacy_one_line_entry_whose_clauses_wrap_to_the_next_line
it_should_report_nothing_to_parse_for_a_single_pr_plan
it_should_emit_an_empty_deps_field_for_a_pr_with_no_dependencies
it_should_emit_every_dependency_for_a_pr_with_a_diamond_dependency
it_should_emit_the_branch_name_from_a_pushed_prs_branch_clause
it_should_keep_a_branch_name_containing_periods_intact
it_should_exit_1_when_no_pr_breakdown_section_exists
it_should_exit_2_when_pr_breakdown_exists_but_no_pr_entries
it_should_exit_2_on_wrong_arg_count
it_should_exit_2_when_the_plan_file_does_not_exist
it_should_parse_a_pr_entry_with_no_tasks_or_depends_clauses
it_should_keep_reading_prs_after_a_fenced_line_that_starts_with_a_section_heading_marker
it_should_ignore_a_fenced_pr_n_heading_shown_as_sample_markup
it_should_fail_closed_when_a_backtick_fence_is_left_open_at_eof
it_should_fail_closed_when_a_tilde_fence_is_left_open_at_eof
it_should_keep_reading_prs_after_a_longer_fence_that_wraps_a_shorter_fenced_sample
it_should_ignore_a_pr_n_heading_quoted_inside_a_longer_fence_wrapping_a_shorter_sample
it_should_not_close_a_fence_on_an_inner_line_that_carries_an_info_string
it_should_keep_reading_a_numbered_pr_list_when_a_fenced_example_shows_a_pr_heading
it_should_give_the_same_numbered_pr_rows_through_the_plan_reader_when_a_fenced_example_shows_a_pr_heading
it_should_keep_reading_pr_headings_when_an_entrys_prose_bolds_another_pr
it_should_fail_closed_naming_the_opener_when_a_fence_after_the_pr_breakdown_never_closes

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
