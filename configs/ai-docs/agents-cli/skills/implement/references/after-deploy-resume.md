# Run pending checks after deploy

Enter on the user's “merged” or “deployed” message, or on watch-pr's successful opt-in deploy handoff.

Use the delivery's plan and report. Skip implement's task execution, gates and publishing.

1. Match the PR, merge commit, plan and report to the delivery. If several fit or an identifier is missing, ask for it before running a check.

   - Read the `After deploy: ` items of the plan's criterion `Proofs` trees on every tier. Use the report to find leaves still pending. End if none remain.

   - Load `proof-standards`.

2. Read GitHub Actions runs for the exact merge commit with `gh run list --commit <sha>` and inspect CI and the expected deploy with `gh run view <run-id>`.

   - Reuse runs verified by watch-pr when its successful handoff includes them.

   - For deploys outside GitHub Actions, use the user's outcome or ask for it.

   - If CI is red, report the failing run with its link and keep the checks open. Go to the decision below.

   - If the deploy failed or is unfinished, record the run or user-reported outcome and keep the affected checks open. Go to the decision below.

     Add a dated line, `NOT PROVEN: post-deploy check - actual <N>/7 or unassessed, required <M>/7 - deploy failed|not finished`. Use only an independently assessed score supported by surviving current evidence.

3. Once the relevant deploy succeeds and prerequisites are met, run the pending AI-owned checks that can be performed read-only.

   - Leave human-owned actions in Attention. If a check needs a human action or a remote write, record the prerequisite and leave the check pending.

4. Save the commands, outputs and resulting state with [delivery evidence](delivery-evidence.md).

   - Record the deployed commit and environment. Update the local report with each result and evidence link.

   - Pass the evidence and planned item to `proof-review`. Record its independent Actual Evidence Score, or `unassessed` if unavailable.
     - Record the Required Score (7/7 for mandatory production verification) and keep shortfalls `NOT PROVEN`. Keep unrun checks open with their reasons.

## Wait for the user's decision

After reporting the outcomes, wait for the user to choose revert, hotfix or all good.

On red CI, a failed deploy or a failed proof, prepare a local hotfix or revert proposal and recommend one with its reason.

Apply the chosen action only after the user decides. Resume mode reads remote state and updates local evidence and the report.
