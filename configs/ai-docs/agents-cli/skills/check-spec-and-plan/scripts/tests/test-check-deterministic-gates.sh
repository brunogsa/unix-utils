#!/usr/bin/env bash
# The runner resolves every gate as a sibling of itself, so
# each test copies it into a throwaway skills tree whose gates
# are stubs.
#
# A stub appends its own argv to a call log and exits with a
# code the test picked. That lets a test assert argument order
# and exit-code handling without rendering a diagram or parsing
# a real plan.

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNNER_SRC="$script_dir/check-deterministic-gates.py"

if [ "${PLAN_READER_TEST_ISOLATED-}" != 1 ]; then
  exec env -i PLAN_READER_TEST_ISOLATED=1 PATH="$PATH" LC_ALL=C bash "${BASH_SOURCE[0]}" "$@"
fi

work_dir=$(mktemp -d)
shared_dir=$(mktemp -d)
trap 'rm -rf "$work_dir" "$shared_dir"' EXIT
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
  local description="$1" needle="$2" haystack="$3"
  if [[ "$haystack" == *"$needle"* ]]; then
    pass_count=$((pass_count + 1))
    printf 'ok - %s\n' "$description"
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - %s\n  expected: %s\n  actual:   %s\n' "$description" "$needle" "$haystack"
  fi
}

assert_not_contains() {
  local description="$1" needle="$2" haystack="$3"
  if [[ "$haystack" != *"$needle"* ]]; then
    pass_count=$((pass_count + 1))
    printf 'ok - %s\n' "$description"
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - %s\n  unexpected: %s\n  actual:     %s\n' "$description" "$needle" "$haystack"
  fi
}

# The .py gate stubs are exec'd directly by the runner, and
# macOS scans every newly written executable on its first exec
# (150 to 450 ms each).
#
# One shared stub is written and exec'd once here, and every
# case links its .py gate names to it, since a link to an
# already-run file costs 17 to 20 ms.
#
# The stub reads its exit code and marker from <gate>.fixture
# beside the link.
GATE_STUB="$shared_dir/gate-stub"
cat > "$GATE_STUB" <<'STUB'
#!/usr/bin/env bash
name=${0##*/}
echo "$name $*" >> "$CALL_LOG"
{ read -r code; read -r marker; } < "${0%/*}/$name.fixture"
[ -n "$marker" ] && echo "$marker" >&2
exit "$code"
STUB
chmod +x "$GATE_STUB"
printf '0\n\n' > "$shared_dir/gate-stub.fixture"
CALL_LOG=/dev/null "$GATE_STUB"

# make_stub - writes a gate stub that logs "<name> <argv>" to
# $CALL_LOG, optionally prints a marker line to stderr, and
# exits with the code passed in.
#
# A .py name links to the shared stub and writes only its
# fixture, because writing through the link would change the
# stub for every case.
make_stub() {
  local path="$1" name="$2" code="$3" marker="${4:-}"
  if [[ "$path" == *.py ]]; then
    ln -sf "$GATE_STUB" "$path"
    printf '%s\n%s\n' "$code" "$marker" > "$path.fixture"
    return
  fi
  {
    cat <<STUB
#!/usr/bin/env bash
echo "$name \$*" >> "\$CALL_LOG"
STUB
    [ -n "$marker" ] && printf 'echo "%s" >&2\n' "$marker"
    printf 'exit %s\n' "$code"
  } > "$path"
  chmod +x "$path"
}

# build_tree - builds a fresh skills tree under work_dir whose
# gates all exit 0, copies the runner in, and sets
# TREE/RUNNER/CALL_LOG/PLAN/SPEC.
build_tree() {
  TREE="$(mktemp -d "$work_dir/tree.XXXXXX")/skills"
  local sdd="$TREE/check-spec-and-plan" doc="$TREE/../scripts"
  mkdir -p "$sdd/scripts" "$TREE/template-fixtures" "$doc"
  cat > "$doc/get-authoring-template" <<'STUB'
#!/usr/bin/env bash
template="$TEMPLATE_FIXTURES/$1-template.md"
if [ ! -f "$template" ]; then
  echo "missing authoring template: $template" >&2
  exit 2
fi
echo "$template"
STUB
  chmod +x "$doc/get-authoring-template"
  export TEMPLATE_FIXTURES="$TREE/template-fixtures"
  cp "$RUNNER_SRC" "$sdd/scripts/check-deterministic-gates.py"
  RUNNER="$sdd/scripts/check-deterministic-gates.py"
  : > "$TREE/template-fixtures/plan-template.md"
  : > "$TREE/template-fixtures/spec-template.md"
  local g
  for g in check-mermaid-renders.py check-sections.py check-test-distribution.py \
    check-pr-dag.py check-tasks-dag.py check-pr-task-projection.py check-files-union.py \
    check-ac-task-consistency.py check-ac-coverage.py check-tac-verification.py check-coverage-checklists.py \
    check-ac-item-coverage.py check-ac-references.py; do
    make_stub "$sdd/scripts/$g" "$g" 0
  done
  make_stub "$doc/check-density.sh" check-density.sh 0
  make_stub "$doc/check-bullet-gap.py" check-bullet-gap.py 0
  make_stub "$doc/check-bullet-structure.py" check-bullet-structure.py 0
  make_stub "$doc/check-hard-wrap.py" check-hard-wrap.py 0
  cat > "$doc/check-doc-format" <<'FORMAT'
#!/usr/bin/env bash
rule="$1"
shift
ext=py
[ "$rule" = density ] && ext=sh
exec "${0%/*}/check-$rule.$ext" "$@"
FORMAT
  chmod +x "$doc/check-doc-format"
  mkdir -p "$TREE/../scripts"
  cat > "$TREE/../scripts/read-plan-tasks" <<'SH'
#!/usr/bin/env bash
case "$1" in
  validate-prs) stub=check-pr-dag.py ;;
  validate-tasks) stub=check-tasks-dag.py ;;
  validate-projection) stub=check-pr-task-projection.py ;;
  *) exit 2 ;;
esac
shift
exec "$(dirname "$0")/../skills/check-spec-and-plan/scripts/$stub" "$@"
SH
  chmod +x "$TREE/../scripts/read-plan-tasks"
  CALL_LOG="$TREE/calls.log"
  export CALL_LOG
  : > "$CALL_LOG"
  PLAN="$TREE/plan.md"
  SPEC="$TREE/spec.md"
  : > "$PLAN"
  : > "$SPEC"
}

# run_runner - runs the runner with the given args, capturing
# RUN_OUT (stdout), RUN_ERR (stderr) and RUN_EXIT.
run_runner() {
  "$RUNNER" "$@" >"$work_dir/out.txt" 2>"$work_dir/err.txt"
  RUN_EXIT=$?
  RUN_OUT=$(cat "$work_dir/out.txt")
  RUN_ERR=$(cat "$work_dir/err.txt")
}

it_should_run_every_member_in_the_reference_order_and_pass_when_given_a_plan_and_a_spec() {
  build_tree
  run_runner "$PLAN" "$SPEC"
  assert_eq "should pass when every gate passes (exit code)" "0" "$RUN_EXIT"
  local expected
  expected=$(cat <<EOF2
check-mermaid-renders.py $PLAN
check-mermaid-renders.py $SPEC
check-density.sh $PLAN
check-bullet-gap.py $PLAN
check-bullet-structure.py $PLAN
check-hard-wrap.py $PLAN
check-density.sh $SPEC
check-bullet-gap.py $SPEC
check-bullet-structure.py $SPEC
check-hard-wrap.py $SPEC
check-sections.py $PLAN $TREE/template-fixtures/plan-template.md
check-sections.py $SPEC $TREE/template-fixtures/spec-template.md
check-test-distribution.py $PLAN
check-pr-dag.py $PLAN
check-tasks-dag.py $PLAN
check-pr-task-projection.py $PLAN
check-files-union.py $PLAN
check-ac-task-consistency.py $PLAN
check-ac-coverage.py $PLAN $SPEC
check-tac-verification.py $PLAN $SPEC
check-coverage-checklists.py $SPEC
check-ac-item-coverage.py $SPEC
check-ac-references.py $PLAN
check-ac-references.py $SPEC
EOF2
)
  assert_eq "should invoke every member in the reference order, plan before spec for check-ac-coverage" "$expected" "$(cat "$CALL_LOG")"
  assert_eq "should print one line per gate invocation" "24" "$(printf '%s\n' "$RUN_OUT" | grep -c '^PASS ')"
}

it_should_skip_the_spec_taking_gates_and_report_them_as_skipped_when_given_no_spec() {
  build_tree
  run_runner "$PLAN"
  assert_eq "should exit 0 when every non-skipped gate passes and no spec is given" "0" "$RUN_EXIT"
  assert_not_contains "should never invoke a spec-taking gate without a spec" "spec.md" "$(cat "$CALL_LOG")"
  assert_not_contains "should never invoke check-ac-coverage without a spec" "check-ac-coverage.py" "$(cat "$CALL_LOG")"
  assert_not_contains "should never invoke check-coverage-checklists without a spec" "check-coverage-checklists.py" "$(cat "$CALL_LOG")"
  assert_contains "should report check-ac-coverage as SKIP" "SKIP exit=- check-ac-coverage.py" "$RUN_OUT"
  assert_contains "should report check-coverage-checklists as SKIP" "SKIP exit=- check-coverage-checklists.py" "$RUN_OUT"
  assert_not_contains "should never report a skipped gate as PASS" "PASS exit=0 check-ac-coverage.py" "$RUN_OUT"
  assert_not_contains "should never report the skipped spec gate as PASS" "PASS exit=0 check-coverage-checklists.py" "$RUN_OUT"
  assert_contains "should report the plan+spec check-tac-verification as SKIP" "SKIP exit=- check-tac-verification.py" "$RUN_OUT"
  assert_eq "should skip exactly the eleven spec-taking invocations" "11" "$(printf '%s\n' "$RUN_OUT" | grep -c '^SKIP ')"
}

it_should_keep_running_after_a_failing_gate_show_its_output_and_exit_non_zero() {
  build_tree
  make_stub "$TREE/check-spec-and-plan/scripts/check-sections.py" check-sections.py 1 "MISSING-SECTION-MARKER"
  run_runner "$PLAN" "$SPEC"
  assert_eq "should exit 1 when any gate failed" "1" "$RUN_EXIT"
  assert_contains "should report the failing gate with its exit code" "FAIL exit=1 check-sections.py" "$RUN_OUT"
  assert_contains "should show the failing gate's own output" "MISSING-SECTION-MARKER" "$RUN_OUT$RUN_ERR"
  assert_contains "should still run a gate ordered after the failure" "check-coverage-checklists.py $SPEC" "$(cat "$CALL_LOG")"
}

it_should_report_an_unrunnable_gate_as_a_failure_and_keep_running() {
  build_tree
  local gate="$TREE/check-spec-and-plan/scripts/check-sections.py"
  rm "$gate"
  : > "$gate"
  run_runner "$PLAN" "$SPEC"
  assert_eq "should exit 1 when a gate cannot be executed" "1" "$RUN_EXIT"
  assert_contains "should report the non-executable gate with the shell's exit 126" "FAIL exit=126 check-sections.py (plan)" "$RUN_OUT"
  assert_contains "should still run a gate ordered after the unrunnable one" "check-coverage-checklists.py $SPEC" "$(cat "$CALL_LOG")"
}

it_should_report_a_missing_gate_as_a_failure_and_keep_running() {
  build_tree
  rm "$TREE/check-spec-and-plan/scripts/check-sections.py"
  run_runner "$PLAN" "$SPEC"
  assert_eq "should exit 1 when a gate is missing" "1" "$RUN_EXIT"
  assert_contains "should report the missing gate with the shell's exit 127" "FAIL exit=127 check-sections.py (plan)" "$RUN_OUT"
  assert_contains "should still run a gate ordered after the missing one" "check-coverage-checklists.py $SPEC" "$(cat "$CALL_LOG")"
}

it_should_stay_quiet_about_a_passing_gate_output() {
  build_tree
  make_stub "$TREE/check-spec-and-plan/scripts/check-pr-dag.py" check-pr-dag.py 0 "PASSING-CHATTER"
  run_runner "$PLAN" "$SPEC"
  assert_not_contains "should not replay a passing gate's output" "PASSING-CHATTER" "$RUN_OUT$RUN_ERR"
}

it_should_count_a_gate_usage_error_as_a_failure() {
  build_tree
  make_stub "$TREE/check-spec-and-plan/scripts/check-tasks-dag.py" check-tasks-dag.py 2 "USAGE-MARKER"
  run_runner "$PLAN" "$SPEC"
  assert_eq "should exit 1 when a gate exits 2" "1" "$RUN_EXIT"
  assert_contains "should report the gate's exit 2" "FAIL exit=2 check-tasks-dag.py" "$RUN_OUT"
}

it_should_warn_without_failing_the_run_when_a_density_check_finds_a_violation() {
  build_tree
  make_stub "$TREE/../scripts/check-density.sh" check-density.sh 1 "TOO-DENSE-MARKER"
  run_runner "$PLAN" "$SPEC"
  assert_eq "should exit 0 when only density reports violations (reported, not a blocker)" "0" "$RUN_EXIT"
  assert_contains "should label the density result WARN" "WARN exit=1 check-density.sh" "$RUN_OUT"
  assert_contains "should show the density output" "TOO-DENSE-MARKER" "$RUN_OUT$RUN_ERR"
}

it_should_warn_without_failing_the_run_when_a_plan_or_spec_has_a_hard_wrapped_paragraph() {
  build_tree
  make_stub "$TREE/../scripts/check-hard-wrap.py" check-hard-wrap.py 1 "HARD-WRAP-MARKER"
  run_runner "$PLAN" "$SPEC"
  assert_eq "should exit 0 when only hard-wrap reports violations (reported, not a blocker)" "0" "$RUN_EXIT"
  assert_contains "should label the plan's hard-wrap result WARN" "WARN exit=1 check-hard-wrap.py (plan)" "$RUN_OUT"
  assert_contains "should label the spec's hard-wrap result WARN" "WARN exit=1 check-hard-wrap.py (spec)" "$RUN_OUT"
  assert_contains "should show the hard-wrap output" "HARD-WRAP-MARKER" "$RUN_OUT$RUN_ERR"
}

it_should_count_a_hard_wrap_checker_usage_error_as_a_failure() {
  build_tree
  make_stub "$TREE/../scripts/check-hard-wrap.py" check-hard-wrap.py 2 "UNREADABLE-MARKER"
  run_runner "$PLAN" "$SPEC"
  assert_eq "should exit 1 when the hard-wrap checker exits 2" "1" "$RUN_EXIT"
  assert_contains "should report the checker's exit 2 as FAIL" "FAIL exit=2 check-hard-wrap.py (plan)" "$RUN_OUT"
}

it_should_exit_2_with_usage_on_stderr_when_given_no_arguments() {
  build_tree
  run_runner
  assert_eq "should exit 2 on no args" "2" "$RUN_EXIT"
  assert_contains "should print usage on stderr" "usage:" "$RUN_ERR"
}

it_should_exit_2_with_usage_on_stderr_when_given_more_than_two_arguments() {
  build_tree
  run_runner "$PLAN" "$SPEC" "$PLAN"
  assert_eq "should exit 2 on three args" "2" "$RUN_EXIT"
  assert_contains "should print usage on stderr" "usage:" "$RUN_ERR"
}

it_should_print_usage_on_stdout_and_exit_0_without_running_any_gate_when_given_help_or_h() {
  local flag
  for flag in --help -h; do
    build_tree
    run_runner "$flag"
    assert_eq "should exit 0 on $flag" "0" "$RUN_EXIT"
    assert_contains "should print usage on stdout for $flag" "usage:" "$RUN_OUT"
    assert_eq "should print nothing on stderr for $flag" "" "$RUN_ERR"
    assert_eq "should run no gate for $flag" "" "$(cat "$CALL_LOG")"
  done
}

it_should_exit_2_naming_the_option_with_usage_on_stderr_when_given_an_unknown_option() {
  build_tree
  run_runner --bogus "$PLAN"
  assert_eq "should exit 2 on an unknown option" "2" "$RUN_EXIT"
  assert_contains "should name the unknown option on stderr" "error: unknown option: --bogus" "$RUN_ERR"
  assert_contains "should print usage on stderr" "usage:" "$RUN_ERR"
  assert_eq "should run no gate on an unknown option" "" "$(cat "$CALL_LOG")"
}

it_should_run_exactly_the_spec_gates_and_report_the_plan_gates_as_skipped_when_given_spec_only() {
  build_tree
  run_runner --spec-only "$SPEC"
  assert_eq "should exit 0 when every spec gate passes in spec-only mode" "0" "$RUN_EXIT"
  local expected
  expected=$(cat <<EOF2
check-mermaid-renders.py $SPEC
check-density.sh $SPEC
check-bullet-gap.py $SPEC
check-bullet-structure.py $SPEC
check-hard-wrap.py $SPEC
check-sections.py $SPEC $TREE/template-fixtures/spec-template.md
check-coverage-checklists.py $SPEC
check-ac-item-coverage.py $SPEC
check-ac-references.py $SPEC
EOF2
)
  assert_eq "should invoke only the spec gates, with the spec template for check-sections" "$expected" "$(cat "$CALL_LOG")"
  assert_not_contains "should never compare the spec against the plan template" "plan-template.md" "$(cat "$CALL_LOG")"
  assert_contains "should report the plan-only check-test-distribution as SKIP" "SKIP exit=- check-test-distribution.py" "$RUN_OUT"
  assert_contains "should report check-ac-coverage as SKIP since it needs a plan" "SKIP exit=- check-ac-coverage.py" "$RUN_OUT"
  assert_not_contains "should never report a plan gate as PASS in spec-only mode" "PASS exit=0 check-pr-dag.py" "$RUN_OUT"
}

it_should_exit_1_with_the_failing_gate_when_a_spec_gate_fails_in_spec_only_mode() {
  build_tree
  make_stub "$TREE/check-spec-and-plan/scripts/check-sections.py" check-sections.py 1 "MISSING-SECTION-MARKER"
  run_runner --spec-only "$SPEC"
  assert_eq "should exit 1 when a spec gate failed in spec-only mode" "1" "$RUN_EXIT"
  assert_contains "should report the failing spec gate" "FAIL exit=1 check-sections.py (spec)" "$RUN_OUT"
}

it_should_exit_2_with_usage_on_stderr_when_spec_only_has_no_file_argument() {
  build_tree
  run_runner --spec-only
  assert_eq "should exit 2 when --spec-only names no file" "2" "$RUN_EXIT"
  assert_contains "should print usage on stderr" "usage:" "$RUN_ERR"
  assert_eq "should run no gate on a usage error" "" "$(cat "$CALL_LOG")"
}

it_should_exit_2_naming_the_file_when_the_spec_only_file_is_missing() {
  build_tree
  run_runner --spec-only "$TREE/nospec.md"
  assert_eq "should exit 2 on a missing spec in spec-only mode" "2" "$RUN_EXIT"
  assert_contains "should name the missing spec on stderr" "nospec.md" "$RUN_ERR"
  assert_eq "should run no gate when the spec is missing" "" "$(cat "$CALL_LOG")"
}

it_should_exit_2_naming_the_file_when_the_plan_is_missing() {
  build_tree
  run_runner "$TREE/nope.md"
  assert_eq "should exit 2 on a missing plan" "2" "$RUN_EXIT"
  assert_contains "should name the missing file on stderr" "nope.md" "$RUN_ERR"
  assert_eq "should run no gate when an input is missing" "" "$(cat "$CALL_LOG")"
}

it_should_exit_2_naming_the_file_when_the_spec_is_missing() {
  build_tree
  run_runner "$PLAN" "$TREE/nospec.md"
  assert_eq "should exit 2 on a missing spec" "2" "$RUN_EXIT"
  assert_contains "should name the missing spec on stderr" "nospec.md" "$RUN_ERR"
}

it_should_exit_2_naming_the_directory_when_the_doc_standards_sibling_is_missing() {
  build_tree
  rm "$TREE/../scripts/check-doc-format"
  run_runner "$PLAN" "$SPEC"
  assert_eq "should exit 2 when the document format checker is unavailable" "2" "$RUN_EXIT"
  assert_contains "should name the missing document format checker on stderr" "error: cannot execute document format checker" "$RUN_ERR"
  assert_eq "should run no gate when the document format checker is unavailable" "" "$(cat "$CALL_LOG")"
}

it_should_exit_2_naming_the_directory_when_the_assets_sibling_is_missing() {
  build_tree
  rm -rf "$TREE/template-fixtures"
  run_runner "$PLAN" "$SPEC"
  assert_eq "should exit 2 when assets cannot be resolved" "2" "$RUN_EXIT"
  assert_contains "should name the unresolved assets directory on stderr" "missing authoring template" "$RUN_ERR"
  assert_eq "should run no gate when assets cannot be resolved" "" "$(cat "$CALL_LOG")"
}

it_should_run_every_member_in_the_reference_order_and_pass_when_given_a_plan_and_a_spec
it_should_skip_the_spec_taking_gates_and_report_them_as_skipped_when_given_no_spec
it_should_keep_running_after_a_failing_gate_show_its_output_and_exit_non_zero
it_should_report_an_unrunnable_gate_as_a_failure_and_keep_running
it_should_report_a_missing_gate_as_a_failure_and_keep_running
it_should_stay_quiet_about_a_passing_gate_output
it_should_count_a_gate_usage_error_as_a_failure
it_should_warn_without_failing_the_run_when_a_density_check_finds_a_violation
it_should_warn_without_failing_the_run_when_a_plan_or_spec_has_a_hard_wrapped_paragraph
it_should_count_a_hard_wrap_checker_usage_error_as_a_failure
it_should_exit_2_with_usage_on_stderr_when_given_no_arguments
it_should_exit_2_with_usage_on_stderr_when_given_more_than_two_arguments
it_should_print_usage_on_stdout_and_exit_0_without_running_any_gate_when_given_help_or_h
it_should_exit_2_naming_the_option_with_usage_on_stderr_when_given_an_unknown_option
it_should_run_exactly_the_spec_gates_and_report_the_plan_gates_as_skipped_when_given_spec_only
it_should_exit_1_with_the_failing_gate_when_a_spec_gate_fails_in_spec_only_mode
it_should_exit_2_with_usage_on_stderr_when_spec_only_has_no_file_argument
it_should_exit_2_naming_the_file_when_the_spec_only_file_is_missing
it_should_exit_2_naming_the_file_when_the_plan_is_missing
it_should_exit_2_naming_the_file_when_the_spec_is_missing
it_should_exit_2_naming_the_directory_when_the_doc_standards_sibling_is_missing
it_should_exit_2_naming_the_directory_when_the_assets_sibling_is_missing

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
