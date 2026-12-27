---
name: check-spec-and-plan
description: "Check a spec, a plan, or a paired spec and plan before human review. Run deterministic gates, return independent review criteria, or check coverage at handoff."
---

# Check a spec and plan

Use the document paths and review settings the caller provides. Report what went wrong and which checks failed. Respect the caller's edit authority.

Before any standalone or paired check, run the [public document extractor](../../scripts/extract-public-document.py) on each local document. Save stdout to fresh scratchpad copies with the original filenames. Stop on failure.

Validate, render and review only the public copies. Refresh them after edits. Editors apply fixes to the originals above the private record.

For decision coverage, give the plan reviewer the approved interview briefs as private context. If a brief exists only in the original plan, extract just its [interview record](../../formats/document-sources.md#local-interview-record) into a private scratchpad file such as `interview.txt`. Keep the original intact.

Copy other approved briefs to neutral private scratchpad files too. Give the reviewer only those paths because the original plan path would introduce a second target. Keep private material out of public copies and reports.

Run `~/unix-utils/configs/agents-cli/scripts/check-spec-and-plan.py` with one of the following operations.

- `validate PLAN [SPEC]` runs the automated checks. `validate --spec-only SPEC` checks a spec before a plan exists.
- `coverage PLAN [SPEC]` checks test distribution and, when the caller supplies a spec, acceptance-criterion coverage.
  - Exit 0 means all checks passed. Exit 1 means a mismatch, even if another check failed. Exit 2 means a check could not run and none found a mismatch.

  Both checks report diagnostics.

- `check-ac-coverage PLAN SPEC` checks only the links between acceptance criteria and designed tests.

## Self-review gates

Before asking a human to review a spec or plan, make sure it passes every applicable gate below.

Scripts or renderers decide **deterministic** checks. For **judged** checks, use a reviewer who has not seen the conversation.

Before any `spec-reviewer` or `plan-reviewer` call, [authorize the assigned reviewer](#authorize-a-document-review).

Run the [gate runner](scripts/check-deterministic-gates.py) with `scripts/check-deterministic-gates.py <plan> [<spec>]` first. Repeat after edits.

**Read [`references/self-review-checks.md`](references/self-review-checks.md) when you run these.**

It explains which checks to run, how to assign them, what the qualitative checklist covers, who fixes broken artifacts and what blocks approval.

The caller chooses three review settings *before* writing the plan and saves the answers in `<scratchpad>/sdd_<session_id>.json`.

Read the answers from that file when running checks. Never ask again here.

If the caller leaves all toggles unset, skip the three optional checks. Run every mandatory check on each supplied document and all applicable checks on the pair.

Use the exact field names `traces_to_ac`, `right_sized`, and `qualitative_pass` so the writer and reader agree on the keys.

- The first two control one formal check each, listed in the final two rows below.
- `qualitative_pass` controls only the qualitative checklist. Always run the tools that repair artifacts and every mandatory check.

Deciding before work begins prevents waiving an applicable check just because it failed.

For unresolved items, see the [open question checker](scripts/check-open-questions.py). The [criterion reference checker](scripts/check-ac-references.py) validates citations.

For parsing issues, see the [criterion grammar](scripts/criterion_grammar.py), [plan criteria](scripts/plan_criteria.py), [document helpers](scripts/) and [tests](scripts/tests/).

Run the formal checks in this order.

| Check | Run by | Catches | Toggle? |
|---|---|---|---|
| Every diagram renders | [`check-mermaid-renders.py`](scripts/check-mermaid-renders.py) | a diagram `mmdc` cannot parse | Always on |
| Each document stands alone | [`check-document-links.py`](scripts/check-document-links.py), then a fresh reviewer | local links, unpinned files, inaccessible sources or missing context under the [source rules](../../formats/document-sources.md) | Always on |
| Every template section is written | [`check-sections.py`](scripts/check-sections.py) | a dropped heading, misplaced Glossary or missing leading Mermaid diagram in the design sections or Context Diagram (unless N/A applies) | Always on |
| PR and task entries match the plan format | [`check-plan-entries.py`](scripts/check-plan-entries.py) | missing fields, malformed disclosures, oversized task paragraphs or wrong link targets | Always on for plans |
| Every criterion entry is well formed | [`check-tac-shape.py`](scripts/check-tac-shape.py) | invalid title, block layout or scores, repeated criterion number or more than 64 UTACs in specs or DTACs in plans | Always on |
| Proofs are readable and sufficient | `spec-reviewer` or `plan-reviewer` | missing score legend, unclear artifact or observation, planned score below required, or actual score in a spec or plan | Always on |
| Every section stays within its limits | [`check-section-limits.py`](scripts/check-section-limits.py) | a section over its limits, a Glossary over eight entries, or an invalid Extended Glossary link or section | Always on |
| Each document fits its page limits | [`count-doc-length.py`](../../scripts/count-doc-length.py) | a spec or plan over either [Markdown source limit](../doc-standards/SKILL.md), or a flagged details block | Always on |
| Every criterion has a test | [`check-ac-coverage.py`](scripts/check-ac-coverage.py), then `plan-reviewer` | a plan criterion with no test under Automated tests and no review check under Proofs, or a spec UTAC the plan does not copy verbatim | Always on |
| Every decision has delivery coverage | `plan-reviewer` | missing or superficial [decision-to-criterion coverage](../../formats/plan/references/plan-writing.md#testable-acceptance-criteria) against the interview and spec | Always on |
| Every cited criterion is its task's | [`check-ac-task-consistency.py`](scripts/check-ac-task-consistency.py) | a test whose `// T<n>` task omits its criterion, or a PR coverage list that differs from what its tasks' tests cover | Always on |
| Every test has a task | [`check-test-distribution.py`](scripts/check-test-distribution.py) | a test under Automated tests whose `// T<n>` tag names no task in Task Breakdown | Always on |
| How would this break? | [`check-coverage-checklists.py`](scripts/check-coverage-checklists.py), then `spec-reviewer` for specs or `plan-reviewer` for plans | incomplete checklists or missing ways each criterion could fail in production | Always on |
| Criterion groups and item coverage are valid | [`check-ac-item-coverage.py`](scripts/check-ac-item-coverage.py) on each supplied doc | missing, misplaced or malformed groups, invalid `None`, duplicate inventory IDs, or missing or invalid criterion coverage | Always on |
| PR dependencies form a DAG | `/read-plan-tasks validate-prs` | dependency cycles, references to missing PRs or duplicate PR-N labels in PR Breakdown | Always on |
| Task dependencies form a DAG | `/read-plan-tasks validate-tasks` | dependency cycles, references to missing tasks or duplicate task IDs in Task Breakdown | Always on |
| Task graph fits the PR order | `/read-plan-tasks validate-projection` | a code task in no PR or 2+ PRs, a `[Gate]`/`[Clarify]` task under a PR's `**Tasks**:`, an undefined task id in a PR, or a dependency on a non-ancestor PR's task | Always on |
| Every task file is in the files union | [`check-files-union.py`](scripts/check-files-union.py) | a path from a task's `Files (logical order)` missing from the plan's combined `## Files to Create or Modify` list | Always on |
| Every line traces to a criterion | `plan-reviewer` | implementation details with no supporting criterion or requirement | Toggle |
| Right-sized plan | `plan-reviewer` | unnecessary work or a design more complex than the request requires | Toggle |

Always require the Automated tests tree and every mandatory check. These include "How would this break?" and checking whether each test actually proves its criterion under "Every criterion has a test".

Omit disabled checks and passes. Report which ones you skipped and whether the request or mode disabled them.

## Authorize a document review

Use [shared dispatch](../dispatch-and-verify-agents/SKILL.md) for evidence masking, record updates, independent rulings and decisions. Apply [reviewer standards](../reviewer-standards/SKILL.md) to coverage and blockers.

Pin the ID, scope, specialist, criteria, checks, sources and base independently per document in its [review history](../../formats/review-history.md). Honor explicit one-off reviews with `mode=single`. Use `automatic` for authoring.

Set `scope` to the public copy's absolute path. Retain that path and record through renames, user messages, compaction and restarts. Stop on uncertain identity, history or authority.

Refresh the copy before each assessment. Freeze it through judgment. Set `revision` to the lowercase SHA-256 hex digest of the actual file bytes.

Require `can_review=true` to reserve a new round through shared dispatch. Save the pending record before discovery. Resume that reservation in place even with `can_review=false`.

In both clients, put exactly one standalone line like this in the specialist prompt. Substitute existing absolute files, the original ID and the decision's cumulative integer round.

```text
Review context: {"document":"/work/spec_tax.md","record":"/run/record.json","expected_assignment":"/run/assignment.json","review_id":"tax","round":3}
```

Require unique JSON keys and one absolute target. Match `spec_<slug>.md` to `spec-reviewer` or `plan_<slug>.md` to `plan-reviewer`. Use the exact path throughout. Omit other same-kind filenames and aliases.

The [Claude Code hook](../../hooks/check-review-round-cap.py) checks admission. In Codex, apply the same checks manually before dispatch. Hold dispatch on missing, malformed, ambiguous or mismatched context in either client.

Run the [decision command](../../scripts/review-state.py) on the referenced files. Set shell variables from the validated context. Check the expected assignment independently against the original request.

```sh
revision=$(python3 -I -c 'import hashlib, pathlib, sys; print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())' "$document") || exit 1
python3 -I ~/unix-utils/configs/agents-cli/scripts/review-state.py "$record" --expected-assignment "$expected_assignment" --actual-revision "$revision"
```

Require exit zero and `result=pending`. Match `round` to the decision, `document` to the saved scope and `review_id` to the original ID. Reject an empty round list.

Call the installed [validator](../../lib/review/history.py) under `python3 -I` with the same locked inputs. Here `context` holds the parsed JSON and `revision` holds the measured digest.

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path.home() / "unix-utils/configs/agents-cli/lib"))
from review.history import parse_json, validate_record

record_text = Path(context["record"]).read_text(encoding="utf-8")
assignment_text = Path(context["expected_assignment"]).read_text(encoding="utf-8")
history = validate_record(parse_json(record_text), expected_assignment=parse_json(assignment_text), actual_revision=revision)
_, reviewers = history.rounds[-1].outstanding_results(history.assignment)
```

Require the assigned role in `reviewers` before dispatch. A check or defect may share its name in `pending_work`.

Dispatch only a missing or nonpassing specialist in that pending round. Bundle mandatory and enabled checks in one call per document so each reservation covers the full assignment. An explicit single review gets one call.

For follow-ups, save `diff -u -L previous -L current "$previous_reviewed_copy" "$current_public_copy"` output as `changes.diff` in a private scratchpad directory per document and round. Exit 1 means the copies differ. Stop on errors.

Give the reviewer the diff path alongside the full current document and the same sources. Keep earlier paths and raw evidence out of the prompt so only the assigned target appears.

Reuse a delivered pass. Resume a lost response in place. Route new assessments after confirmed failure through the next authorized round.

### Apply the decision

Finish the assigned checks, independent confirmation and outstanding sign-off on cumulative evidence in the reserved round. Record each result against its measured revision. Remeasure before accepting results. Stop on changed bytes. Hold approval on missing, stale or disputed evidence.

On failure, batch independently confirmed repairs only when the saved action authorizes them and another assessment is available. Recheck even an unchanged revision in the next round.

Follow shared dispatch for challenges, recovery and stops. Honor permission, safety, policy and deadline stops.

Report outstanding work on a stop. Require `pass` for the current public bytes with all required approvals and checks before handoff.

### Gate failures and drift

- **Gate failures**. Batch ordinary failures for the document editor within the caller's gate allowance. Send render errors to the Mermaid fixer and placement errors to the document editor.
  - Rerun failed checks on unchanged text. Repeat all gates after edits. Stop on unresolved blockers.

- **Resolving spec/plan drift**. Show the user each conflict between the plan and spec before editing either document.
  - Load [`references/resolving-drift.md`](references/resolving-drift.md) as soon as any qualitative or formal check reveals a conflict.

## Flowchart (human-facing)

The steps above define the workflow. Regenerate [`assets/flowchart.md`](assets/flowchart.md) for human readers whenever the workflow changes. Skip loading it during execution.
