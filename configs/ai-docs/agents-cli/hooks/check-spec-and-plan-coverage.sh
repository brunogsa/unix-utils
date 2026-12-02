#!/usr/bin/env bash
# check-spec-and-plan-coverage - At review handoff, gate on
# coverage drift in the CWD's
# spec_/plan_ docs.
#
# It reports the itemized drift to the main session to
# reconcile.
#
# Usage (Claude Code Stop hook):
#   stdin:  hook event JSON ({ session_id,
#           stop_hook_active, ... })
#
#   stdout: optional JSON ({ decision: "block", reason: "..." })
#           to keep Claude going
#
# A plan without Test Design is an informal note. Pass the matching spec
# only when it contains acceptance criteria. A returned drift decision keeps
# the session open for one reconciliation pass. Missing tooling fails open.

set -eo pipefail

input=$(cat)

command -v jq >/dev/null 2>&1 || exit 0

stop_hook_active=$(printf '%s' "$input" | jq -r '.stop_hook_active // false' 2>/dev/null || true)
[ "$stop_hook_active" = "true" ] && exit 0

CHECKER="$HOME/.claude/scripts/check-spec-and-plan"
[ -x "$CHECKER" ] || exit 0

shopt -s nullglob

drift=""

for plan in plan_*.md; do
  [ -f "$plan" ] || continue

  # Sniff: only REAL spec-driven plans carry a
  # `## ...Test Design...` heading.
  #
  # Ad-hoc plan_<slug>.md notes (no Test Design, no
  # `### N.` tasks) are skipped, so they never false-block
  # the gate. `^##[[:space:]]` matches the h2 heading only (not
  # `### `).
  grep -qiE '^##[[:space:]].*test design' "$plan" || continue

  slug="${plan#plan_}"
  slug="${slug%.md}"

  documents=("$plan")
  spec="spec_${slug}.md"
  if [ -f "$spec" ] && grep -qE '^### AC-[0-9]+' "$spec"; then
    documents+=("$spec")
  fi
  rc=0
  diagnostics=$("$CHECKER" coverage "${documents[@]}" 2>&1) || rc=$?
  if [ "$rc" -eq 1 ]; then
    drift+="- ${plan}:"$'\n'
    drift+="$diagnostics"$'\n'
  fi
done

drift=$(printf '%s' "$drift" | sed '/^$/d')
[ -z "$drift" ] && exit 0

# The itemized drift (captured from the gates' stderr above)
# plus the standing reconcile rules go straight to the MAIN
# session - no subagent.
#
# It is the stronger model and the only one that can interview
# the user on a genuine gap, so it reconciles here.
reason="Spec-driven coverage drift in CWD spec/plan docs - reconcile it, then re-run the gates to confirm:

${drift}

How to reconcile (Test Design is the source of truth for test titles):
- Twin - a FAIL line that is a clear rename/typo/whitespace variant of a real title on the \
other side: align the CITATION (a per-task Tests-planned entry or an AC citation) to the \
Test Design title. Only if Test Design is itself the lone dissenter is the typo there.
- Genuine gap - a cited/planned test that exists nowhere, a missing AC header, a designed \
test in no task: INTERVIEW the user before editing; it needs the plan author's intent.
- NEVER delete a planned test, invent a Test Design line, or fabricate an AC header/citation \
to force the gates green. Residual drift is fine - one honest pass, no looping (this handoff \
won't re-block).

Re-run to confirm: ~/.claude/scripts/check-spec-and-plan coverage <plan> [<spec>]."

jq -n --arg r "$reason" '{decision: "block", reason: $r}'
