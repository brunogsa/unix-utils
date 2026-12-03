---
name: address-pr-comments
description: "Address GitHub PR review comments in open inline threads. Make a fresh verdict with full thread history, apply selected fixes through address-verdicts, and draft, verify, and post AI-signed replies."
---

# Address PR Comments

`/address-pr-comments <PR#> [by <logins>] [in <paths>] [--auto] [--skip-batch-judge] [--in-watch [--check-completion]]`

[Fetch and eligibility](references/fetch-cluster-propose.md) defines both filters.
`--auto` delegates triage before main writes marks. `--skip-batch-judge` omits
only the batch judgment. Reserve `--in-watch` for `watch-pr` with `--auto` so
a watch can handle trusted threads without starting another watch.
`--check-completion` requires `--auto --in-watch` and returns a fresh completion
result without making changes. Reject
`--auto-solve` and `--no-ask` with an error naming `--auto`.

## Steps 0 to 2. Preflight

For `--check-completion`, verify the pinned live PR identity and refs, then
use [thread completion](references/auto-completion.md). Skip checkout
validation and optional gates for this read-only operation.

Use the [preflight interview](references/preflight-interview.md) for manual runs.
For `--auto`, use its defaults for optional gates and watch, ask nothing, and
stop if the checkout is dirty or on the wrong branch. Run opted-in checks from
[opt-in gates](references/opt-in-gates.md), and handle approved checkout switches
with [branch switch](references/branch-switch.md). Capture repo, PR, branch,
PR base and head, local HEAD, and authenticated GitHub login. Require a live PR
and the correct branch and head so findings and proofs describe the same code.
Use `gh repo view --json nameWithOwner` and `gh api user -q .login` for identity.
Read live state and refs with
`gh pr view <n> --json state,baseRefName,baseRefOid,headRefName,headRefOid`.
Verify the local branch and HEAD with separate Git calls.

Create a unique scratchpad directory for the run. Record the source snapshot,
artifact paths, decisions, applied SHAs, proof, reviewed head, and delivery state
as they occur so a resumed run can continue from the right step.

## Step 3. Fetch and create the verdict

Use the [selection handoff](references/fetch-cluster-propose.md) to obtain a
verified selection. Write a fresh `verdict_pr-comments_*.md` for the action
pass even when no threads qualify. In a watch the trusted allowlist limits
which threads can authorize fixes. The verdict preserves full histories.
For `--auto`, apply the [legacy reply judgments](references/auto-completion.md)
before building the action batch.

## Step 4. Mark and decide

Follow [the marks round](references/mark-round.md) in both modes. Manual mode
asks the developer to confirm once their marks are ready. In auto mode, a fresh
`reviewer` judges the verdict and main records the supported marks. Apply nothing
and post nothing for a finding with no valid mark. If no valid mark remains,
report the verdict and, in auto mode, verify [thread completion](references/auto-completion.md)
before returning.

## Steps 5 and 6. Cluster and apply

Use [clustering and handoff](references/cluster-and-propose.md) to group shared
fixes, record related finding IDs, and send the exact verdict path and selected
fix IDs to `address-verdicts`. Capture the opted-in full-repo baseline before the
first edit. Main owns publication. Workers return provisional commits and proof.

## Step 7. Draft and check the batch

Draft exact signed GitHub bodies in a local Markdown file using
[reply patterns](references/reply-patterns.md). Follow
[batch judgment and repair](references/verify-thread-fixes.md) to verify fixes
and replies together once, apply at most one correction round, and record the
final proof. Run an opted-in full-repo gate before the batch judgment. Hold
unproved work and finalize only outcomes backed by the recorded evidence.

## Steps 8 and 9. Push and reply

Use [publication and pending replies](references/reply-posting-and-pending.md)
for freshness, duplicate checks, one guarded push, and posting the exact draft
bodies. Main posts to existing open inline threads. The developer resolves
threads. In auto mode re-read the threads using [thread completion](references/auto-completion.md)
after every action pass, including reply-only and held work.
Follow [after replies](references/after-replies.md) for optional review
tails, an explicitly requested direct-child merge, or a CI watch after a push.

## Step 10. Report

Report the verdict and draft paths, applied commits and push status, batch
judgment and focused proof, posted and held replies with target links, unmarked
findings, and the remaining open threads. In auto mode include the completion
result. Include opt-in gate, tail, merge and
watch results when applicable.

End with `<!-- claude-done: address-pr-comments[ scope=<base>..<head>] -->` alone
on its own line. Include `scope=<base>..<head>` when the applied range is known.

## Flowchart

[Workflow diagram](assets/flowchart.md) is for the human reader. Update it
when the workflow changes. During execution, load only the skill and the
references its steps name.
