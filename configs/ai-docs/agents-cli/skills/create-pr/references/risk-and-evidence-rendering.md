# Risk section and evidence rendering

Read before rendering `## Evidências`. Use the [format-pr-evidence](../../format-pr-evidence/SKILL.md) for the shared section.

Resolve risk with `rate-change-risk` at the intended PR head. Pass the base,
head, risk file, resolved delivery report and manual artifacts to the
renderer. On refresh also pass the current published body and available
CI results. The renderer uses the exact head and preserves older run SHAs.

## Verification evidence

- Read the resolved delivery report before drafting. From the PR worktree run
  `/implement validate-delivery-report <report>`.

  - Translate legacy proof findings into the achieved and required levels from the [shared format](../../format-pr-evidence/references/evidence-section.md). Report a checker failure as an evidence source issue with its diagnostic.

  - With no report, record the missing report under coverage gaps and keep any independently verified proof.

- Render the report's fresh proof under `## Evidências` using the shared format.
  - Paste publishable text. Link only to tracked proof at the PR head or to URLs reviewers can open. For local images or videos, use an approved reviewer-accessible attachment.

  - If the proof cannot be shared safely, explain the limitation in `Lacunas de verificação`. Use `Nível não aferido` when the reader has no inspectable receipt for the claimed level.

- Render the plan's after-deploy rows under `Após o deploy` with the required level, owner, and timing. Use one row per item and omit the level for a stepless action.

  - List human-checked rows in the delivery report's Attention list with owner and timing.

- Carry forward unresolved report statuses as evidence levels and explain what closes each gap. Deduplicate against checker findings and after-deploy rows.

- **A real run of the changed path, kept in the CWD `evidence_<branch-slug>.md`, is copied under `## Evidências` inside a collapsed `<details>`** -- never expanded, never outside the section.
  - Expanded or loose, the run spends page lines that a collapsed block gets for 1.

- **Paste each run's fenced output verbatim** -- a paraphrase such as "rounded to 1058.34" is a claim, not the run.
  - [`manual-evidence.md`](manual-evidence.md) is canonical on what the pasted artifact holds.

- **Run `check-pr-evidence.sh --evidence-file <path>` for every selected source.** A missing fenced block from any file fails verification.

## Refresh: a finished CI badge replaces that checker's pasted output

- **Replace pasted checker output with a finished CI badge for the same checker and execution SHA.** Link and stamp the badge.
  Keep historical output for a different SHA or when the badge ends without a verdict.
  - The output was pasted while the badge was pending; keeping it spends page lines on a run the checks tab now shows.

- **Keep the pasted output when the badge ended `skipped`, `cancelled`, `timed_out` or `neutral`** -- none of those proves the checker ran to a verdict.

- **Pasted checker output sits in a collapsed `<details>` whose summary reads `<checker> output`** -- the form the check below finds.

- **Every refresh applies this rule, whoever runs it** -- create-pr step 5, `implement`'s batch-end refresh through `pr-creator`, and `quality-gate`'s own-branch refresh.

- **Check it with `check-pr-evidence.sh --ci-badges <path>`** -- the file holds one `<checker> <conclusion> <execution SHA>` line per badge, and the check fails when the matching `<checker> output` block is still there.
  - Confirm each candidate badge against the run's head SHA before writing it to the file. Leave historical runs and unknown SHAs out.

  - A PR with no checks yet gives an empty file, which drops nothing.

## Manual scenarios: all of them, once each, grouped by flow

- **List every manual scenario the evidence file holds** -- each is a nested `<details>` inside the collapsed manual evidence block.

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
