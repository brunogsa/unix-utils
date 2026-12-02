#!/usr/bin/env bash
# test-post-tmux-title-reminder.sh - plain-bash test
# file for post-tmux-title-reminder.sh's subagent guard.
#
# A SessionStart firing inside a subagent must not receive
# the retitle directive, since a subagent must never call
# tmux-window-title.sh itself.
#
# Exits 0 when every assertion passes, non-zero otherwise.
#
# No bats dependency, matching the sibling hook suites.
#
# Scope: only the agent_id/agent_type guard, plus a
# non-regression check on the hook's pre-existing
# tmux/entrypoint early exits.
#
# See test-post-tmux-retitle-reminder-after-compaction.sh for the
# same narrow-scope precedent.

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOOK_SCRIPT="$script_dir/post-tmux-title-reminder.sh"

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

# run_hook - pipes the given stdin JSON into the hook
# under test, with TMUX set and CLAUDE_CODE_ENTRYPOINT
# forced to "cli" so the pre-existing headless guards
# let execution reach the guard under test.
#
# Sets HOOK_STDOUT and HOOK_EXIT.
run_hook() {
  HOOK_STDOUT=$(printf '%s' "$1" \
    | env -u TMUX_PANE TMUX="/tmp/fake-tmux-socket,1234,0" CLAUDE_CODE_ENTRYPOINT="cli" \
      bash "$HOOK_SCRIPT" "${@:2}" 2>/dev/null)
  HOOK_EXIT=$?
}

# emitted_directive - the retitle text the hook adds to
# the session's context, or empty when it stayed silent.
emitted_directive() {
  printf '%s' "$HOOK_STDOUT" \
    | jq -r '.hookSpecificOutput.additionalContext // empty' 2>/dev/null
}

it_should_emit_the_directive_for_the_orchestrator_when_no_agent_field_is_present() {
  run_hook '{}'
  assert_eq "should tell the top-level session to title its tmux window when no agent field is present" \
    "yes" "$([ -n "$(emitted_directive)" ] && echo yes || echo no)"
}

it_should_stay_silent_when_a_subagent_identified_by_agent_id_starts() {
  run_hook '{"agent_id":"agent-a3d57f1063a3d"}'
  assert_eq "should exit 0 when a subagent identified by agent_id starts" \
    "0" "$HOOK_EXIT"
  assert_eq "should hand a subagent identified by agent_id no retitle directive" \
    "" "$(emitted_directive)"
}

it_should_emit_the_directive_when_a_main_session_started_with_agent_flag_starts() {
  run_hook '{"agent_type":"tdd-coder"}'
  assert_eq "should still hand a main session started with --agent (agent_type but no agent_id) the retitle directive" \
    "yes" "$([ -n "$(emitted_directive)" ] && echo yes || echo no)"
}

it_should_stay_silent_outside_tmux_regardless_of_agent_field() {
  HOOK_STDOUT=$(printf '%s' '{}' | env -u TMUX CLAUDE_CODE_ENTRYPOINT="cli" bash "$HOOK_SCRIPT" 2>/dev/null)
  HOOK_EXIT=$?
  assert_eq "should still exit 0 outside tmux (pre-existing guard, no regression)" \
    "0" "$HOOK_EXIT"
  assert_eq "should still emit no directive outside tmux (pre-existing guard, no regression)" \
    "" "$(emitted_directive)"
}

it_should_stay_silent_for_a_non_cli_entrypoint_regardless_of_agent_field() {
  HOOK_STDOUT=$(printf '%s' '{}' | TMUX="/tmp/fake-tmux-socket,1234,0" CLAUDE_CODE_ENTRYPOINT="sdk-cli" bash "$HOOK_SCRIPT" 2>/dev/null)
  HOOK_EXIT=$?
  assert_eq "should still exit 0 for a non-cli entrypoint (pre-existing guard, no regression)" \
    "0" "$HOOK_EXIT"
  assert_eq "should still emit no directive for a non-cli entrypoint (pre-existing guard, no regression)" \
    "" "$(emitted_directive)"
}

it_should_carry_no_instruction_to_re_title_on_a_topic_shift() {
  run_hook '{}'
  assert_eq "should carry no instruction to re-title the window when the conversation shifts to a new topic" \
    "no" "$(emitted_directive | grep -Eiq 'shift|new topic' && echo yes || echo no)"
}

it_should_title_from_the_explicit_codex_request_before_other_work() {
  run_hook '{}' --codex
  assert_eq "should read the first request before choosing a Codex title" \
    "yes" "$(emitted_directive | grep -q 'derive the title directly from it' && echo yes || echo no)"
  assert_eq "should look up a PR title only for a bare skill call" \
    "yes" "$(emitted_directive | grep -q '^Only for a bare skill call' && echo yes || echo no)"
}

# run_hook_in_pane - run the hook as a Claude living in pane
# `$2` of the private tmux server on socket `$1`, so the
# window-ownership check reads real tmux state. Sets
# HOOK_STDOUT and HOOK_EXIT.
run_hook_in_pane() {
  local sock="$1" pane="$2" socket_path
  socket_path=$(tmux -L "$sock" display-message -p '#{socket_path}')
  HOOK_STDOUT=$(printf '{}' \
    | TMUX="$socket_path,0,0" TMUX_PANE="$pane" CLAUDE_CODE_ENTRYPOINT="cli" \
      bash "$HOOK_SCRIPT" 2>/dev/null)
  HOOK_EXIT=$?
}

it_should_emit_the_directive_only_to_the_first_claude_of_a_tmux_window() {
  local sock="tmux-title-hook-test-$$-${RANDOM}" first second
  tmux -f /dev/null -L "$sock" new-session -d -s t cat 2>/dev/null
  first=$(tmux -L "$sock" display-message -p '#{pane_id}')
  second=$(tmux -L "$sock" split-window -d -t "$first" -P -F '#{pane_id}' cat)

  run_hook_in_pane "$sock" "$first"
  assert_eq "should tell the first Claude in a tmux window to title it" \
    "yes" "$([ -n "$(emitted_directive)" ] && echo yes || echo no)"

  run_hook_in_pane "$sock" "$second"
  assert_eq "should exit 0 for a second Claude in a window another Claude already titles" \
    "0" "$HOOK_EXIT"
  assert_eq "should hand a second Claude in the same tmux window no retitle directive" \
    "" "$(emitted_directive)"

  tmux -L "$sock" kill-server 2>/dev/null
}

it_should_emit_the_directive_for_the_orchestrator_when_no_agent_field_is_present
it_should_emit_the_directive_only_to_the_first_claude_of_a_tmux_window
it_should_carry_no_instruction_to_re_title_on_a_topic_shift
it_should_title_from_the_explicit_codex_request_before_other_work
it_should_stay_silent_when_a_subagent_identified_by_agent_id_starts
it_should_emit_the_directive_when_a_main_session_started_with_agent_flag_starts
it_should_stay_silent_outside_tmux_regardless_of_agent_field
it_should_stay_silent_for_a_non_cli_entrypoint_regardless_of_agent_field

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
