#!/usr/bin/env bash
set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$script_dir/check-test-distribution.py"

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

assert_contains() {
  local description="$1" haystack="$2" needle="$3"
  if grep -qF -- "$needle" <<<"$haystack"; then
    pass_count=$((pass_count + 1))
    printf 'ok - %s\n' "$description"
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - %s\n  missing text: %s\n  actual:\n%s\n' "$description" "$needle" "$haystack"
  fi
}

run_script() {
  local plan_file="$1"
  local err_file="$work_dir/stderr.txt"
  "$SCRIPT" "$plan_file" >/dev/null 2>"$err_file"
  VERDICT_EXIT=$?
  VERDICT_ERR=$(cat "$err_file")
}

# write_plan - writes a fresh plan fixture under work_dir from
# its two moving parts (the Test Design body and the Task
# Breakdown body), returns its path via stdout.
#
# Both gates' regions live in one file, so every case here
# differs only in the two bodies that decide the verdict.
write_plan() {
  local name="$1" design_body="$2" task_body="$3"
  local path="$work_dir/$name.md"
  printf '# Plan: %s\n\n## Test Design\n\n%s\n\n## Task Breakdown\n\n%s\n' \
    "$name" "$design_body" "$task_body" > "$path"
  printf '%s' "$path"
}

MATCHING_DESIGN='```
// scripts/tests/test-check-test-distribution.sh
describe("checkTestDistribution", () => {
  // Happy cases
  it("should report every designed test as distributed when the two regions agree");
  // Failure scenarios
  it("should report the orphan title when a designed test reaches no task");
});
```'

it_should_pass_when_the_test_design_section_is_the_n_a_escape_with_a_reason() {
  local fixture
  fixture=$(write_plan "n-a-escape" \
    'N/A - no spec, and no executable behavior.' \
    '### 1. Rewrite the note-taking rules

**Tests (planned)**: N/A - documentation-only edit.')
  run_script "$fixture"
  assert_eq "should pass when the Test Design section is the N/A escape with a reason" "0" "$VERDICT_EXIT"
}

# The per-task `**Tests (planned)**:` field is dropped from the
# plan shape (references/plan-tasks-and-appendix.md), so on an
# N/A Test Design a task without the field plans no test.
it_should_pass_when_the_test_design_is_the_n_a_escape_and_a_task_has_no_tests_planned_field() {
  local fixture
  fixture=$(write_plan "n-a-no-field" \
    'N/A - no spec, terraform-only change.' \
    '### 1. Add the dashboard widgets

**Depends on**: none')
  run_script "$fixture"
  assert_eq "should pass when the Test Design section is the N/A escape and a task has no Tests (planned) field" "0" "$VERDICT_EXIT"
}

# Word-boundary guard: the escape is the literal "N/A", so a
# section body that merely starts with those letters is still an
# unusable Test Design.
it_should_fail_when_the_test_design_body_starts_with_n_a_x_rather_than_the_escape() {
  local fixture
  fixture=$(write_plan "n-a-x" \
    'N/Ax - a typo, not the template escape.' \
    '### 1. Rewrite the note-taking rules

**Tests (planned)**: N/A - documentation-only edit.')
  run_script "$fixture"
  assert_eq "should fail when the Test Design section body starts with N/Ax rather than the N/A escape" "1" "$VERDICT_EXIT"
}

# The escape is a CONJUNCTION, not a one-sided claim: it stands
# only when both regions agree there is nothing to test.
#
# A plan asserting "no executable behavior" in Test Design while
# a task still plans a real test is genuine drift between the
# two regions - exactly the case a one-sided escape would wave
# through.
it_should_fail_when_the_test_design_is_the_n_a_escape_but_a_task_still_plans_a_real_test() {
  local fixture
  fixture=$(write_plan "n-a-design-real-task-test" \
    'N/A - no spec, and no executable behavior.' \
    '### 1. Rewrite the note-taking rules

**Tests (planned)**: N/A - documentation-only edit.

### 2. Add the deduplication helper

**Tests (planned)**:
- "checkTestDistribution > happy > should report every designed test as distributed when the two regions agree"')
  run_script "$fixture"
  assert_eq "should fail when the Test Design section is the N/A escape but a task still plans a real test (exit code)" \
    "1" "$VERDICT_EXIT"

  # The offending title is the whole payload of this verdict -
  # without it the author cannot tell which task contradicts the
  # N/A claim.
  case "$VERDICT_ERR" in
    *"should report every designed test as distributed when the two regions agree"*)
      pass_count=$((pass_count + 1))
      printf 'ok - should name the task-planned title when the Test Design section is the N/A escape\n'
      ;;
    *)
      fail_count=$((fail_count + 1))
      printf 'not ok - should name the task-planned title when the Test Design section is the N/A escape\n  actual:   %s\n' \
        "$VERDICT_ERR"
      ;;
  esac
}

# The mirror of the case above: agreement must hold in the other
# direction too, so an all-N/A task breakdown cannot silently
# drop designed tests.
it_should_fail_when_the_test_design_lists_real_titles_but_every_task_is_n_a() {
  local fixture
  fixture=$(write_plan "real-design-all-n-a-tasks" "$MATCHING_DESIGN" \
    '### 1. Wire the gate

**Tests (planned)**: N/A - documentation-only edit.

### 2. Report the diffs

**Tests (planned)**: N/A - documentation-only edit.')
  run_script "$fixture"
  assert_eq "should fail when the Test Design section lists real titles but every task is N/A (exit code)" \
    "1" "$VERDICT_EXIT"

  # Pins the REASON, not just the code: an empty set B once
  # tripped `set -eo pipefail` and killed the run with no
  # output, which reads as this same exit 1 while checking
  # nothing.
  case "$VERDICT_ERR" in
    *"should report every designed test as distributed when the two regions agree"*)
      pass_count=$((pass_count + 1))
      printf 'ok - should name the orphaned designed title when every task is N/A\n'
      ;;
    *)
      fail_count=$((fail_count + 1))
      printf 'not ok - should name the orphaned designed title when every task is N/A\n  actual:   %s\n' \
        "$VERDICT_ERR"
      ;;
  esac
}

it_should_fail_when_the_plan_has_no_test_design_section_at_all() {
  local path="$work_dir/no-design-section.md"
  printf '# Plan: no design section\n\n## Task Breakdown\n\n### 1. Ship the thing\n\n**Tests (planned)**: N/A - documentation-only edit.\n' > "$path"
  run_script "$path"
  assert_eq "should fail when the plan has no Test Design section at all" "1" "$VERDICT_EXIT"
}

it_should_fail_when_the_test_design_body_is_prose_with_no_titles_and_no_escape() {
  local fixture
  fixture=$(write_plan "prose-design" \
    'We will figure out the test list once the refactor settles.' \
    '### 1. Ship the thing

**Tests (planned)**: N/A - documentation-only edit.')
  run_script "$fixture"
  assert_eq "should fail when the Test Design section has prose but no it() titles and no N/A escape" "1" "$VERDICT_EXIT"
}

it_should_pass_when_every_designed_test_appears_in_a_tasks_planned_test_list() {
  local fixture
  fixture=$(write_plan "matching" "$MATCHING_DESIGN" \
    '### 1. Wire the gate

**Tests (planned)**:
- "checkTestDistribution > happy > should report every designed test as distributed when the two regions agree"

### 2. Report the diffs

**Tests (planned)**:
- "checkTestDistribution > failure > should report the orphan title when a designed test reaches no task"')
  run_script "$fixture"
  assert_eq "should pass when every designed test appears in a task's planned-test list" "0" "$VERDICT_EXIT"
}

it_should_fail_when_a_task_lists_a_test_absent_from_the_test_design_section() {
  local fixture
  fixture=$(write_plan "invented-title" "$MATCHING_DESIGN" \
    '### 1. Wire the gate

**Tests (planned)**:
- "checkTestDistribution > happy > should report every designed test as distributed when the two regions agree"

### 2. Report the diffs

**Tests (planned)**:
- "checkTestDistribution > failure > should shout loudly when a title was never designed"')
  run_script "$fixture"
  assert_eq "should fail when a task lists a test absent from the Test Design section (exit code)" "1" "$VERDICT_EXIT"
  if [ -n "$VERDICT_ERR" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - should fail when a task lists a test absent from the Test Design section (diagnostic present)\n'
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - should fail when a task lists a test absent from the Test Design section (diagnostic present)\n'
  fi
}

# Annotated-form fixture: every it() carries an inline `// T<n>`
# annotation naming the task that will write it, so there is no
# separate per-task `**Tests (planned)**:` list left for a task
# heading to carry.
ANNOTATED_DESIGN='```
describe("checkTestDistribution", () => {
  // Happy cases
  it("should report every designed test as distributed when the two regions agree");   // T1
  // Failure scenarios
  it("should report the orphan title when a designed test reaches no task");   // T2
});
```'

it_should_pass_in_annotated_form_when_every_it_carries_a_t_token_naming_a_real_task() {
  local fixture
  fixture=$(write_plan "annotated-matching" "$ANNOTATED_DESIGN" \
    '### 1. Wire the gate

No Tests (planned) bullet needed - the T1 annotation on the it() above already names this task.

### 2. Report the diffs

No Tests (planned) bullet needed - the T2 annotation on the it() above already names this task.')
  run_script "$fixture"
  assert_eq "should pass in annotated form when every it() carries a T<n> token naming a real task" "0" "$VERDICT_EXIT"
}

it_should_fail_in_annotated_form_when_an_it_carries_no_t_token() {
  local fixture design
  design='```
describe("checkTestDistribution", () => {
  // Happy cases
  it("should report every designed test as distributed when the two regions agree");   // T1
  // Failure scenarios
  it("should report the orphan title when a designed test reaches no task");
});
```'
  fixture=$(write_plan "annotated-missing-t" "$design" \
    '### 1. Wire the gate

### 2. Report the diffs')
  run_script "$fixture"
  assert_eq "should fail in annotated form when an it() carries no T<n> token (exit code)" "1" "$VERDICT_EXIT"
  assert_contains "should fail in annotated form when an it() carries no T<n> token (names the unassigned title)" \
    "$VERDICT_ERR" "should report the orphan title when a designed test reaches no task"
}

it_should_fail_in_annotated_form_when_a_t_token_names_a_task_the_task_breakdown_never_defines() {
  local fixture design
  design='```
describe("checkTestDistribution", () => {
  // Happy cases
  it("should report every designed test as distributed when the two regions agree");   // T1
  // Failure scenarios
  it("should report the orphan title when a designed test reaches no task");   // T9
});
```'
  fixture=$(write_plan "annotated-invented-task" "$design" \
    '### 1. Wire the gate

### 2. Report the diffs')
  run_script "$fixture"
  assert_eq "should fail in annotated form when a T<n> token names a task the Task Breakdown never defines (exit code)" \
    "1" "$VERDICT_EXIT"
  assert_contains "should fail in annotated form when a T<n> token names a task the Task Breakdown never defines (names the invented task)" \
    "$VERDICT_ERR" "T9"
}

# long_prose - prints ~280KB of plain prose, far past the
# 64KB pipe buffer.
#
# A fixture that big keeps a `printf | grep -q` writer still
# writing when grep quits on an early match.
long_prose() {
  awk 'BEGIN { for (i = 1; i <= 3000; i++) printf "Rollout note %d: the legacy consumer keeps draining its backlog meanwhile.\n", i }'
}

# Regression: under pipefail, grep -q quitting on an early
# match broke the pipe its printf writer still wrote to, so a
# real task read as missing (a T26 the plan defines was
# reported as invented on 1 of 3 runs of a 31-task plan).
it_should_pass_in_annotated_form_when_a_t_token_names_an_early_task_of_a_very_long_task_breakdown() {
  local fixture design tasks
  design='```
describe("checkTestDistribution", () => {
  // Happy cases
  it("should report every designed test as distributed when the two regions agree");   // T1
});
```'
  tasks=$(awk 'BEGIN { for (i = 1; i <= 50000; i++) printf "### %d. Ship rollout slice %d\n\n", i, i }')
  fixture=$(write_plan "annotated-long-breakdown" "$design" "$tasks")
  run_script "$fixture"
  assert_eq "should pass in annotated form when a T<n> token names an early task of a very long Task Breakdown" \
    "0" "$VERDICT_EXIT"
}

# Regression: the same broken pipe made an N/A escape followed
# by a long explanation read as no escape at all.
it_should_pass_when_the_test_design_is_the_n_a_escape_followed_by_a_very_long_explanation() {
  local fixture
  fixture=$(write_plan "n-a-long-explanation" \
    "$(printf 'N/A - no spec, and no executable behavior.\n\n%s' "$(long_prose)")" \
    '### 1. Rewrite the note-taking rules

**Tests (planned)**: N/A - documentation-only edit.')
  run_script "$fixture"
  assert_eq "should pass when the Test Design is the N/A escape followed by a very long explanation" "0" "$VERDICT_EXIT"
}

# Regression: the same broken pipe hid a task's planned tests
# when its body ran long, so the N/A conjunction passed.
it_should_fail_when_the_test_design_is_the_n_a_escape_but_a_task_with_a_very_long_body_still_plans_a_real_test() {
  local fixture
  fixture=$(write_plan "n-a-design-long-task-body" \
    'N/A - no spec, and no executable behavior.' \
    "$(printf '### 1. Add the deduplication helper\n\n**Tests (planned)**:\n- "should drop a repeated event id"\n\n**Notes**:\n\n%s' "$(long_prose)")")
  run_script "$fixture"
  assert_eq "should fail when the Test Design is the N/A escape but a task with a very long body still plans a real test" \
    "1" "$VERDICT_EXIT"
}

# A copy of the checker in a private tree whose plan reader fails its
# design-tests call with the status written to design-tests-status, and
# delegates every other subcommand to the real reader.
stub_tree="$work_dir/stub-tree"
build_stub_extractor_tree() {
  mkdir -p "$stub_tree/skills/check-spec-and-plan/scripts" "$stub_tree/scripts"
  cp "$SCRIPT" "$stub_tree/skills/check-spec-and-plan/scripts/"
  cat > "$stub_tree/scripts/read-plan-tasks" <<STUB
#!/usr/bin/env bash
if [ "\$1" = design-tests ]; then
  echo STUB-EXTRACTOR-DIAGNOSTIC >&2
  exit "\$(cat "$stub_tree/design-tests-status")"
fi
exec "$script_dir/../../../scripts/read-plan-tasks" "\$@"
STUB
  chmod +x "$stub_tree/scripts/read-plan-tasks"
}

run_stub_tree_script() {
  local err_file="$work_dir/stderr.txt"
  "$stub_tree/skills/check-spec-and-plan/scripts/check-test-distribution.py" "$1" >/dev/null 2>"$err_file"
  VERDICT_EXIT=$?
  VERDICT_ERR=$(cat "$err_file")
}

it_should_keep_the_extractors_status_and_diagnostic_when_its_failure_is_not_a_missing_section_even_on_an_n_a_test_design() {
  local fixture
  build_stub_extractor_tree
  printf '2\n' > "$stub_tree/design-tests-status"
  fixture=$(write_plan "stub-broken-extractor" \
    'N/A - no spec, terraform-only change.' \
    '### 1. Add the dashboard widgets

**Depends on**: none')
  run_stub_tree_script "$fixture"
  assert_eq "should exit with the extractor's own status 2 instead of reading the N/A escape" "2" "$VERDICT_EXIT"
  assert_contains "should replay the extractor's diagnostic" "$VERDICT_ERR" "STUB-EXTRACTOR-DIAGNOSTIC"
}

it_should_read_the_n_a_escape_when_the_extractor_reports_no_test_titles() {
  local fixture
  build_stub_extractor_tree
  printf '1\n' > "$stub_tree/design-tests-status"
  fixture=$(write_plan "stub-true-n-a" \
    'N/A - no spec, terraform-only change.' \
    '### 1. Add the dashboard widgets

**Depends on**: none')
  run_stub_tree_script "$fixture"
  assert_eq "should pass on an N/A Test Design when the extractor exits 1 for no titles" "0" "$VERDICT_EXIT"
  assert_eq "should hold back the extractor's diagnostic once the N/A escape explains it" "" "$VERDICT_ERR"
}

it_should_exit_two_when_the_extractor_cannot_be_executed() {
  local fixture
  build_stub_extractor_tree
  printf '1\n' > "$stub_tree/design-tests-status"
  chmod -x "$stub_tree/scripts/read-plan-tasks"
  fixture=$(write_plan "stub-unrunnable" \
    'N/A - no spec, terraform-only change.' \
    '### 1. Add the dashboard widgets

**Depends on**: none')
  run_stub_tree_script "$fixture"
  assert_eq "should exit 2 when the plan reader cannot be executed, instead of reading the N/A escape" "2" "$VERDICT_EXIT"
  assert_contains "should name the plan reader it could not run" "$VERDICT_ERR" "read-plan-tasks"
}

it_should_keep_the_extractors_status_and_diagnostic_when_its_failure_is_not_a_missing_section_even_on_an_n_a_test_design
it_should_read_the_n_a_escape_when_the_extractor_reports_no_test_titles
it_should_exit_two_when_the_extractor_cannot_be_executed
it_should_pass_in_annotated_form_when_a_t_token_names_an_early_task_of_a_very_long_task_breakdown
it_should_pass_when_the_test_design_is_the_n_a_escape_followed_by_a_very_long_explanation
it_should_fail_when_the_test_design_is_the_n_a_escape_but_a_task_with_a_very_long_body_still_plans_a_real_test
it_should_pass_when_the_test_design_section_is_the_n_a_escape_with_a_reason
it_should_pass_when_the_test_design_is_the_n_a_escape_and_a_task_has_no_tests_planned_field
it_should_fail_when_the_test_design_is_the_n_a_escape_but_a_task_still_plans_a_real_test
it_should_fail_when_the_test_design_lists_real_titles_but_every_task_is_n_a
it_should_fail_when_the_test_design_body_starts_with_n_a_x_rather_than_the_escape
it_should_fail_when_the_plan_has_no_test_design_section_at_all
it_should_fail_when_the_test_design_body_is_prose_with_no_titles_and_no_escape
it_should_pass_when_every_designed_test_appears_in_a_tasks_planned_test_list
it_should_fail_when_a_task_lists_a_test_absent_from_the_test_design_section
it_should_pass_in_annotated_form_when_every_it_carries_a_t_token_naming_a_real_task
it_should_fail_in_annotated_form_when_an_it_carries_no_t_token
it_should_fail_in_annotated_form_when_a_t_token_names_a_task_the_task_breakdown_never_defines

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
