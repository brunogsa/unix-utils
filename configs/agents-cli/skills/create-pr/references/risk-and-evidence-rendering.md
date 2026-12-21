# Risk section and evidence rendering

Read before rendering `## Evidências`. Use the [pr-proof-section](../../pr-proof-section/SKILL.md) for the shared section.

Run `rate-change-risk` at the intended PR head. Give the renderer the base, head, risk file, delivery report and manual evidence.

On refresh, also pass the published body and available CI results. The renderer uses the exact head and keeps earlier execution SHAs.

## Verification evidence

- Read the delivery report you found before drafting. From the PR worktree run `/implement validate-delivery-report <report>`.

  - Use [pr-proof-section](../../pr-proof-section/SKILL.md) to express older proof findings as achieved and required levels. If the checker fails, report the evidence source issue and include the diagnostic.

  - With no report, record the missing report under coverage gaps and keep any independently verified proof.

- Put current evidence from the report under `## Evidências` in the shared format.
  - Paste publishable text. Link only to tracked proof at the PR head or to URLs reviewers can open. For local images or videos, use an approved reviewer-accessible attachment.

  - If you cannot safely share the proof, explain why in `Lacunas de verificação`. Use `Nível não aferido` if readers cannot inspect a record that supports the claimed level.

- Under `Após o deploy`, list only the plan's checks and actions due after deployment.

  Give each item a row with its required level, owner and timing. Omit the level for actions without a proof target.

  - List human-checked rows in the delivery report's Attention list with owner and timing.

- Show unresolved report items as evidence levels and explain how to close each gap. Remove duplicates across these items, checker findings and after-deploy rows.

- **Copy the actual run of the changed path from `proof_<branch-slug>.md` in the working directory into a collapsed `<details>` under `## Evidências`.** Never expand it or place it elsewhere.
  - A collapsed run uses one rendered line. Expanding it consumes the section's line budget.

- **Paste each run's fenced output verbatim.** A claim like "rounded to 1058.34" omits the original output.
  - Follow [`manual-evidence.md`](manual-evidence.md) to decide what to paste.

- **Run `check-pr-evidence.py --evidence-file <path>` for every selected source.** A missing fenced block from any file fails verification.

## Refresh: a finished CI badge replaces that checker's pasted output

- **Replace pasted checker output with a finished CI badge for the same checker and execution SHA.** Link the badge and mark it with the execution SHA.
  - Keep historical output for a different SHA or when the badge ends without a verdict.
  - Once the checks tab shows the result, the pasted output duplicates it and consumes space.

- **Keep the pasted output if the badge ended `skipped`, `cancelled`, `timed_out` or `neutral`.** None of these results proves the checker reached a verdict.

- **Put pasted checker output in a collapsed `<details>` with the summary `<checker> output`.** The check below looks for this format.

- **Apply this rule on every refresh**, including create-pr step 5, `implement`’s batch-end refresh through `pr-creator` and `quality-gate`’s refresh of its own branch.

- Run `check-pr-evidence.py --ci-badges <path>` with one `<checker> <conclusion> <execution SHA>` line per badge. The check fails if the matching `<checker> output` block remains.
  - Confirm each candidate badge against the run's head SHA before writing it to the file. Leave historical runs and unknown SHAs out.

  - A PR with no checks yet gives an empty file, which drops nothing.

## Manual scenarios: all of them, once each, grouped by flow

- **List every manual scenario in the evidence file.** Give each one a nested `<details>` inside the collapsed manual evidence block.

- **Show each check once.** Put the run that proves a scenario in its collapsed block. Never add a second entry for it.

- **Group entries by the flow they check, riskiest flow first.** Use `Scenario N - <flow>: <check>` as the summary.
  - The flow name is the group label, so a group costs no extra line.
  - Keep each flow together in the order a reader would repeat the steps. Set up the data, perform the action, then read back the result.

  - Put changes to money values, security boundaries or stored data before display changes. Never let the order in the evidence file decide.

- **The collapsed automated-tests block comes before every manual group.**

- **Show the same scenarios for Low, Medium and High risk.** Only the risk block changes with the tier.

- **Check the order with `check-pr-evidence.py --flow-order "<riskiest flow>,<next flow>,..."`.** It fails if a check repeats or one flow interrupts another.
  - It also fails on flows out of the given order, and on a scenario before the automated-tests block.
  - Use your judgment for the order within each group. The script does not check it.
