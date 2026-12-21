---
name: address-pr-comments
description: "Address GitHub PR review comments in open inline threads. Write a new verdict with full thread histories. Apply selected fixes through address-verdicts. Draft, verify and post AI-signed replies."
---

# Address PR comments

`/address-pr-comments <PR#> [by <logins>] [in <paths>] [--auto] [--in-watch [--check-completion]]`

[Fetch and eligibility](references/fetch-cluster-propose.md) defines both filters.

If a caller passes the retired `--skip-batch-judge`, explain that the batch judgment remains mandatory. Ignore the flag.

Reserve `--in-watch` for `watch-pr` with `--auto` so a watch can handle trusted threads without starting another watch.
`--check-completion` requires `--auto --in-watch`. It checks completion without making changes.
Reject `--auto-solve` and `--no-ask` with an error naming `--auto`.

## Steps 0 to 2. Preflight

For `--check-completion`, check that the live PR and refs match the saved ones, then use [thread completion](references/auto-completion.md).

Skip checkout validation and optional gates for this read-only operation.

Explain that a fresh LLM judge checks each addressed finding, its fix and any draft reply once per batch. This check always runs, even if the developer declines every optional review.

In manual mode, use the [preflight interview](references/preflight-interview.md) to offer correctness, test quality and refactoring reviews separately. Save the choices as `selected_reviews`.

For `--auto`, save `selected_reviews: []` and use the defaults for the other checks and watch. Ask nothing. Stop on uncommitted changes or the wrong branch.

Run the [selected checks](references/opt-in-gates.md) at their scheduled steps. For approved checkout switches, follow [branch switch](references/branch-switch.md).

Record the repo, PR, branch, PR base and head, local HEAD and authenticated GitHub login.

Verify that the PR is live and the local branch and HEAD match it so the findings and proof cover the same code.
Use `gh repo view --json nameWithOwner` and `gh api user -q .login` for identity.

Read the live state and refs with `gh pr view <n> --json state,baseRefName,baseRefOid,headRefName,headRefOid`.
Verify the local branch and HEAD with separate Git calls.

Create a unique scratchpad directory for the run. Save the source snapshot and artifact paths there.

Record decisions, applied SHAs, proof, reviewed head and delivery status as you go so you can resume where you stopped.

## Step 3. Fetch and create the verdict

Use the [selection handoff](references/fetch-cluster-propose.md) to verify which threads qualify. Write a new `verdict_pr-comments_*.md` for each pass, even when no threads qualify.

In a watch, only threads on the trusted allowlist can authorize fixes. Keep the full thread histories in the verdict.

For `--auto`, apply the [legacy reply judgments](references/auto-completion.md) before deciding which threads to act on.

## Step 4. Mark and decide

Follow [the marks round](references/mark-round.md) in both modes. In manual mode, ask the developer to confirm when their marks are ready.

In auto mode, a fresh `reviewer` judges the verdict. The main session records the marks the reviewer supports.

Skip fixes and replies for findings without a valid mark. If no finding has a valid mark, report the verdict. In auto mode, also verify [thread completion](references/auto-completion.md) before returning.

## Steps 5 and 6. Cluster and apply

Follow [clustering and handoff](references/cluster-and-propose.md) to group findings that share a fix. Record the related finding IDs. Send `address-verdicts` the exact verdict path and selected fix IDs.

If the developer chose the full-repo check, record its baseline before the first edit. Workers return provisional commits and proof. The main session handles publication.

## Step 7. Draft and check the batch

If the developer chose the full-repo check, run it before drafting replies.

Write the exact signed GitHub replies in a local Markdown file using [reply patterns](references/reply-patterns.md).

Follow [batch judgment and repair](references/verify-thread-fixes.md) with a fresh judge independent of triage. Make at most one round of corrections and record the final proof.

Finalize only outcomes the recorded evidence supports. Hold the rest.

## Steps 8 and 9. Push and reply

Follow [publication and pending replies](references/reply-posting-and-pending.md) to check for changes and duplicates. Push once after the checks pass and post the exact drafts.

The main session replies to existing open inline threads. The developer resolves threads.

In auto mode, reread threads using [thread completion](references/auto-completion.md) after every pass, even if you only replied or held work.

Follow [after replies](references/after-replies.md) for optional follow-up reviews, a merge into the direct child on explicit request or a CI watch after a push.

## Step 10. Report

Report the verdict and draft paths, applied commits, push status, batch judgment and focused proof.
Link each posted or held reply to its target. List unmarked findings and remaining open threads.

For each review in `selected_reviews`, list the report path and findings or explain why it failed or was skipped. Omit unselected reviews.

Include any optional check, merge and watch results. In auto mode, include the completion result.

## Flowchart

The [workflow diagram](assets/flowchart.md) is for human readers. Update it when the workflow changes. During execution, load only the skill and the references its steps name.
