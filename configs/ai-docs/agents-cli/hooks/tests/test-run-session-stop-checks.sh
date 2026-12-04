#!/usr/bin/env bash
# Plain-bash test file for run-session-stop-checks.sh.
#
# Usage:
#   bash test-run-session-stop-checks.sh
#
# Exits 0 when every assertion passes, non-zero otherwise.
#
# Same no-bats rationale as the sibling test files.
#
# How the orchestrator is exercised: it resolves its children by
# BASH_SOURCE directory, so each case runs a COPY of the real
# script in a temp dir beside stub children.
#
# That keeps the orchestrator's own sequencing under test (the
# thing that broke) while making "did it notify?" observable -
# the real notification script only touches tmux and would be
# invisible here.
#
# check-unfinished-implement-units.sh is copied in REAL, not stubbed:
# the regression these tests guard lives in how the two scripts
# interact, so a stub would assert the bug away.

set -uo pipefail

hooks_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ORCHESTRATOR="$hooks_dir/run-session-stop-checks.sh"
IMPLEMENT_GATE="$hooks_dir/check-unfinished-implement-units.sh"

work_dir=$(mktemp -d)

# The implement gate reads a fixed /tmp path (no HOME involved),
# so tests write real /tmp state files.
#
# Every session id below gets a $$ after "sess-orch-".
#
# That stops two overlapping runs clobbering state files.
#
# The trap removes them; the rm clears leftovers from an
# interrupted prior run.
trap 'rm -rf "$work_dir"; rm -f "/tmp/implement_sess-orch-$$-"*.json' EXIT
rm -f "/tmp/implement_sess-orch-$$-"*.json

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

# build_hook_dir - assembles a temp hooks dir: the real
# orchestrator and the real implement gate, plus stubs for
# the children whose behavior each case controls.
# Prints the dir path.
#
# The agent-contract, sdd and rename-guard stubs block only
# when STUB_AGENT_CONTRACT_BLOCKS, STUB_SDD_BLOCKS or
# STUB_RENAME_GUARD_BLOCKS is 1 in the environment.
#
# That lets a case pick which gate fires without a second
# fixture dir.
#
# The notify stub records its state argument in notify.log,
# which is how every case answers "did the ping fire, and
# with which state?".
build_hook_dir() {
  local dir="$work_dir/hooks"
  rm -rf "$dir"
  mkdir -p "$dir"

  cp "$ORCHESTRATOR" "$dir/run-session-stop-checks.sh"
  cp "$IMPLEMENT_GATE" "$dir/check-unfinished-implement-units.sh"

  cat > "$dir/check-agent-contracts-before-stop.py" <<'STUB'
import os
import sys
sys.stdin.read()
if os.environ.get("STUB_AGENT_CONTRACT_BLOCKS", "0") == "1":
    print('{"decision": "block", "reason": "stub agent-contract gate"}')
STUB

  cat > "$dir/check-spec-and-plan-coverage.sh" <<'STUB'
#!/usr/bin/env bash
cat > /dev/null
[ "${STUB_SDD_BLOCKS:-0}" = "1" ] && printf '%s\n' '{"decision": "block", "reason": "stub sdd gate"}'
exit 0
STUB

  cat > "$dir/check-script-references-before-stop.sh" <<'STUB'
#!/usr/bin/env bash
cat > /dev/null
[ "${STUB_RENAME_GUARD_BLOCKS:-0}" = "1" ] && printf '%s\n' '{"decision": "block", "reason": "stub rename-guard gate"}'
exit 0
STUB

  cat > "$dir/post-tmux-attention-notification.py" <<'STUB'
import sys
from pathlib import Path

sys.stdin.read()
with (Path(__file__).parent / "notify.log").open("a") as log:
    log.write(sys.argv[1] + "\n")
STUB

  printf '%s' "$dir"
}

# run_orchestrator - runs the orchestrator copy with the given
# stdin JSON, capturing its stdout in ORCH_OUT and whatever the
# notify stub recorded in NOTIFIED (empty string when the ping
# never fired).
#
# Inserts this run's $$ after "sess-orch-" in the payload's
# session_id, matching the prefix write_state applies to the
# file it wrote.
run_orchestrator() {
  local stdin_json
  local dir
  stdin_json=$(printf '%s' "$1" | sed -E "s/(\"session_id\": *\")sess-orch-/\\1sess-orch-$$-/")
  dir=$(build_hook_dir)
  ORCH_OUT=$(printf '%s' "$stdin_json" | bash "$dir/run-session-stop-checks.sh" 2>/dev/null)
  NOTIFIED=$(cat "$dir/notify.log" 2>/dev/null || true)
}

# write_state - writes the given JSON body as the plain-run
# state file for session_id, at the implement gate's fixed /tmp
# path.
write_state() {
  local session_id="$1" body="$2"
  session_id="sess-orch-$$-${session_id#sess-orch-}"
  printf '%s' "$body" > "/tmp/implement_$session_id.json"
}

it_should_notify_done_when_no_gate_blocks_and_no_implement_run_is_active() {
  run_orchestrator '{"session_id": "sess-orch-idle", "stop_hook_active": false}'
  assert_eq "should notify done when no gate blocks and no implement run is active (notified state)" "done" "$NOTIFIED"
}

it_should_block_without_notifying_when_the_agent_contract_gate_blocks() {
  STUB_AGENT_CONTRACT_BLOCKS=1 run_orchestrator '{"session_id": "sess-orch-agent", "stop_hook_active": false}'
  assert_eq "should block without notifying when the agent-contract gate blocks (stdout carries the decision)" \
    "block" "$(printf '%s' "$ORCH_OUT" | jq -r '.decision // empty')"
  assert_eq "should block without notifying when the agent-contract gate blocks (nothing notified)" "" "$NOTIFIED"
}

# The agent-contract gate runs first, so its block must
# short-circuit before any later gate is ever consulted -
# otherwise two gates could each emit a decision and the
# orchestrator would print both, which is not valid hook output.
it_should_pass_through_only_the_first_blocking_gates_decision() {
  STUB_AGENT_CONTRACT_BLOCKS=1 \
    run_orchestrator '{"session_id": "sess-orch-both", "stop_hook_active": false}'
  assert_eq "should pass through only the first blocking gate's decision (agent-contract wins)" \
    "stub agent-contract gate" "$(printf '%s' "$ORCH_OUT" | jq -r '.reason // empty')"
  assert_eq "should pass through only the first blocking gate's decision (single JSON object)" \
    "1" "$(printf '%s' "$ORCH_OUT" | grep -c 'decision')"
}

it_should_block_without_notifying_when_the_sdd_gate_blocks() {
  STUB_SDD_BLOCKS=1 run_orchestrator '{"session_id": "sess-orch-sdd", "stop_hook_active": false}'
  assert_eq "should block without notifying when the sdd gate blocks (stdout carries the decision)" \
    "block" "$(printf '%s' "$ORCH_OUT" | jq -r '.decision // empty')"
  assert_eq "should block without notifying when the sdd gate blocks (nothing notified)" "" "$NOTIFIED"
}

it_should_block_without_notifying_when_the_rename_guard_gate_blocks() {
  STUB_RENAME_GUARD_BLOCKS=1 run_orchestrator '{"session_id": "sess-orch-rename", "stop_hook_active": false}'
  assert_eq "should block without notifying when the rename-guard gate blocks (stdout carries the decision)" \
    "block" "$(printf '%s' "$ORCH_OUT" | jq -r '.decision // empty')"
  assert_eq "should block without notifying when the rename-guard gate blocks (nothing notified)" "" "$NOTIFIED"
}

it_should_block_without_notifying_when_an_implement_run_is_mid_batch() {
  write_state "sess-orch-mid" '{"phase": "tasks"}'
  run_orchestrator '{"session_id": "sess-orch-mid", "stop_hook_active": false}'
  assert_eq "should block without notifying when an implement run is mid-batch (stdout carries the decision)" \
    "block" "$(printf '%s' "$ORCH_OUT" | jq -r '.decision // empty')"
  assert_eq "should block without notifying when an implement run is mid-batch (nothing notified)" "" "$NOTIFIED"
}

# The reported bug: /implement pinged success once per task.
#
# Its task loop ends a turn, the gate blocks it, Claude does one
# more thing and ends the turn again - and that second stop
# arrives with stop_hook_active=true, which disarms the gate's
# loop guard.
#
# The orchestrator used to read that silence as "the batch is
# finished" and fire the green "done" ping while the task
# subagent was still running.
it_should_stay_silent_when_an_implement_run_is_mid_batch_and_the_gates_loop_guard_has_disarmed_it() {
  write_state "sess-orch-disarmed" '{"phase": "tasks"}'
  run_orchestrator '{"session_id": "sess-orch-disarmed", "stop_hook_active": true}'
  assert_eq "should stay silent when an implement run is mid-batch and the gate's loop guard has disarmed it (nothing notified)" \
    "" "$NOTIFIED"
  assert_eq "should stay silent when an implement run is mid-batch and the gate's loop guard has disarmed it (no stdout)" \
    "" "$ORCH_OUT"
}

# The other half of the contract: a run that stopped FOR the
# human is exactly the stop worth interrupting for, so silencing
# it would trade one bug for another.
it_should_notify_done_when_an_implement_run_halted_for_the_human() {
  write_state "sess-orch-halted" '{"phase": "halted"}'
  run_orchestrator '{"session_id": "sess-orch-halted", "stop_hook_active": true}'
  assert_eq "should notify done when an implement run halted for the human (notified state)" "done" "$NOTIFIED"
}

# Claude Code v2.1.145+ Stop payloads carry a background_tasks
# array listing work still in flight.
#
# A dispatched subagent/workflow guarantees a LATER Stop event
# wakes the session back up (that's the whole point of
# backgrounding it).
#
# A "done" ping fired while one is still running is premature -
# the session looks finished when it isn't.
it_should_stay_silent_when_a_background_subagent_is_still_running() {
  run_orchestrator '{"session_id": "sess-orch-bg-subagent", "stop_hook_active": false, "background_tasks": [{"type": "subagent", "status": "running"}]}'
  assert_eq "should stay silent when a background subagent is still running (nothing notified)" "" "$NOTIFIED"
}

# Confirms the type filter includes workflow, not just subagent.
it_should_stay_silent_when_a_background_workflow_is_still_running() {
  run_orchestrator '{"session_id": "sess-orch-bg-workflow", "stop_hook_active": false, "background_tasks": [{"type": "workflow", "status": "running"}]}'
  assert_eq "should stay silent when a background workflow is still running (nothing notified)" "" "$NOTIFIED"
}

# Regression guard: a long-lived intentionally-backgrounded
# shell task (e.g. `tail -f /var/log/syslog` or a dev server)
# sits in background_tasks with status "running" indefinitely.
#
# Only subagent/workflow guarantee a later Stop wakes the
# session - a shell task does not, so it must NOT suppress the
# ping.
#
# This is what stops a future edit from widening the filter back
# to a bare length check and permanently silencing the ping for
# the rest of the session.
it_should_notify_done_when_only_a_background_shell_task_is_still_running() {
  run_orchestrator '{"session_id": "sess-orch-bg-shell", "stop_hook_active": false, "background_tasks": [{"type": "shell", "status": "running"}]}'
  assert_eq "should notify done when only a background shell task is still running (notified state)" "done" "$NOTIFIED"
}

it_should_notify_done_when_background_tasks_is_an_empty_array() {
  run_orchestrator '{"session_id": "sess-orch-bg-empty", "stop_hook_active": false, "background_tasks": []}'
  assert_eq "should notify done when background_tasks is an empty array (notified state)" "done" "$NOTIFIED"
}

it_should_stay_silent_when_the_watch_reports_a_scheduled_resume_and_the_resume_is_pending() {
  run_orchestrator '{
    "hook_event_name": "Stop",
    "last_assistant_message": "(_\u0027)> Next watch-pr poll scheduled.",
    "session_crons": [
      {"id": "other", "schedule": "* * * * *", "recurring": true, "prompt": "Check status"},
      {"id": "watch", "schedule": "12 10 3 12 *", "recurring": false, "prompt": "/watch-pr --resume"}
    ]
  }'
  assert_eq "scheduled watch waits silently" "" "$NOTIFIED"
}

it_should_notify_done_when_the_watch_reports_a_scheduled_resume_without_a_pending_resume() {
  run_orchestrator '{
    "hook_event_name": "Stop",
    "last_assistant_message": "(_\u0027)> Next watch-pr poll scheduled."
  }'
  assert_eq "unconfirmed watch handoff still alerts" "done" "$NOTIFIED"
}

it_should_notify_done_when_only_unrelated_or_recurring_jobs_are_scheduled() {
  run_orchestrator '{
    "hook_event_name": "Stop",
    "last_assistant_message": "(_\u0027)> Next watch-pr poll scheduled.",
    "session_crons": [
      {"id": "recurring-watch", "schedule": "* * * * *", "recurring": true, "prompt": "/watch-pr --resume"},
      {"id": "other", "schedule": "12 10 3 12 *", "recurring": false, "prompt": "Check status"}
    ]
  }'
  assert_eq "unrelated jobs cannot silence a completion alert" "done" "$NOTIFIED"
}

it_should_notify_done_when_the_watch_finishes_or_needs_input_with_a_resume_still_scheduled() {
  local message
  for message in "Watch complete. All checks passed." "Which deploy run should I watch?"; do
    run_orchestrator "{
      \"hook_event_name\": \"Stop\",
      \"last_assistant_message\": \"$message\",
      \"session_crons\": [
        {\"id\": \"watch\", \"schedule\": \"12 10 3 12 *\", \"recurring\": false, \"prompt\": \"/watch-pr --resume\"}
      ]
    }"
    assert_eq "a stale watch wakeup cannot silence the alert for: $message" "done" "$NOTIFIED"
  done
}

it_should_notify_done_when_scheduled_resume_data_is_malformed() {
  run_orchestrator '{
    "hook_event_name": "Stop",
    "last_assistant_message": "(_\u0027)> Next watch-pr poll scheduled.",
    "session_crons": "unavailable"
  }'
  assert_eq "invalid scheduled wakeup data cannot silence completion" "done" "$NOTIFIED"
}

it_should_notify_done_when_no_gate_blocks_and_no_implement_run_is_active
it_should_block_without_notifying_when_the_agent_contract_gate_blocks
it_should_pass_through_only_the_first_blocking_gates_decision
it_should_block_without_notifying_when_the_sdd_gate_blocks
it_should_block_without_notifying_when_the_rename_guard_gate_blocks
it_should_block_without_notifying_when_an_implement_run_is_mid_batch
it_should_stay_silent_when_an_implement_run_is_mid_batch_and_the_gates_loop_guard_has_disarmed_it
it_should_notify_done_when_an_implement_run_halted_for_the_human
it_should_stay_silent_when_a_background_subagent_is_still_running
it_should_stay_silent_when_a_background_workflow_is_still_running
it_should_notify_done_when_only_a_background_shell_task_is_still_running
it_should_notify_done_when_background_tasks_is_an_empty_array
it_should_stay_silent_when_the_watch_reports_a_scheduled_resume_and_the_resume_is_pending
it_should_notify_done_when_the_watch_reports_a_scheduled_resume_without_a_pending_resume
it_should_notify_done_when_only_unrelated_or_recurring_jobs_are_scheduled
it_should_notify_done_when_the_watch_finishes_or_needs_input_with_a_resume_still_scheduled
it_should_notify_done_when_scheduled_resume_data_is_malformed

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
