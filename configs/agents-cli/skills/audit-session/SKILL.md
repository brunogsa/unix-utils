---
name: audit-session
description: "Audit one Claude Code or Codex CLI session's time, cost, work, and status in a self-contained HTML report. Defaults to the current session and accepts an optional session ID for a different or finished session."
user-invocable: true
---

# Audit Session

For discrepancies, check [transcript selection](scripts/session_transcripts.py), [usage calculations](scripts/usage_report_core.py), [timing helpers](scripts/) and [tests](scripts/tests/).

## Usage

```
/audit-session [sid]
```

## Inspect a time window

For a [manual breakdown](scripts/session-breakdown.py), run `python3 ~/unix-utils/configs/agents-cli/skills/audit-session/scripts/session-breakdown.py codex SID --since 5m`. Choose `codex` or `claude`. Omit `--since` for the whole session or supply an ISO timestamp, a duration ending at the last main event, `last-compaction` or Codex's `last-goal-resume`.

Read the JSON as estimates. The script clips descendant activity to the main window and counts concurrent workers once for overlap. Each tool phase merges parallel calls independently, so phases can overlap. Git status and diff checks count as inspection. Missing phase, token or capacity evidence appears as `null`. Capacity shows the latest recorded worker allocation and wait times.

Inspect the longest phases under `Bottlenecks`, explicit waits under `Unnecessary` and exact repeated calls under `Duplicates`. Check the evidence before calling a retry or wait wasteful. The report omits commands and tool output.

For review results, pass `--review-yield FILE` with a JSON array of rounds. Include `round`, the revision hash in `revision`, integer counts for `confirmed`, `rejected`, `regressions` and `resolutions`, and a number or `null` for `elapsed_seconds`. The report keeps these rounds in `review_yield` because they lack timestamps. Only timed transcript calls contribute to the review phase.

## Choose the session

- With an explicit `sid`, run the Codex session audit with that ID first.
  - Use the Claude Code session audit for that ID only if the command exits 3 (Codex session not found).

- Without `sid`, use the current tool’s audit. In a nested session, `scripts/get-agent-vendor.py` reads which tool the session recorded.

## Per-tool workflows

- Read [references/codex.md](references/codex.md) when running under Codex, or first whenever an explicit `sid` is given.
  - It gives the Codex audit command and explains how to start a Claude Code audit from Codex.

- Read [references/claude-code.md](references/claude-code.md) when running under Claude Code with no `sid`, or when the Codex audit command exits 3.
  - It explains how to find the Claude Code session ID and start `session-auditor`.
