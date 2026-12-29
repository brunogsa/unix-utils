# Mutation candidates and workload

## Rank candidates before measurement

For trusted, confirmed Medium or High gates, run the metrics command with `--diff <BASE>...<REVIEWED> --mutation-candidates` before measurement.

Rank candidates across languages once. Explain each failure, affected parties and consequences.

Use available coverage, CRAP, relative churn and test scope. Include evidence of consequential interactions that only E2E tests demonstrate. Break ties in consequences by runtime when both costs are known.

Save the ranking JSON with the candidate response's `base` and `head` and `files` as an ordered list of `{file, reason}` records.

Apply the decision file's privacy rules to the ranking. Use a regular file outside the checkout, owned by the current user, with mode 0600 and no symlink.

Pass its absolute path to measurement. An empty candidate list needs no ranking. Replace an invalid ranking once using a fresh candidate response.

Measure the full change on the first run. After each repair, keep the original base and refresh the decision and ranking for the new head.

Pass the previous private report from this gate as `--reuse-report <ABS_JSON>` and save the new report separately. Source-only runs need current coverage receipts for the reviewed head.

The report covers the full change since the base. Retry incomplete measurements before claiming they passed.

## Report measurements

Report each file that ran and its estimated workload from `mutation_estimates`. Separate policy exemptions in `mutation_skip_reason` from budget skips in `mutants_not_run`.

Budget skips are advisory and leave measurements incomplete. Include reasons, test times and mutant counts when available. Report survivors and tool failures separately.
