# Three-step TDD dispatch

Read this for every RED-GREEN dispatch to subagents, including `implement`, `address-verdicts`, a `quality-gate` harness fix or a `[Harness]` task.

## One team per task

Give each task one coordinator with fresh context. Apply the [session budget and client dispatch rules](../../dispatch-and-verify-agent/SKILL.md). Check permissions and reserved slots before each dispatch. Keep the task's checkout, role IDs and allowed children within the root's assignment.

Start each role fresh. In Claude Code, use `Agent` and return to the same role with `SendMessage`. In Codex, use `spawn_agent` with `fork_turns="none"` and return with `followup_task`. If nesting or reuse is unavailable, follow the [serial fallback](../../dispatch-and-verify-agent/SKILL.md).

Use each specialist's pinned model and effort. Override a model only when the caller authorizes it and that specific agent lists it in `allowedModelOverrides`. The verifier has a fixed pin.

## Dispatch the task once

For an eligible [temporary check](temporary-regression-checks.md), the writer supplies the reproducer, the verifier approves its failure and the coder repeats it. At each handoff and resume, use the command, inputs and assertion in place of test IDs. Substitute the approval and original HEAD for the RED commit.

Keep the task ID, attempt, `run-label`, Context, Units and Optional fields together across roles. Include all planned cases across components. Preserve each case's title, input and expected result.

Choose a globally unique label after checking both the checklist and evidence paths are unused. Use a fresh absolute log path per capture. Reuse the label except during [rejected RED recovery](#rejected-red-recovery).

1. Dispatch **`tdd-test-writer`** to map existing failures and write missing tests and empty stubs together. It applies [fast checks](../../test-standards/SKILL.md), [loads only additions](../SKILL.md#select-exact-cases) and leaves changes unstaged.

   The coordinator checks the runner source and paths against every assigned permanent ID. Compare load results only with additions. Build RED from the complete assignment, including existing failures even when the writer ran nothing.

2. Start **`tdd-red-verifier`** fresh with the complete RED selection. It [reviews assertions](../../test-standards/SKILL.md), independently captures RED and commits tests and stubs together only if every case qualifies.

3. Give **`tdd-green-coder`** the accepted cases, verified `red-commit:` and `red-log:`. It implements the task, repeats fast checks and proves each accepted case passes.

   Check integration and metrics before one GREEN commit. Respect caller-owned commits.

## Check reports and resume

After each step, report the task, checkout, HEAD, coordinator and specialist IDs, attempt, label, commit SHAs and proof paths to the root. Keep the [RED report](../../../agents/tdd-red-verifier.md#report-format) and GREEN report with the checklist. Pin each evidence path, entry header, stamp, exact command, raw log path and digest.

Check the commit history, checkout and reports against the task's cases and evidence. Verify that RED pins the reported log digest and that fresh GREEN follows that RED. Compare each role's proof with its [case selection](../SKILL.md#select-exact-cases).

Only the independent verifier judges why a test failed. The coordinator must never open the raw RED log. The root, including in serial fallback, may read the verifier-confirmed entry and mask its output for the delivery record.

On resume, reconcile those records with the checklist, log hashes and actual SHAs. Hold on uncertain ownership, mismatched inputs or missing proof. Resume at the first unfinished step. Never repeat a verified step or send completed GREEN back to the verifier.

## When work fails

Keep each role's distinct ID for the task. Verify the recipient's role before each handoff. Stop a lost worker and confirm release before replacing only that role in fresh context. Pass the verified inputs and preserve attempt limits.

- On a blocked report, follow the caller's failure rules. Quote the verifier's reason before an authorized writer retry. Follow [rejected RED recovery](#rejected-red-recovery) for a rejected capture.

- Return newly discovered behavior or a confirmed repair needing new assertions to the writer. Preserve completed cases and evidence. Require independent RED for the new cases before implementation.

- Return implementation failures to the coder with the accepted RED evidence. Resume GREEN within its repair limits and check each fix and its effects.

## Rejected RED recovery

When a rejected RED capture persists in the open attempt, the [hook](../../../hooks/lib/tdd_commit_evidence/evidence_entries.py) checks it alongside the next RED. A passing RED would still block the corrected commit.

Keep the task, coordinator, writer, attempt history and limits. Before an authorized retry, preserve the rejected entry, raw log, reason, prior checklist and verification history. Record the old and new labels together under the same task.

Stop only the verifier and coder bound to the old label. Confirm release before replacing each in fresh context on first use. Give all three roles the new unique label. Have the writer correct the tests and the verifier recapture RED before GREEN. Keep this label thereafter.
