#!/usr/bin/env bash
# test-check-tasks-dag.sh - plain-bash test file for
# check-tasks-dag.sh.
#
# Usage:
#   bash test-check-tasks-dag.sh
#
# Exits 0 when every assertion passes, non-zero otherwise.
# No bats dependency by design, matching the other scripts in
# this skill's test suite.

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$script_dir/check-tasks-dag.sh"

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

# assert_contains - inline assert helper: checks that a
# captured stream carries an expected substring.
assert_contains() {
  local description="$1" needle="$2" haystack="$3"
  if [[ "$haystack" == *"$needle"* ]]; then
    pass_count=$((pass_count + 1))
    printf 'ok - %s\n' "$description"
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - %s\n  expected: %s\n  actual:   %s\n' "$description" "$needle" "$haystack"
  fi
}

# run_script - invokes check-tasks-dag.sh against a plan-file
# fixture, capturing stderr/exit code into
# VERDICT_ERR/VERDICT_EXIT (stdout is discarded - these tests
# assert on exit code and diagnostic presence only).
run_script() {
  local plan_file="$1"
  local err_file="$work_dir/stderr.txt"
  bash "$SCRIPT" "$plan_file" >/dev/null 2>"$err_file"
  VERDICT_EXIT=$?
  VERDICT_ERR=$(cat "$err_file")
}

# write_plan - writes the given Task-Breakdown-section body to a
# fresh plan fixture under work_dir, returns its path via
# stdout.
write_plan() {
  local name="$1" body="$2"
  local path="$work_dir/$name.md"
  printf '## Task Breakdown\n\n%s\n' "$body" > "$path"
  printf '%s' "$path"
}

it_should_pass_when_every_task_dependency_resolves_to_a_real_non_cyclic_task_id() {
  local fixture
  fixture=$(write_plan "happy-resolves" '### 1. [Done] First task

**Depends on**: none

### 2. New second task

**Depends on**:
- Task 1

### 3. New third task

**Depends on**:
- Task 1
- Task 2')
  run_script "$fixture"
  assert_eq "should pass when every task dependency resolves to a real, non-cyclic task id" "0" "$VERDICT_EXIT"
}

it_should_pass_when_no_task_declares_a_depends_on_entry_fully_independent_task_list() {
  local fixture
  fixture=$(write_plan "independent" '### 1. New first task

**Depends on**: none

### 2. New second task

**Depends on**: none

### 3. New third task

**Depends on**: none')
  run_script "$fixture"
  assert_eq "should pass when no task declares a Depends on entry (fully independent task list)" "0" "$VERDICT_EXIT"
}

it_should_accept_a_bare_depends_on_followed_by_a_lone_none_bullet_as_no_dependencies() {
  local fixture
  fixture=$(write_plan "none-bullet" '### 1. New first task

**Depends on**:
- none

### 2. New second task

**Depends on**:
- Task 1')
  run_script "$fixture"
  assert_eq "should accept a bare Depends on followed by a lone none bullet as no dependencies (exit code)" "0" "$VERDICT_EXIT"
}

it_should_reject_a_none_bullet_listed_before_a_task_bullet_under_the_same_depends_on() {
  local fixture
  fixture=$(write_plan "none-then-task" '### 1. New first task

**Depends on**: none

### 2. New second task

**Depends on**:
- none
- Task 1')
  run_script "$fixture"
  assert_eq "should reject a none bullet listed before a Task bullet under the same Depends on (exit code)" "1" "$VERDICT_EXIT"
  assert_contains "should reject a none bullet listed before a Task bullet under the same Depends on (names the offending task)" "Task 2" "$VERDICT_ERR"
}

it_should_reject_a_none_bullet_listed_after_a_task_bullet_under_the_same_depends_on() {
  local fixture
  fixture=$(write_plan "task-then-none" '### 1. New first task

**Depends on**: none

### 2. New second task

**Depends on**:
- Task 1
- none')
  run_script "$fixture"
  assert_eq "should reject a none bullet listed after a Task bullet under the same Depends on (exit code)" "1" "$VERDICT_EXIT"
  assert_contains "should reject a none bullet listed after a Task bullet under the same Depends on (names the offending task)" "Task 2" "$VERDICT_ERR"
}

it_should_detect_a_two_task_cycle_when_task_1_depends_on_task_2_and_task_2_depends_on_task_1() {
  local fixture
  fixture=$(write_plan "cycle" '### 1. New first task

**Depends on**:
- Task 2

### 2. New second task

**Depends on**:
- Task 1')
  run_script "$fixture"
  assert_eq "should detect a two-task cycle when Task 1 depends on Task 2 and Task 2 depends on Task 1 (exit code)" "1" "$VERDICT_EXIT"
  if [ -n "$VERDICT_ERR" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - should detect a two-task cycle when Task 1 depends on Task 2 and Task 2 depends on Task 1 (diagnostic present)\n'
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - should detect a two-task cycle when Task 1 depends on Task 2 and Task 2 depends on Task 1 (diagnostic present)\n'
  fi
}

it_should_detect_a_dangling_reference_when_a_task_depends_on_a_task_id_absent_from_the_task_breakdown() {
  local fixture
  fixture=$(write_plan "dangling" '### 1. New first task

**Depends on**: none

### 2. New second task

**Depends on**:
- Task 9')
  run_script "$fixture"
  assert_eq "should detect a dangling reference when a task depends on a task id absent from the Task Breakdown (exit code)" "1" "$VERDICT_EXIT"
  if [ -n "$VERDICT_ERR" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - should detect a dangling reference when a task depends on a task id absent from the Task Breakdown (diagnostic present)\n'
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - should detect a dangling reference when a task depends on a task id absent from the Task Breakdown (diagnostic present)\n'
  fi
}

it_should_detect_a_duplicate_label_when_two_task_breakdown_entries_share_the_same_task_number() {
  local fixture
  fixture=$(write_plan "duplicate" '### 1. New first task

**Depends on**: none

### 1. New duplicate task

**Depends on**: none')
  run_script "$fixture"
  assert_eq "should detect a duplicate label when two Task Breakdown entries share the same task number (exit code)" "1" "$VERDICT_EXIT"
  if [ -n "$VERDICT_ERR" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - should detect a duplicate label when two Task Breakdown entries share the same task number (diagnostic present)\n'
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - should detect a duplicate label when two Task Breakdown entries share the same task number (diagnostic present)\n'
  fi
}

it_should_reject_a_task_that_names_its_dependencies_inline_instead_of_as_task_bullets() {
  local fixture
  fixture=$(write_plan "inline-deps" '### 1. New first task

**Depends on**: none

### 2. New second task

**Depends on**: Task 1')
  run_script "$fixture"
  assert_eq "should reject a task that names its dependencies inline instead of as Task bullets (exit code)" "1" "$VERDICT_EXIT"
  assert_contains "should reject a task that names its dependencies inline instead of as Task bullets (names the offending task)" "Task 2" "$VERDICT_ERR"
  assert_contains "should reject a task that names its dependencies inline instead of as Task bullets (names the canonical grammar)" "- Task N" "$VERDICT_ERR"
}

it_should_reject_a_task_whose_depends_on_opens_with_a_bare_colon_and_lists_no_task_bullet() {
  local fixture
  fixture=$(write_plan "bare-colon" '### 1. New first task

**Depends on**:

### 2. New second task

**Depends on**: none')
  run_script "$fixture"
  assert_eq "should reject a task whose Depends on opens with a bare colon and lists no Task bullet (exit code)" "1" "$VERDICT_EXIT"
  assert_contains "should reject a task whose Depends on opens with a bare colon and lists no Task bullet (names the offending task)" "Task 1" "$VERDICT_ERR"
}

it_should_report_a_blank_line_between_depends_on_and_its_bullet_as_a_plan_finding() {
  local fixture
  fixture=$(write_plan "blank-before-bullet" '### 1. First task

**Depends on**:

- none

### 2. Second task

**Depends on**:
- Task 1')
  run_script "$fixture"
  assert_eq "should report a blank line between Depends on and its bullet as a plan finding (exit code)" "1" "$VERDICT_EXIT"
  assert_contains "should report a blank line between Depends on and its bullet as a plan finding (names the unparsable task)" "unparsable **Depends on** field in: Task 1" "$VERDICT_ERR"
}

# Regression: under pipefail, grep -q quitting on an early
# match broke the pipe its printf writer still wrote to, so a
# real task read as a dangling reference once the task ids
# outgrew the 64KB pipe buffer (50000 ids, ~290KB here).
it_should_pass_when_a_task_depends_on_an_early_task_of_a_very_long_task_breakdown() {
  local fixture tasks
  tasks=$(awk 'BEGIN { print "### 1. Wire the gate\n\n**Depends on**: none\n"; print "### 2. Report the diffs\n\n**Depends on**:\n- Task 1\n"; for (i = 3; i <= 50000; i++) printf "### %d. Ship rollout slice %d\n\n**Depends on**: none\n\n", i, i }')
  fixture=$(write_plan "long-breakdown" "$tasks")
  run_script "$fixture"
  assert_eq "should pass when a task depends on an early task of a very long Task Breakdown" "0" "$VERDICT_EXIT"
}

it_should_pass_when_a_task_depends_on_an_early_task_of_a_very_long_task_breakdown
it_should_pass_when_every_task_dependency_resolves_to_a_real_non_cyclic_task_id
it_should_pass_when_no_task_declares_a_depends_on_entry_fully_independent_task_list
it_should_reject_a_task_that_names_its_dependencies_inline_instead_of_as_task_bullets
it_should_reject_a_task_whose_depends_on_opens_with_a_bare_colon_and_lists_no_task_bullet
it_should_accept_a_bare_depends_on_followed_by_a_lone_none_bullet_as_no_dependencies
it_should_reject_a_none_bullet_listed_before_a_task_bullet_under_the_same_depends_on
it_should_reject_a_none_bullet_listed_after_a_task_bullet_under_the_same_depends_on
it_should_detect_a_two_task_cycle_when_task_1_depends_on_task_2_and_task_2_depends_on_task_1
it_should_detect_a_dangling_reference_when_a_task_depends_on_a_task_id_absent_from_the_task_breakdown
it_should_detect_a_duplicate_label_when_two_task_breakdown_entries_share_the_same_task_number
it_should_report_a_blank_line_between_depends_on_and_its_bullet_as_a_plan_finding

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
