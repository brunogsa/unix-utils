# CI badges and manual scenarios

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
