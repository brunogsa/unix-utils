# Temporary regression checks

Use this route for a bug only when a permanent test needs disproportionate infrastructure, fragile mocks or excessive fixtures. Explain the concrete cost. Keep all planned permanent tests and existing coverage. If the task calls for permanent tests, use the ordinary test-commit workflow.

Keep the task's coordinator, specialist roles, metrics, review and final checks. Only the RED evidence and its handoff change. Never mix temporary and ordinary captures on one label.

## Writer

Give the verifier a repeatable command, the reason for the exception and a distinctive failure message that identifies the broken behavior. Use an inline assertion or a temporary script in the scratchpad. Identify every script and fixture by absolute path.

Use fixed, nonsecret inputs in the scratchpad. Keep scripts, fixtures and logs outside the checkout. Use a named interpreter such as `python3`.

Check the affected code through its real interface. Use a supported runner or a Python assertion with the expected message. Keep the command and inputs unchanged through GREEN. If the failure cannot be demonstrated, hold this fix and continue independent work.

## Fresh RED verifier

Inspect the command and all inputs. Confirm the exception fits the task and no required permanent test would be displaced. Use the same standalone capture and client polling rules as ordinary RED.

Run from the assigned checkout root. Replace the placeholders with single-line values. Repeat `--input` for each script and fixture. Omit it only for an inline check without files.

For each capture, run `mktemp -d /absolute/scratchpad/capture.XXXXXXXX` with `/absolute/scratchpad` set to your assigned [session scratchpad](../../scratchpad/SKILL.md) under `/tmp`. Verify you own the new directory and its mode is `0700`. Stop if creation or verification fails.

Replace `/absolute/capture` below with the full directory path that `mktemp` returned. Leave the log path unused so the capture script can create it with mode `0600`. The script rejects symlinks and logs accessible to other accounts.

```sh
~/unix-utils/configs/agents-cli/scripts/capture-tdd-evidence.py --label LABEL --kind RED --temporary --reason 'REASON' --expect 'FAILURE' --input /absolute/script --log /absolute/capture/RED.log -- 'COMMAND'
```

Read the full log. Confirm the intended assertion failed. Reject a pass, an unrelated error, missing evidence or ambiguous output. A matching string alone cannot establish the cause.

Only after that judgment, request approval in a separate call.

```sh
~/unix-utils/configs/agents-cli/scripts/capture-tdd-evidence.py --approve-temporary --label LABEL
```

The verifier hook records the approval. The command checks it against the latest RED. Hold if either step fails.

Give the coder `temporary-approval:` with the pinned HEAD and the verifier's approval, plus `red-log:`. Use the same task, attempt and run label.

Report the label, checkout, unchanged HEAD, exact command and options, inputs, failure log and digest, capture stamp and approval. Leave temporary files outside Git. There is no RED commit.

## GREEN coder

Check the approved failure, original HEAD and inputs before editing production code. Keep the approval with the checklist. Repeat the exact capture, changing only `--kind GREEN` and the absolute log path. Use `GREEN.log` in a [fresh private directory](#fresh-red-verifier) for each attempt. Omit `--note` for temporary captures.

Require the latest GREEN capture to exit zero and verify the same behavior. A failed GREEN may be repaired and repeated. Never restart RED on a label that reached GREEN. Retain the approval, inputs, logs and stamps through the commit check. Commit only the fix after the usual integration and metrics checks. Do not create a placeholder test or empty commit.

## Recovery

On resume, reconcile both specialists' identities, checkout, HEAD, label, inputs and logs with the recorded approval. Resume the first unfinished step. Hold a missing or mismatched proof. If a check needs correction, preserve rejected evidence and follow [rejected RED recovery](three-step-dispatch.md#rejected-red-recovery).

[Upstream testing guidance](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/tdd/SKILL.md) explains the exception for disproportionate setup.
