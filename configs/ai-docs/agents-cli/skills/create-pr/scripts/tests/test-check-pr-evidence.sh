#!/usr/bin/env bash
# test-check-pr-evidence.sh - plain-bash test file for
# check-pr-evidence.sh.
#
# Usage:
#   bash test-check-pr-evidence.sh
#
# Exits 0 when every assertion passes, non-zero otherwise.
# No bats dependency by design, matching the other scripts in
# this skill's test suite.

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$script_dir/check-pr-evidence.sh"

work_dir=$(mktemp -d)
trap 'rm -rf "$work_dir"' EXIT

pass_count=0
fail_count=0

# assert_eq - inline assert helper: compares expected vs actual,
# prints ok/not-ok.
assert_eq() {
  local description="$1" expected="$2" actual="$3"
  if [ "$expected" = "$actual" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - %s\n' "$description"
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - %s\n  expected: %s\n  actual:   %s\n' "$description" "$expected" "$actual"
  fi
}

# run_script - invokes check-pr-evidence.sh with any number of
# args, capturing stdout/exit code into VERDICT_OUT and
# VERDICT_EXIT. stderr goes to a file rather than a variable:
# no assertion below reads a diagnostic's wording.
run_script() {
  local out_file="$work_dir/stdout.txt"
  local err_file="$work_dir/stderr.txt"
  VERDICT_EXIT=0
  bash "$SCRIPT" "$@" >"$out_file" 2>"$err_file" || VERDICT_EXIT=$?
  VERDICT_OUT=$(cat "$out_file")
}

# write_body - writes the given PR-body markdown to a fresh
# fixture under work_dir, returns its path via stdout.
write_body() {
  local name="$1" body="$2"
  local path="$work_dir/$name.md"
  printf '%s\n' "$body" > "$path"
  printf '%s' "$path"
}

it_should_pass_a_scenario_whose_block_pastes_a_fenced_response_body() {
  local fixture
  fixture=$(write_body "happy-fenced-artifact" '## Evidences

12 tests added, covering 5 acceptance criteria.

<a id="scenario-1"></a>
<details>
<summary>Scenario 1 - kit-less collection against Oracle EBS on stage</summary>

Ran a kit-less collection against Oracle EBS on stage, 2026-09-18 14:02 UTC.

`POST /v1/collections` → `201 Created`:

```json
{ "collectionId": 88421, "totalItems": 3 }
```

</details>')
  run_script "$fixture"
  assert_eq "should pass a scenario whose block pastes a fenced response body (exit code)" "0" "$VERDICT_EXIT"
}

it_should_pass_a_scenario_whose_only_artifact_is_a_screenshot() {
  local fixture
  fixture=$(write_body "happy-image-artifact" '## Evidences

<a id="scenario-1"></a>
<details>
<summary>Scenario 1 - invoice drawer on stage</summary>

Opened the invoice drawer on stage, 2026-09-18, and read back the rendered total.

![invoice drawer showing R$ 1.058,33](https://user-images.githubusercontent.com/1/drawer.png)

</details>')
  run_script "$fixture"
  assert_eq "should pass a scenario whose only artifact is a screenshot (exit code)" "0" "$VERDICT_EXIT"
}

it_should_fail_a_scenario_whose_only_fence_is_a_mermaid_diagram() {
  local fixture
  fixture=$(write_body "mermaid-is-not-evidence" '## Evidences

<a id="scenario-1"></a>
<details>
<summary>Scenario 1 - sync flow walked on stage</summary>

Walked the sync flow on stage, 2026-09-18, and confirmed each hop.

```mermaid
graph LR
  A[collection] --> B[Oracle EBS]
```

</details>')
  run_script "$fixture"
  assert_eq "should fail a scenario whose only fence is a mermaid diagram, since a diagram is not evidence of a run (exit code)" "3" "$VERDICT_EXIT"
  assert_eq "should name the scenario missing its artifact when the only fence is mermaid (breakdown)" "1" "$(printf '%s\n' "$VERDICT_OUT" | grep -c 'scenario 1')"
}

it_should_fail_a_scenario_that_narrates_findings_in_prose_bullets_only() {
  local fixture
  fixture=$(write_body "regression-narrated-findings" '## Evidences

<a id="scenario-1"></a>
<details>
<summary>Scenario 1 - kit-less collection shapes against Oracle EBS and SGE</summary>

Ran four kit-less-collection shapes against Oracle EBS and three against SGE
directly on stage, 2026-09-18, reading back each ERP response.

- Oracle EBS accepted all four shapes and returned the professor lines.
- SGE rejected the kit-less shape and returned a validation error.
- No duplicate agreements were created by either ERP.

</details>')
  run_script "$fixture"
  assert_eq "REGRESSION: should fail a scenario that narrates findings in prose bullets only, with no request, response body or pasted artifact (exit code)" "3" "$VERDICT_EXIT"
  assert_eq "REGRESSION: should name the narrated scenario in the breakdown rather than only a total (breakdown)" "1" "$(printf '%s\n' "$VERDICT_OUT" | grep -c 'scenario 1')"
}

it_should_fail_a_scenario_link_that_points_at_no_anchor() {
  local fixture
  fixture=$(write_body "dangling-scenario-link" '## Acceptance criteria

> Covered by [manual tests](#scenario-2).

## Evidences

<a id="scenario-1"></a>
<details>
<summary>Scenario 1 - kit-less collection against Oracle EBS on stage</summary>

Ran it on stage, 2026-09-18.

```text
201 Created
```

</details>')
  run_script "$fixture"
  assert_eq "should fail a scenario link that points at no anchor (exit code)" "3" "$VERDICT_EXIT"
  assert_eq "should name the dangling link target in the breakdown (breakdown)" "1" "$(printf '%s\n' "$VERDICT_OUT" | grep -c 'scenario 2')"
}

it_should_warn_when_a_scenario_carries_an_artifact_but_no_date() {
  local fixture
  fixture=$(write_body "artifact-without-date" '## Evidences

<a id="scenario-1"></a>
<details>
<summary>Scenario 1 - kit-less collection against Oracle EBS on stage</summary>

`POST /v1/collections` → `201 Created`:

```json
{ "collectionId": 88421 }
```

</details>')
  run_script "$fixture"
  assert_eq "should warn when a scenario carries an artifact but no date anywhere in its block (exit code)" "2" "$VERDICT_EXIT"
}

it_should_pass_a_fully_automated_body_with_no_scenario_anchors() {
  local fixture
  fixture=$(write_body "fully-automated" '## Evidences

12 tests added, covering the 5 acceptance criteria in the appendix.')
  run_script "$fixture"
  assert_eq "should pass a fully automated body whose Evidences carries only the counted-tests line (exit code)" "0" "$VERDICT_EXIT"
}

it_should_exit_1_when_the_file_does_not_exist() {
  run_script "$work_dir/does-not-exist.md"
  assert_eq "should exit 1 when the file does not exist" "1" "$VERDICT_EXIT"
  assert_eq "should exit 1 when the file does not exist (nothing on stdout)" "" "$VERDICT_OUT"
}

it_should_exit_1_when_called_with_no_argument() {
  run_script
  assert_eq "should exit 1 when called with no argument" "1" "$VERDICT_EXIT"
}

# stderr_hits - counts the lines of the last run's stderr that
# hold the given text, so a usage-error test proves the exit 1
# came from the guard it targets and not from another one.
stderr_hits() {
  grep -c -- "$1" "$work_dir/stderr.txt"
}

it_should_exit_1_when_risk_is_given_with_no_tier() {
  local fixture
  fixture=$(write_body "usage-risk-no-value" "## Evidences

12 tests added, covering 5 acceptance criteria.")
  run_script "$fixture" --risk
  assert_eq "should exit 1 when --risk is the last argument with no tier (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should name the missing tier on stderr" "1" "$(stderr_hits '^error: --risk needs a tier')"
}

it_should_exit_1_when_evidence_file_is_given_with_no_path() {
  local fixture
  fixture=$(write_body "usage-evidence-file-no-value" "## Evidences

12 tests added, covering 5 acceptance criteria.")
  run_script "$fixture" --evidence-file
  assert_eq "should exit 1 when --evidence-file is the last argument with no path (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should name the missing path on stderr" "1" "$(stderr_hits '^error: --evidence-file needs a path')"
}

it_should_exit_1_when_flow_order_is_given_with_no_flow_list() {
  local fixture
  fixture=$(write_body "usage-flow-order-no-value" "## Evidences

12 tests added, covering 5 acceptance criteria.")
  run_script "$fixture" --flow-order
  assert_eq "should exit 1 when --flow-order is the last argument with no list (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should name the missing flow list on stderr" "1" "$(stderr_hits '^error: --flow-order needs a comma-separated flow list')"
}

it_should_exit_1_when_ci_badges_is_given_with_no_path() {
  local fixture
  fixture=$(write_body "usage-ci-badges-no-value" "## Evidences

12 tests added, covering 5 acceptance criteria.")
  run_script "$fixture" --ci-badges
  assert_eq "should exit 1 when --ci-badges is the last argument with no path (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should name the missing path on stderr" "1" "$(stderr_hits '^error: --ci-badges needs a path')"
}

it_should_exit_1_when_the_evidence_file_does_not_exist() {
  local fixture
  fixture=$(write_body "usage-evidence-file-missing" "## Evidences

12 tests added, covering 5 acceptance criteria.")
  run_script --evidence-file "$work_dir/no-such-evidence.md" "$fixture"
  assert_eq "should exit 1 when the evidence file does not exist (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should say the evidence file was not found on stderr" "1" "$(stderr_hits '^error: evidence file not found')"
}

it_should_exit_1_when_the_ci_badges_file_does_not_exist() {
  local fixture
  fixture=$(write_body "usage-ci-badges-missing" "## Evidences

12 tests added, covering 5 acceptance criteria.")
  run_script --ci-badges "$work_dir/no-such-badges.txt" "$fixture"
  assert_eq "should exit 1 when the CI badges file does not exist (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should say the CI badges file was not found on stderr" "1" "$(stderr_hits '^error: CI badges file not found')"
}

it_should_exit_1_when_the_risk_tier_is_not_low_medium_or_high() {
  local fixture
  fixture=$(write_body "usage-risk-bogus" "## Evidences

12 tests added, covering 5 acceptance criteria.")
  run_script --risk Bogus "$fixture"
  assert_eq "should exit 1 when --risk names a tier other than Low, Medium or High (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should name the rejected tier on stderr" "1" "$(stderr_hits '^error: --risk takes Low, Medium or High, got: Bogus')"
}

# risk_block - a collapsed risk section: tier on the summary,
# one reason line inside.
risk_block() {
  local summary="$1"
  printf '<details>\n<summary>%s</summary>\n\nThe change rewrites how stored invoice totals are rounded.\n\n</details>\n' "$summary"
}

it_should_pass_a_collapsed_risk_block_whose_summary_shows_the_stored_tier_when_create_pr_writes_a_pr_description() {
  local fixture
  fixture=$(write_body "risk-collapsed" "## Evidences

$(risk_block 'Risk: Medium')

12 tests added, covering 5 acceptance criteria.")
  run_script --risk Medium "$fixture"
  assert_eq "should pass a collapsed risk block whose summary shows the stored tier (exit code)" "0" "$VERDICT_EXIT"
}

it_should_accept_the_pt_br_label_of_the_stored_risk_tier_when_create_pr_writes_a_pr_description() {
  local fixture
  fixture=$(write_body "risk-pt-br-label" "## Evidences

$(risk_block 'Risk: Médio')")
  run_script --risk Medium "$fixture"
  assert_eq "should accept the PT-BR label of the stored tier (exit code)" "0" "$VERDICT_EXIT"
}

it_should_fail_when_the_description_has_no_risk_section_when_create_pr_writes_a_pr_description() {
  local fixture
  fixture=$(write_body "risk-missing" '## Evidences

12 tests added, covering 5 acceptance criteria.')
  run_script --risk Medium "$fixture"
  assert_eq "should fail when the description has no risk section (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_when_the_risk_section_starts_expanded_when_create_pr_writes_a_pr_description() {
  local fixture
  fixture=$(write_body "risk-expanded" "## Evidences

$(risk_block 'Risk: Medium' | sed 's/^<details>/<details open>/')")
  run_script --risk Medium "$fixture"
  assert_eq "should fail when the risk section starts expanded (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_when_the_risk_section_shows_a_tier_other_than_the_stored_one_when_create_pr_writes_a_pr_description() {
  local fixture
  fixture=$(write_body "risk-other-tier" "## Evidences

$(risk_block 'Risk: Low')")
  run_script --risk Medium "$fixture"
  assert_eq "should fail when the risk section shows a tier other than the stored one (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_when_the_risk_section_gives_no_reason_when_create_pr_writes_a_pr_description() {
  local fixture
  fixture=$(write_body "risk-no-reasons" '## Evidences

<details>
<summary>Risk: Medium</summary>

</details>')
  run_script --risk Medium "$fixture"
  assert_eq "should fail when the risk section gives no reason (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_a_risk_block_placed_under_context() {
  local fixture
  fixture=$(write_body "risk-under-context" "## Context

$(risk_block 'Risk: Medium')

## Evidences

12 tests added, covering 5 acceptance criteria.")
  run_script --risk Medium "$fixture"
  assert_eq "should fail when the risk block sits under Context and Evidences holds only the coverage line (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_a_risk_block_that_is_not_the_first_block_under_evidences() {
  local fixture
  fixture=$(write_body "risk-after-coverage-line" "## Evidences

12 tests added, covering 5 acceptance criteria.

$(risk_block 'Risk: Medium')")
  run_script --risk Medium "$fixture"
  assert_eq "should fail when the coverage line comes before the risk block under Evidences (exit code)" "3" "$VERDICT_EXIT"
}

# write_run_evidence_file - writes the verification run's
# evidence file, returns its path via stdout.
write_run_evidence_file() {
  local evidence_file="$work_dir/evidence_invoice-rounding.md"
  printf '%s\n' '# Evidence

2026-11-20T10:00:00-03:00, stage.erp.example.com

```text
round_total(1058.335) -> 1058.34
stored_total -> 1058.34
```' > "$evidence_file"
  printf '%s' "$evidence_file"
}

it_should_pass_when_the_runs_verbatim_output_sits_in_a_collapsed_block_under_evidences_when_create_pr_copies_it_into_the_pr_description() {
  local evidence_file fixture
  evidence_file=$(write_run_evidence_file)
  fixture=$(write_body "evidence-collapsed" '## Evidences

12 tests added, covering 5 acceptance criteria.

<details>
<summary>Verification run - round its total</summary>

2026-11-20T10:00:00-03:00, stage.erp.example.com

```text
round_total(1058.335) -> 1058.34
stored_total -> 1058.34
```

</details>')
  run_script --evidence-file "$evidence_file" "$fixture"
  assert_eq "should pass when the run's verbatim output sits in a collapsed block under Evidences (exit code)" "0" "$VERDICT_EXIT"
}

it_should_fail_when_the_runs_output_sits_in_an_expanded_block_when_create_pr_copies_it_into_the_pr_description() {
  local evidence_file fixture
  evidence_file=$(write_run_evidence_file)
  fixture=$(write_body "evidence-expanded" '## Evidences

<details open>
<summary>Verification run - round its total</summary>

```text
round_total(1058.335) -> 1058.34
stored_total -> 1058.34
```

</details>')
  run_script --evidence-file "$evidence_file" "$fixture"
  assert_eq "should fail when the run's output sits in an expanded block (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_when_the_block_paraphrases_the_run_instead_of_pasting_its_output_when_create_pr_copies_it_into_the_pr_description() {
  local evidence_file fixture
  evidence_file=$(write_run_evidence_file)
  fixture=$(write_body "evidence-paraphrased" '## Evidences

<details>
<summary>Verification run - round its total</summary>

```text
rounded to 1058.34
```

</details>')
  run_script --evidence-file "$evidence_file" "$fixture"
  assert_eq "should fail when the block paraphrases the run instead of pasting its output (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_when_the_run_sits_outside_the_evidences_section_when_create_pr_copies_it_into_the_pr_description() {
  local evidence_file fixture
  evidence_file=$(write_run_evidence_file)
  fixture=$(write_body "evidence-outside-evidences" '## Context

<details>
<summary>Verification run - round its total</summary>

```text
round_total(1058.335) -> 1058.34
stored_total -> 1058.34
```

</details>

## Evidences

12 tests added, covering 5 acceptance criteria.')
  run_script --evidence-file "$evidence_file" "$fixture"
  assert_eq "should fail when the run sits outside the Evidences section (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_an_evidence_file_holding_only_a_diagram_with_no_run_to_copy_when_create_pr_copies_it_into_the_pr_description() {
  local evidence_file="$work_dir/evidence_invoice-rounding.md"
  local fixture
  printf '%s\n' '# Evidence

```mermaid
graph TD; A-->B
```' > "$evidence_file"
  fixture=$(write_body "evidence-diagram-only" '## Evidences

12 tests added, covering 5 acceptance criteria.

<details>
<summary>Verification run - round its total</summary>

```text
round_total(1058.335) -> 1058.34
```

</details>')
  run_script --evidence-file "$evidence_file" "$fixture"
  assert_eq "should fail an evidence file holding only a diagram, with no run to copy (exit code)" "3" "$VERDICT_EXIT"
  assert_eq "should say the evidence file holds no run to copy (breakdown)" "1" "$(printf '%s\n' "$VERDICT_OUT" | grep -c 'HOLDS NO FENCED RUN')"
}

it_should_fail_an_evidence_block_whose_first_line_matches_only_the_tail_of_a_pasted_line() {
  local evidence_file="$work_dir/evidence_edited-first-line.md"
  printf '%s\n' '# Evidence

```text
stored_total -> 1058.34
round_total(1058.335) -> 1058.34
```' > "$evidence_file"

  local fixture
  fixture=$(write_body "evidence-first-line-edited" '## Evidences

<details>
<summary>Verification run - round its total</summary>

```text
old stored_total -> 1058.34
round_total(1058.335) -> 1058.34
```

</details>')
  run_script --evidence-file "$evidence_file" "$fixture"
  assert_eq "should fail when the block's first line is only the tail of an edited pasted line (exit code)" "3" "$VERDICT_EXIT"
}

# scenario_block - one collapsed manual scenario with a dated,
# pasted artifact. The summary carries `<flow>: <check>`.
scenario_block() {
  local number="$1" flow="$2" check="$3"
  printf '<a id="scenario-%s"></a>\n<details>\n<summary>Scenario %s - %s: %s</summary>\n\n2026-11-20T10:0%s:00-03:00, stage.erp.example.com\n\n```text\n%s -> ok\n```\n\n</details>\n\n' \
    "$number" "$number" "$flow" "$check" "$number" "$check"
}

# grouped_five_scenarios - 5 collapsed scenarios grouped by
# flow: 3 under Invoice rounding, then 2 under CSV export.
grouped_five_scenarios() {
  local invoice_group csv_group
  invoice_group="$(scenario_block 1 'Invoice rounding' 'seed an invoice')$(scenario_block 2 'Invoice rounding' 'round its total')$(scenario_block 3 'Invoice rounding' 'read the stored total')"
  csv_group="$(scenario_block 4 'CSV export' 'export the CSV')$(scenario_block 5 'CSV export' 'read the CSV header')"
  printf '%s%s' "$invoice_group" "$csv_group"
}

it_should_pass_5_collapsed_scenarios_past_the_old_cap_grouped_riskiest_flow_first_when_create_pr_writes_evidences() {
  local fixture
  fixture=$(write_body "grouped-riskiest-first" "## Evidences

$(risk_block 'Risk: High')

12 tests added, covering 5 acceptance criteria.

$(grouped_five_scenarios)")
  run_script --risk High --flow-order 'Invoice rounding,CSV export' "$fixture"
  assert_eq "should pass 5 collapsed scenarios, past the old cap of 3, grouped riskiest flow first (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should count all 5 scenarios (verdict)" "1" "$(printf '%s\n' "$VERDICT_OUT" | grep -c '5 manual scenarios')"
}

it_should_show_the_same_5_scenarios_when_the_pr_rates_low_or_medium_when_create_pr_writes_evidences() {
  local fixture tier
  for tier in Low Medium; do
    fixture=$(write_body "grouped-tier-$tier" "## Evidences

$(risk_block "Risk: $tier")

12 tests added, covering 5 acceptance criteria.

$(grouped_five_scenarios)")
    run_script --risk "$tier" --flow-order 'Invoice rounding,CSV export' "$fixture"
    assert_eq "should show the same 5 scenarios when the PR rates $tier (exit code)" "0" "$VERDICT_EXIT"
  done
}

it_should_fail_when_the_lower_risk_flows_group_comes_before_the_higher_risk_one_when_create_pr_writes_evidences() {
  local fixture
  fixture=$(write_body "grouped-lowest-first" "## Evidences

12 tests added, covering 5 acceptance criteria.

$(scenario_block 1 'CSV export' 'export the CSV')$(scenario_block 2 'CSV export' 'read the CSV header')$(scenario_block 3 'Invoice rounding' 'seed an invoice')$(scenario_block 4 'Invoice rounding' 'round its total')$(scenario_block 5 'Invoice rounding' 'read the stored total')")
  run_script --flow-order 'Invoice rounding,CSV export' "$fixture"
  assert_eq "should fail when the lower-risk flow's group comes before the higher-risk one (exit code)" "3" "$VERDICT_EXIT"
  assert_eq "should name the out-of-order flow (breakdown)" "1" "$(printf '%s\n' "$VERDICT_OUT" | grep -c 'OUT OF ORDER')"
}

it_should_fail_when_a_flows_entries_are_split_by_another_flows_when_create_pr_writes_evidences() {
  local fixture
  fixture=$(write_body "scattered-flow" "## Evidences

12 tests added, covering 5 acceptance criteria.

$(scenario_block 1 'Invoice rounding' 'seed an invoice')$(scenario_block 2 'CSV export' 'export the CSV')$(scenario_block 3 'Invoice rounding' 'round its total')")
  run_script --flow-order 'Invoice rounding,CSV export' "$fixture"
  assert_eq "should fail when a flow's entries are split by another flow's (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_when_the_same_check_is_shown_twice_when_create_pr_writes_evidences() {
  local fixture
  fixture=$(write_body "repeated-check" "## Evidences

12 tests added, covering 5 acceptance criteria.

$(scenario_block 1 'Invoice rounding' 'round its total')$(scenario_block 2 'Invoice rounding' 'round its total')")
  run_script --flow-order 'Invoice rounding' "$fixture"
  assert_eq "should fail when the same check is shown twice (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_when_a_group_comes_before_the_automated_coverage_line_when_create_pr_writes_evidences() {
  local fixture
  fixture=$(write_body "group-before-coverage-line" "## Evidences

$(scenario_block 1 'Invoice rounding' 'seed an invoice')
12 tests added, covering 5 acceptance criteria.")
  run_script --flow-order 'Invoice rounding' "$fixture"
  assert_eq "should fail when a group comes before the automated-coverage line (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_a_group_above_the_coverage_line_even_when_a_context_paragraph_sits_above_evidences_when_create_pr_writes_evidences() {
  local fixture
  fixture=$(write_body "context-paragraph-before-evidences" "## Context

Rounds invoice totals half-up before storing them.

## Evidences

$(scenario_block 1 'Invoice rounding' 'seed an invoice')
12 tests added, covering 5 acceptance criteria.")
  run_script --flow-order 'Invoice rounding' "$fixture"
  assert_eq "should fail a group above the coverage line even when a Context paragraph sits above Evidences (exit code)" "3" "$VERDICT_EXIT"
}

it_should_fail_a_scenario_whose_flow_is_missing_from_the_flow_order_or_not_named_in_its_summary() {
  local fixture
  fixture=$(write_body "unlisted-flow" "## Evidences

12 tests added, covering 5 acceptance criteria.

$(scenario_block 1 'Unlisted flow' 'x')")
  run_script --flow-order 'Invoice rounding' "$fixture"
  assert_eq "should fail a scenario whose flow is not in the flow order (exit code)" "3" "$VERDICT_EXIT"
  assert_eq "should name the flow missing from the order (breakdown)" "1" "$(printf '%s\n' "$VERDICT_OUT" | grep -c 'FLOW NOT IN THE ORDER GIVEN - "Unlisted flow"')"

  fixture=$(write_body "summary-without-flow" "## Evidences

12 tests added, covering 5 acceptance criteria.

<a id=\"scenario-1\"></a>
<details>
<summary>Scenario 1 - export the CSV</summary>

2026-11-20T10:01:00-03:00, stage.erp.example.com

\`\`\`text
export the CSV -> ok
\`\`\`

</details>")
  run_script --flow-order 'Invoice rounding' "$fixture"
  assert_eq "should fail a scenario summary that names no flow before a colon (exit code)" "3" "$VERDICT_EXIT"
  assert_eq "should flag the empty flow (breakdown)" "1" "$(printf '%s\n' "$VERDICT_OUT" | grep -c 'FLOW NOT IN THE ORDER GIVEN - ""')"
}

# lint_output_block - a collapsed block pasting the lint
# checker's output.
lint_output_block() {
  printf '%s' '<details>
<summary>lint output</summary>

```text
eslint . -> 0 problems
```

</details>'
}

# pasted_lint_body - writes a PR body whose Evidences still
# pastes the lint checker's output, returns its path via stdout.
pasted_lint_body() {
  write_body "pasted-lint-output" "## Evidences

12 tests added, covering 5 acceptance criteria.

$(lint_output_block)"
}

it_should_fail_a_finished_lint_badge_whose_pasted_output_is_still_in_evidences_when_a_ci_badge_appears_after_a_checkers_output_was_pasted() {
  local fixture badges
  fixture=$(pasted_lint_body)

  badges="$work_dir/badges.txt"
  printf 'lint success\n' > "$badges"
  run_script --ci-badges "$badges" "$fixture"
  assert_eq "should fail a finished lint badge whose pasted output is still in Evidences (exit code)" "3" "$VERDICT_EXIT"
  assert_eq "should name the checker whose output must be dropped (breakdown)" "1" "$(printf '%s\n' "$VERDICT_OUT" | grep -c 'PASTED OUTPUT KEPT AFTER CI BADGE - drop the lint output')"
}

it_should_treat_a_failure_badge_as_finished_too_when_a_ci_badge_appears_after_a_checkers_output_was_pasted() {
  local fixture badges
  fixture=$(pasted_lint_body)

  badges="$work_dir/badges.txt"
  printf 'lint failure\n' > "$badges"
  run_script --ci-badges "$badges" "$fixture"
  assert_eq "should treat a failure badge as finished too (exit code)" "3" "$VERDICT_EXIT"
}

it_should_keep_the_pasted_output_when_the_badge_ended_without_a_verdict_when_a_ci_badge_appears_after_a_checkers_output_was_pasted() {
  local fixture badges
  fixture=$(pasted_lint_body)

  badges="$work_dir/badges.txt"
  local conclusion
  for conclusion in skipped cancelled timed_out neutral; do
    printf 'lint %s\n' "$conclusion" > "$badges"
    run_script --ci-badges "$badges" "$fixture"
    assert_eq "should keep the pasted output when the badge ended $conclusion (exit code)" "0" "$VERDICT_EXIT"
  done
}

it_should_pass_once_the_refresh_dropped_the_output_the_badge_replaces_when_a_ci_badge_appears_after_a_checkers_output_was_pasted() {
  local fixture badges
  badges="$work_dir/badges.txt"
  printf 'lint success\n' > "$badges"
  fixture=$(write_body "dropped-lint-output" "## Evidences

12 tests added, covering 5 acceptance criteria.")
  run_script --ci-badges "$badges" "$fixture"
  assert_eq "should pass once the refresh dropped the output the badge replaces (exit code)" "0" "$VERDICT_EXIT"
}

it_should_keep_another_checkers_pasted_output_when_only_a_different_badge_finished_when_a_ci_badge_appears_after_a_checkers_output_was_pasted() {
  local fixture badges
  badges="$work_dir/badges.txt"
  printf 'build success\n' > "$badges"
  fixture=$(write_body "other-checker-kept" "## Evidences

12 tests added, covering 5 acceptance criteria.

$(lint_output_block)")
  run_script --ci-badges "$badges" "$fixture"
  assert_eq "should keep another checker's pasted output when only a different badge finished (exit code)" "0" "$VERDICT_EXIT"
}

it_should_fail_a_finished_badge_whose_checker_name_holds_a_space_when_its_output_is_still_pasted_when_a_ci_badge_appears_after_a_checkers_output_was_pasted() {
  local fixture badges
  badges="$work_dir/badges.txt"
  printf 'Unit tests success\n' > "$badges"
  fixture=$(write_body "pasted-multi-word-output" "## Evidences

12 tests added, covering 5 acceptance criteria.

<details>
<summary>Unit tests output</summary>

\`\`\`text
12 passed
\`\`\`

</details>")
  run_script --ci-badges "$badges" "$fixture"
  assert_eq "should fail a finished badge whose checker name holds a space when its output is still pasted (exit code)" "3" "$VERDICT_EXIT"
}


it_should_replace_checker_output_only_at_the_execution_commit() {
  local fixture badges source_sha later_sha
  source_sha=1111111111111111111111111111111111111111
  later_sha=2222222222222222222222222222222222222222
  fixture=$(write_body "pasted-lint-at-commit" "## Evidências

<details>
<summary>lint output</summary>

Commit: \`$source_sha\` · Nível 4

</details>")
  badges="$work_dir/badges.txt"
  printf 'lint success %s\n' "$source_sha" > "$badges"
  run_script --ci-badges "$badges" "$fixture"
  assert_eq "should replace output with a completed badge at the same commit" "3" "$VERDICT_EXIT"

  printf 'lint success %s\n' "$later_sha" > "$badges"
  run_script --ci-badges "$badges" "$fixture"
  assert_eq "should keep output from an older commit" "0" "$VERDICT_EXIT"
}

it_should_replace_checker_output_only_at_the_execution_commit
it_should_pass_a_scenario_whose_block_pastes_a_fenced_response_body
it_should_pass_a_scenario_whose_only_artifact_is_a_screenshot
it_should_pass_a_fully_automated_body_with_no_scenario_anchors
it_should_fail_a_scenario_whose_only_fence_is_a_mermaid_diagram
it_should_fail_a_scenario_that_narrates_findings_in_prose_bullets_only
it_should_fail_a_scenario_link_that_points_at_no_anchor
it_should_warn_when_a_scenario_carries_an_artifact_but_no_date
it_should_exit_1_when_the_file_does_not_exist
it_should_exit_1_when_called_with_no_argument
it_should_exit_1_when_risk_is_given_with_no_tier
it_should_exit_1_when_evidence_file_is_given_with_no_path
it_should_exit_1_when_flow_order_is_given_with_no_flow_list
it_should_exit_1_when_ci_badges_is_given_with_no_path
it_should_exit_1_when_the_evidence_file_does_not_exist
it_should_exit_1_when_the_ci_badges_file_does_not_exist
it_should_exit_1_when_the_risk_tier_is_not_low_medium_or_high
it_should_pass_a_collapsed_risk_block_whose_summary_shows_the_stored_tier_when_create_pr_writes_a_pr_description
it_should_accept_the_pt_br_label_of_the_stored_risk_tier_when_create_pr_writes_a_pr_description
it_should_fail_when_the_description_has_no_risk_section_when_create_pr_writes_a_pr_description
it_should_fail_when_the_risk_section_starts_expanded_when_create_pr_writes_a_pr_description
it_should_fail_when_the_risk_section_shows_a_tier_other_than_the_stored_one_when_create_pr_writes_a_pr_description
it_should_fail_when_the_risk_section_gives_no_reason_when_create_pr_writes_a_pr_description
it_should_pass_when_the_runs_verbatim_output_sits_in_a_collapsed_block_under_evidences_when_create_pr_copies_it_into_the_pr_description
it_should_fail_when_the_runs_output_sits_in_an_expanded_block_when_create_pr_copies_it_into_the_pr_description
it_should_fail_when_the_block_paraphrases_the_run_instead_of_pasting_its_output_when_create_pr_copies_it_into_the_pr_description
it_should_fail_when_the_run_sits_outside_the_evidences_section_when_create_pr_copies_it_into_the_pr_description
it_should_fail_an_evidence_file_holding_only_a_diagram_with_no_run_to_copy_when_create_pr_copies_it_into_the_pr_description
it_should_fail_an_evidence_block_whose_first_line_matches_only_the_tail_of_a_pasted_line
it_should_fail_a_risk_block_placed_under_context
it_should_fail_a_risk_block_that_is_not_the_first_block_under_evidences
it_should_pass_5_collapsed_scenarios_past_the_old_cap_grouped_riskiest_flow_first_when_create_pr_writes_evidences
it_should_show_the_same_5_scenarios_when_the_pr_rates_low_or_medium_when_create_pr_writes_evidences
it_should_fail_when_the_lower_risk_flows_group_comes_before_the_higher_risk_one_when_create_pr_writes_evidences
it_should_fail_when_a_flows_entries_are_split_by_another_flows_when_create_pr_writes_evidences
it_should_fail_when_the_same_check_is_shown_twice_when_create_pr_writes_evidences
it_should_fail_when_a_group_comes_before_the_automated_coverage_line_when_create_pr_writes_evidences
it_should_fail_a_group_above_the_coverage_line_even_when_a_context_paragraph_sits_above_evidences_when_create_pr_writes_evidences
it_should_fail_a_scenario_whose_flow_is_missing_from_the_flow_order_or_not_named_in_its_summary
it_should_fail_a_finished_lint_badge_whose_pasted_output_is_still_in_evidences_when_a_ci_badge_appears_after_a_checkers_output_was_pasted
it_should_treat_a_failure_badge_as_finished_too_when_a_ci_badge_appears_after_a_checkers_output_was_pasted
it_should_keep_the_pasted_output_when_the_badge_ended_without_a_verdict_when_a_ci_badge_appears_after_a_checkers_output_was_pasted
it_should_pass_once_the_refresh_dropped_the_output_the_badge_replaces_when_a_ci_badge_appears_after_a_checkers_output_was_pasted
it_should_keep_another_checkers_pasted_output_when_only_a_different_badge_finished_when_a_ci_badge_appears_after_a_checkers_output_was_pasted
it_should_fail_a_finished_badge_whose_checker_name_holds_a_space_when_its_output_is_still_pasted_when_a_ci_badge_appears_after_a_checkers_output_was_pasted

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
