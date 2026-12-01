# Risk section and evidence rendering

Read before rendering `## Evidências`. Use the [shared evidence section](../../code-review-guide/references/evidence-section.md) through `code-review-guide --render-only`.

Resolve risk with `review-risk` at the intended PR head. Pass the base,
head, risk file, resolved delivery report and manual artifacts to the
renderer. On refresh also pass the current published body and available
CI results. The renderer uses the exact head and preserves older run SHAs.

## Verification evidence

- Read the resolved delivery report before drafting. From the PR worktree run
  `~/unix-utils/configs/ai-docs/agents-cli/skills/implement/scripts/check-delivery-report.py <report>`.

  - Render each finding as `NOT PROVEN: <subject> - <reason>`. On checker exit 2, render the checker failure as `NOT PROVEN: delivery report - <reason>`.

  - With no report, record the missing report under coverage gaps and keep any independently verified proof.

- Render the report's fresh proof under `## Evidences` using the shared format.
  - Paste publishable text. Link only to tracked proof at the PR head or to URLs reviewers can open. For local images or videos, use an approved reviewer-accessible attachment.

  - If the proof cannot be shared safely, render `NOT PROVEN` with the reason. Keep local paths out of GitHub links.

- Read the plan's after-deploy rows and render each as `PENDING AFTER DEPLOY: <item> - step <N> - <who checks, when>`. Omit the step segment for a stepless action.
  - For the same item, keep the pending line in place of a premature `NOT PROVEN` status. List human-checked rows in the delivery report's Attention list with owner and timing.

- Carry forward unresolved report statuses, deduplicated against checker findings and after-deploy rows. Use [dated fences and scenario anchors](manual-evidence.md#proof-status-blocks).

- **A real run of the changed path, kept in the CWD `evidence_<branch-slug>.md`, is copied under `## Evidences` inside a collapsed `<details>`** -- never expanded, never outside the section.
  - Expanded or loose, the run spends page lines that a collapsed block gets for 1.

- **Paste each run's fenced output verbatim** -- a paraphrase such as "rounded to 1058.34" is a claim, not the run.
  - [`manual-evidence.md`](manual-evidence.md) is canonical on what the pasted artifact holds.

- **Check it with `check-pr-evidence.sh --evidence-file <path>`** -- it fails when a fenced block of the evidence file is missing from a collapsed block under Evidences.

## Refresh: a finished CI badge replaces that checker's pasted output

- **Drop a checker's pasted output from `## Evidences` on the next refresh once CI's badge for that checker ended `success` or `failure`** -- the badge is then that checker's evidence.
  - The output was pasted while the badge was pending; keeping it spends page lines on a run the checks tab now shows.

- **Keep the pasted output when the badge ended `skipped`, `cancelled`, `timed_out` or `neutral`** -- none of those proves the checker ran to a verdict.

- **Pasted checker output sits in a collapsed `<details>` whose summary reads `<checker> output`** -- the form the check below finds.

- **Every refresh applies this rule, whoever runs it** -- create-pr step 5, `implement`'s batch-end refresh through `pr-creator`, and `quality-gate`'s own-branch refresh.

- **Check it with `check-pr-evidence.sh --ci-badges <path>`** -- the file holds one `<checker> <conclusion>` line per badge, and the check fails on a finished badge whose `<checker> output` block is still there.
  - Write that file from the PR's checks before the call: `gh pr checks <n> --json name,state --jq '.[] | "\(.name) \(.state | ascii_downcase)"'`, piped into `~/unix-utils/configs/ai-docs/agents-cli/scripts/write-atomically.py <badges path>`.

  - A PR with no checks yet gives an empty file, which drops nothing.

## Manual scenarios: all of them, once each, grouped by flow

- **List every manual scenario the evidence file holds** -- each is one collapsed `<details>` costing 1 line, counted against the Evidences budget in [`pr-page-budget.md`](pr-page-budget.md), which owns how many fit.

- **Show each check once** -- a run that proves a scenario is that scenario's collapsed block, never a second entry beside it.

- **Group the entries by the flow they check, riskiest flow first** -- the summary reads `Scenario N - <flow>: <check>`.
  - The flow name is the group label, so a group costs no extra line.
  - Entries of one flow sit together, in the order a reader would redo them: seed, act, then read back.
  - The flow that changes money values, security boundaries or stored data comes before one that changes a display; the evidence file's own order never decides it.

- **The collapsed automated-tests block comes before every manual group.**

- **The same scenarios show whether the PR rates Low, Medium or High** -- the tier changes the risk block, never which scenarios are listed.

- **Check it with `check-pr-evidence.sh --flow-order "<riskiest flow>,<next flow>,..."`** -- it fails on a repeated check or a flow split by another.
  - It also fails on flows out of the given order, and on a scenario before the automated-tests block.
  - The order inside a group is a judgment the script does not check.
