# AI harness graph

Follow the arrows from the component doing the work. Each label explains why it uses the component at the other end.

1. [How skills compose](#how-skills-compose)
2. [How skills and agents work together](#how-skills-and-agents-work-together)
3. [How hooks enforce the harness](#how-hooks-enforce-the-harness)

## How skills compose

Skills can call another skill, use its rules, consume its output, or update it with approved feedback. Standalone nodes identify skills without a documented dependency.

### Skill workflow overview

```mermaid
flowchart TB
    planning["Planning and implementation"] -->|"Send the completed batch for review"| review["Pull request review"]
    planning -->|"Draft and verify the PR body"| publishing["Publishing and artifacts"]
    planning -->|"Track approved work until completion"| session["Session continuity and usage"]
    review -->|"Stage findings for the human to assess"| feedback["Review feedback and follow-up"]
    feedback -->|"Preserve finding outcomes for the learning batch"| maintenance["Harness maintenance"]
    maintenance -->|"Apply authoring and rendering rules"| publishing
    session -->|"Refresh review evidence for usage reporting"| feedback
    synced["Locally synced skills"]
```

Glossary

- **PR** means pull request. A pending PR review holds draft findings until its author submits it.

- **Scout** means a discovery recorded in the session tasklist.

- **Verdict** means a review report whose findings can be selected for fixes.

### Planning and implementation

The planning and execution entrypoints define the handoffs and capability calls. [Plan authoring](skills/to-plan/SKILL.md), [spec authoring](skills/to-spec/SKILL.md), [implementation](skills/implement/SKILL.md).

#### Discovery hands decisions to spec and plan authoring

```mermaid
flowchart TB
    skill_brainstorm_why["brainstorm-why"]
    skill_interview_for_decisions["interview-for-decisions"]
    skill_brainstorm_how["brainstorm-how"]
    skill_evidence_standards["evidence-standards"]
    skill_to_spec["to-spec"]
    skill_spec_driven_development["spec-driven-development"]
    skill_to_plan["to-plan"]
    skill_sdd_to_linear["sdd-to-linear"]
    skill_read_plan_tasks["read-plan-tasks"]
    skill_brainstorm_why -->|"Interview for the problem and acceptance criteria"| skill_interview_for_decisions
    skill_brainstorm_how -->|"Interview for solution trade-offs"| skill_interview_for_decisions
    skill_brainstorm_why -->|"Make acceptance criteria verifiable"| skill_evidence_standards
    skill_brainstorm_how -->|"Define a check for each proposed outcome"| skill_evidence_standards
    skill_to_spec -->|"Self-review the draft specification"| skill_spec_driven_development
    skill_to_plan -->|"Self-review the draft implementation plan"| skill_spec_driven_development
    skill_to_spec -->|"Define proof for each acceptance criterion"| skill_evidence_standards
    skill_to_plan -->|"Carry proof into planned checks"| skill_evidence_standards
    skill_sdd_to_linear -->|"Validate dependencies and PR groupings before export"| skill_read_plan_tasks
    skill_brainstorm_why -->|"Hand the agreed problem brief to spec drafting when selected"| skill_to_spec
    skill_brainstorm_how -->|"Hand the agreed design decisions to plan drafting when selected"| skill_to_plan
```

#### Implementation reads task dependencies and coordinates delivery

```mermaid
flowchart TB
    skill_implement["implement"]
    skill_session_work["session-work"]
    skill_read_plan_tasks["read-plan-tasks"]
    skill_evidence_standards["evidence-standards"]
    skill_watch_pr["watch-pr"]
    skill_create_pr["create-pr"]
    skill_quality_gate["quality-gate"]
    skill_parallel_worktrees["parallel-worktrees"]
    skill_plan_status_markers["plan-status-markers"]
    skill_commit_standards["commit-standards"]
    skill_measure_code_changes["measure-code-changes"]
    skill_metrics_review["metrics-review"]
    skill_debug_standards["debug-standards"]
    skill_gh_cli_usage["gh-cli-usage"]
    skill_implement -->|"Seed and track plan tasks in execution order"| skill_session_work
    skill_implement -->|"Verify task and PR graphs and route planned tests"| skill_read_plan_tasks
    skill_implement -->|"Collect proof for the delivery report"| skill_evidence_standards
    skill_implement -->|"Monitor the last pushed PR after the batch"| skill_watch_pr
    skill_implement -->|"Resolve the ticket and reuse the PR body contract"| skill_create_pr
    skill_implement -->|"Run the batch-end review"| skill_quality_gate
    skill_implement -->|"Run independent eligible tasks in isolation"| skill_parallel_worktrees
    skill_implement -->|"Write task and PR progress in the plan"| skill_plan_status_markers
    skill_implement -->|"Commit and push using the shared Git rules"| skill_commit_standards
    skill_implement -->|"Prepare the local metrics tools for coder tasks"| skill_measure_code_changes
    skill_implement -->|"Give the review leg any claimed exceptions"| skill_metrics_review
    skill_implement -->|"Diagnose failed work before retrying"| skill_debug_standards
    skill_implement -->|"Update an existing PR body and verify the write"| skill_gh_cli_usage
```

#### Design guides explain contracts and required proof

```mermaid
flowchart TB
    skill_design_docs["design-docs"]
    skill_spec_driven_development["spec-driven-development"]
    skill_glossary_standards["glossary-standards"]
    skill_task_breakdown["task-breakdown"]
    skill_mermaid_diagrams["mermaid-diagrams"]
    skill_test_driven_development["test-driven-development"]
    skill_evidence_standards["evidence-standards"]
    skill_plan_status_markers["plan-status-markers"]
    skill_tech_doc_review["tech-doc-review"]
    skill_doc_standards["doc-standards"]
    skill_test_standards["test-standards"]
    skill_correctness_review["correctness-review"]
    skill_check_doc_format["check-doc-format"]
    skill_session_work["session-work"]
    skill_design_docs -->|"Use the spec and plan authoring contracts"| skill_spec_driven_development
    skill_design_docs -->|"Define the terms needed to read the design"| skill_glossary_standards
    skill_spec_driven_development -->|"Prioritize tasks before plan authoring"| skill_task_breakdown
    skill_spec_driven_development -->|"Show design boundaries and flows under shared diagram rules"| skill_mermaid_diagrams
    skill_spec_driven_development -->|"Define the terms needed to read planning diagrams"| skill_glossary_standards
    skill_spec_driven_development -->|"Use the test-first procedure for implementation"| skill_test_driven_development
    skill_spec_driven_development -->|"Trace checks to scope and acceptance criteria"| skill_evidence_standards
    skill_spec_driven_development -->|"Use shared living-plan status markers"| skill_plan_status_markers
    skill_tech_doc_review -->|"Define technical terms in the executive summary"| skill_glossary_standards
    skill_design_docs -->|"Validate design diagrams before sharing"| skill_mermaid_diagrams
    skill_spec_driven_development -->|"Use ownership and detail-level rules for the draft"| skill_design_docs
    skill_spec_driven_development -->|"Apply prose rules while authoring and reviewing"| skill_doc_standards
    skill_spec_driven_development -->|"Keep planned test titles in domain language"| skill_test_standards
    skill_spec_driven_development -->|"Select reliability checks for changes to state and retries"| skill_correctness_review
    skill_spec_driven_development -->|"Check prose shape and line lengths before handoff"| skill_check_doc_format
    skill_spec_driven_development -->|"Route prose work outside the test-first lane"| skill_session_work
    skill_evidence_standards -->|"Define executable proof at the caller boundary"| skill_test_standards
```

### Pull request review

The PR adapter pins the comparison before the quality gate assigns its review legs. [PR review](skills/pr-review/SKILL.md), [quality gate preparation](skills/quality-gate/references/prepare-and-dispatch.md).

#### PR review prepares intent and stages the checked findings

```mermaid
flowchart TB
    skill_pr_review["pr-review"]
    skill_collect_review_intent["collect-review-intent"]
    skill_rate_change_risk["rate-change-risk"]
    skill_code_review_guide["code-review-guide"]
    skill_quality_gate["quality-gate"]
    skill_edit_pending_pr_review["edit-pending-pr-review"]
    skill_proof_review["proof-review"]
    skill_format_pr_evidence["format-pr-evidence"]
    skill_glossary_standards["glossary-standards"]
    skill_create_pr["create-pr"]
    skill_pr_review -->|"Fetch the PR, parent and ticket intent"| skill_collect_review_intent
    skill_pr_review -->|"Rate the pinned diff before choosing proof and reading depth"| skill_rate_change_risk
    skill_pr_review -->|"Render the guide from the pinned evidence"| skill_code_review_guide
    skill_pr_review -->|"Review the pinned range in report-only mode"| skill_quality_gate
    skill_pr_review -->|"Stage findings and verify the pending review"| skill_edit_pending_pr_review
    skill_pr_review -->|"Fill eligible evidence gaps locally"| skill_proof_review
    skill_code_review_guide -->|"Render the evidence section consistently"| skill_format_pr_evidence
    skill_code_review_guide -->|"Fetch intent when running standalone"| skill_collect_review_intent
    skill_code_review_guide -->|"Explain acronyms the reader needs"| skill_glossary_standards
    skill_code_review_guide -->|"Set the size of the reading list"| skill_rate_change_risk
    skill_code_review_guide -->|"Use the proof sources already resolved for the authored PR"| skill_create_pr
    skill_code_review_guide -->|"Reuse the PR lock for a standalone publication"| skill_pr_review
```

#### Quality gate shares one evidence bundle across review legs

```mermaid
flowchart TB
    skill_quality_gate["quality-gate"]
    skill_prepare_review_context["prepare-review-context"]
    skill_collect_review_intent["collect-review-intent"]
    skill_rate_change_risk["rate-change-risk"]
    skill_proof_review["proof-review"]
    skill_pr_review["pr-review"]
    skill_measure_code_changes["measure-code-changes"]
    skill_scout_review["scout-review"]
    skill_check_doc_format["check-doc-format"]
    skill_prepare_review_verdict["prepare-review-verdict"]
    skill_session_work["session-work"]
    skill_parse_ai_markers["parse-ai-markers"]
    skill_address_verdicts["address-verdicts"]
    skill_gh_cli_usage["gh-cli-usage"]
    skill_quality_gate -->|"Pin the range, diff and shared inputs"| skill_prepare_review_context
    skill_quality_gate -->|"Fetch PR and ticket text when absent"| skill_collect_review_intent
    skill_quality_gate -->|"Select proof depth and run count from the pinned diff"| skill_rate_change_risk
    skill_quality_gate -->|"Collect baseline and final receipts once"| skill_proof_review
    skill_quality_gate -->|"Reuse PR checkpoint and local fallback rules"| skill_pr_review
    skill_quality_gate -->|"Share source and coupling measurements"| skill_measure_code_changes
    skill_quality_gate -->|"Snapshot and settle pending Scout discoveries"| skill_scout_review
    skill_quality_gate -->|"Check the merged findings for formatting violations"| skill_check_doc_format
    skill_quality_gate -->|"Confirm supported findings and validate the merged format"| skill_prepare_review_verdict
    skill_quality_gate -->|"Assign severity and record newly discovered Scouts"| skill_session_work
    skill_quality_gate -->|"Write actionable marks using the shared grammar"| skill_parse_ai_markers
    skill_quality_gate -->|"Apply the marked findings and required planned tests"| skill_address_verdicts
    skill_quality_gate -->|"Refresh the PR body through the verified REST write"| skill_gh_cli_usage
```

#### Quality gate routes findings to independent review legs

```mermaid
flowchart TB
    skill_quality_gate["quality-gate"]
    skill_correctness_review["correctness-review"]
    skill_testing_review["testing-review"]
    skill_security_review["security-review"]
    skill_docs_and_logging_review["docs-and-logging-review"]
    skill_refactor_check["refactor-check"]
    skill_metrics_review["metrics-review"]
    skill_agents_md_review["agents-md-review"]
    skill_compare_plan_and_tests["compare-plan-and-tests"]
    skill_record_finding_outcome["record-finding-outcome"]
    skill_code_standards["code-standards"]
    skill_test_standards["test-standards"]
    skill_review_comment_fixes["review-comment-fixes"]
    skill_quality_gate -->|"Check logic against the pinned behavior and intent"| skill_correctness_review
    skill_quality_gate -->|"Find coverage and assertion gaps"| skill_testing_review
    skill_quality_gate -->|"Check changed trust boundaries"| skill_security_review
    skill_quality_gate -->|"Check docs and logs against behavior"| skill_docs_and_logging_review
    skill_quality_gate -->|"Find behavior-preserving simplifications"| skill_refactor_check
    skill_quality_gate -->|"Review metrics and proposed exceptions"| skill_metrics_review
    skill_quality_gate -->|"Check repository instruction changes and compliance"| skill_agents_md_review
    skill_quality_gate -->|"Find missing and unplanned tests for a resolved plan"| skill_compare_plan_and_tests
    skill_quality_gate -->|"Save learning from applied findings"| skill_record_finding_outcome
    skill_quality_gate -->|"Judge proposed code fixes against the applicable standards"| skill_code_standards
    skill_quality_gate -->|"Judge proposed test fixes against the applicable standards"| skill_test_standards
    skill_quality_gate -->|"Use the common report-only reviewer boundary"| skill_review_comment_fixes
```

#### Review legs reuse pinned context and the verdict contract

```mermaid
flowchart TB
    skill_correctness_review["correctness-review"]
    skill_prepare_review_context["prepare-review-context"]
    skill_testing_review["testing-review"]
    skill_security_review["security-review"]
    skill_docs_and_logging_review["docs-and-logging-review"]
    skill_compare_plan_and_tests["compare-plan-and-tests"]
    skill_read_plan_tasks["read-plan-tasks"]
    skill_scout_review["scout-review"]
    skill_agents_md_review["agents-md-review"]
    skill_prepare_review_verdict["prepare-review-verdict"]
    skill_agents_md_standards["agents-md-standards"]
    skill_session_work["session-work"]
    skill_code_standards["code-standards"]
    skill_test_standards["test-standards"]
    skill_doc_standards["doc-standards"]
    skill_correctness_review -->|"Review the same pinned diff and evidence"| skill_prepare_review_context
    skill_correctness_review -->|"Apply the relevant code rules to logic findings"| skill_code_standards
    skill_security_review -->|"Apply code rules for changed trust boundaries"| skill_code_standards
    skill_testing_review -->|"Apply code rules to test source"| skill_code_standards
    skill_testing_review -->|"Judge behavioral coverage and assertions"| skill_test_standards
    skill_docs_and_logging_review -->|"Check diagnostics against the implementation"| skill_code_standards
    skill_docs_and_logging_review -->|"Apply rules for meaningful logs and comments"| skill_doc_standards
    skill_testing_review -->|"Review the tests in the pinned comparison"| skill_prepare_review_context
    skill_security_review -->|"Review the trust boundaries in the pinned comparison"| skill_prepare_review_context
    skill_docs_and_logging_review -->|"Review docs and logs against the pinned code"| skill_prepare_review_context
    skill_compare_plan_and_tests -->|"Pin the diff when called standalone"| skill_prepare_review_context
    skill_compare_plan_and_tests -->|"Read test declarations for the selected tasks"| skill_read_plan_tasks
    skill_scout_review -->|"Review pending discoveries against the pinned diff"| skill_prepare_review_context
    skill_agents_md_review -->|"Pin the reviewed diff and instruction inputs"| skill_prepare_review_context
    skill_agents_md_review -->|"Write findings in the common verdict format"| skill_prepare_review_verdict
    skill_agents_md_review -->|"Audit changed instructions against the authoring rubric"| skill_agents_md_standards
    skill_compare_plan_and_tests -->|"Use a fresh reviewer to avoid self-review bias"| skill_session_work
    skill_scout_review -->|"Find the live tasklist when reviewing standalone"| skill_session_work
    skill_scout_review -->|"Write findings in the common verdict format"| skill_prepare_review_verdict
```

#### Proof and metrics review share measurements and verdict preparation

```mermaid
flowchart TB
    skill_refactor_check["refactor-check"]
    skill_prepare_review_context["prepare-review-context"]
    skill_prepare_review_verdict["prepare-review-verdict"]
    skill_measure_code_changes["measure-code-changes"]
    skill_metrics_review["metrics-review"]
    skill_proof_review["proof-review"]
    skill_rate_change_risk["rate-change-risk"]
    skill_evidence_standards["evidence-standards"]
    skill_check_doc_format["check-doc-format"]
    skill_glossary_standards["glossary-standards"]
    skill_doc_standards["doc-standards"]
    skill_refactor_check -->|"Explain simplifications against a pinned diff"| skill_prepare_review_context
    skill_refactor_check -->|"Write the supported simplifications as a verdict"| skill_prepare_review_verdict
    skill_refactor_check -->|"Use measurements to target complex code"| skill_measure_code_changes
    skill_metrics_review -->|"Share metrics receipts, or collect them standalone"| skill_measure_code_changes
    skill_metrics_review -->|"Record supported findings in the common format"| skill_prepare_review_verdict
    skill_proof_review -->|"Bind evidence to the compared commit"| skill_prepare_review_context
    skill_proof_review -->|"Set the proof requirements from the risk tier"| skill_rate_change_risk
    skill_proof_review -->|"Judge the claimed proof against the shared rules"| skill_evidence_standards
    skill_prepare_review_context -->|"Prepare comment format results once for reviewers"| skill_check_doc_format
    skill_prepare_review_context -->|"Share pinned inputs for verdict preparation"| skill_prepare_review_verdict
    skill_prepare_review_verdict -->|"Define terms needed to read the findings"| skill_glossary_standards
    skill_prepare_review_verdict -->|"Write concise, usable findings"| skill_doc_standards
```

#### Context and proof use the PR review fallback for missing evidence

```mermaid
flowchart TB
    skill_prepare_review_context["prepare-review-context"]
    skill_proof_review["proof-review"]
    skill_pr_review["pr-review"]
    skill_prepare_review_verdict["prepare-review-verdict"]
    skill_docs_and_logging_review["docs-and-logging-review"]
    skill_quality_gate["quality-gate"]
    skill_measure_code_changes["measure-code-changes"]
    skill_metrics_review["metrics-review"]
    skill_address_verdicts["address-verdicts"]
    skill_refactor_check["refactor-check"]
    skill_prepare_review_context -->|"Collect baselines before dispatching review legs"| skill_proof_review
    skill_prepare_review_context -->|"Limit local PR checks to the fallback route"| skill_pr_review
    skill_prepare_review_verdict -->|"Use the comment keep rules to identify reportable defects"| skill_docs_and_logging_review
    skill_proof_review -->|"Use its resource and concurrency limits on shared checks"| skill_quality_gate
    skill_proof_review -->|"Pass remaining proof gaps to targeted local checks"| skill_pr_review
    skill_measure_code_changes -->|"Leave repository validation to the shared proof run"| skill_proof_review
    skill_metrics_review -->|"Apply selected findings through the shared verdict route"| skill_address_verdicts
    skill_refactor_check -->|"Apply selected simplifications through the shared verdict route"| skill_address_verdicts
```

### Review feedback and follow-up

The comment workflows record human feedback before changing a draft or settling a selected finding. [AI comments](skills/address-ai-comments/SKILL.md), [posted PR comments](skills/address-pr-comments/SKILL.md), [finding outcomes](skills/record-finding-outcome/SKILL.md).

#### Review markers feed local edits, draft changes and durable learning

```mermaid
flowchart TB
    skill_address_ai_comments["address-ai-comments"]
    skill_parse_ai_markers["parse-ai-markers"]
    skill_edit_pending_pr_review["edit-pending-pr-review"]
    skill_record_finding_outcome["record-finding-outcome"]
    skill_review_comment_fixes["review-comment-fixes"]
    skill_address_pr_comments["address-pr-comments"]
    skill_select_review_threads["select-review-threads"]
    skill_prepare_review_context["prepare-review-context"]
    skill_address_verdicts["address-verdicts"]
    skill_gh_cli_usage["gh-cli-usage"]
    skill_commit_standards["commit-standards"]
    skill_plan_status_markers["plan-status-markers"]
    skill_session_work["session-work"]
    skill_prepare_review_verdict["prepare-review-verdict"]
    skill_address_ai_comments -->|"Read notes, questions and instructions"| skill_parse_ai_markers
    skill_address_ai_comments -->|"Read or edit only the pending review"| skill_edit_pending_pr_review
    skill_address_ai_comments -->|"Save human feedback before editing the draft"| skill_record_finding_outcome
    skill_address_ai_comments -->|"Verify changes made in response to comments"| skill_review_comment_fixes
    skill_address_pr_comments -->|"Select eligible threads with their full history"| skill_select_review_threads
    skill_address_pr_comments -->|"Pin the comparison before judging findings"| skill_prepare_review_context
    skill_address_pr_comments -->|"Read the marks that choose the fixes"| skill_parse_ai_markers
    skill_address_pr_comments -->|"Save findings and their outcomes for learning"| skill_record_finding_outcome
    skill_address_pr_comments -->|"Apply the selected fixes"| skill_address_verdicts
    skill_address_pr_comments -->|"Optionally review the commit range after pushing fixes"| skill_review_comment_fixes
    skill_address_pr_comments -->|"Use the verified GitHub thread operations"| skill_gh_cli_usage
    skill_address_pr_comments -->|"Commit and push the fixes using the shared rules"| skill_commit_standards
    skill_address_verdicts -->|"Select marked findings using the shared grammar"| skill_parse_ai_markers
    skill_address_verdicts -->|"Save applied and skipped outcomes for learning"| skill_record_finding_outcome
    skill_address_verdicts -->|"Mark finding progress using the shared Done convention"| skill_plan_status_markers
    skill_address_verdicts -->|"Track verdict work and discoveries"| skill_session_work
    skill_address_verdicts -->|"Commit each applied fix using the shared rules"| skill_commit_standards
    skill_edit_pending_pr_review -->|"Validate the finding structure before staging"| skill_prepare_review_verdict
```

#### Post-fix reviewers check behavior, tests and refactoring

```mermaid
flowchart TB
    skill_review_comment_fixes["review-comment-fixes"]
    skill_prepare_review_context["prepare-review-context"]
    skill_correctness_review["correctness-review"]
    skill_testing_review["testing-review"]
    skill_refactor_check["refactor-check"]
    skill_compare_plan_and_tests["compare-plan-and-tests"]
    skill_watch_pr["watch-pr"]
    skill_select_review_threads["select-review-threads"]
    skill_address_pr_comments["address-pr-comments"]
    skill_commit_standards["commit-standards"]
    skill_address_verdicts["address-verdicts"]
    skill_implement["implement"]
    skill_pr_review["pr-review"]
    skill_review_comment_fixes -->|"Pin the comparison that contains the fixes"| skill_prepare_review_context
    skill_review_comment_fixes -->|"Check behavior after the fixes"| skill_correctness_review
    skill_review_comment_fixes -->|"Check the tests added or changed by the fixes"| skill_testing_review
    skill_review_comment_fixes -->|"Find simpler implementations after the fixes"| skill_refactor_check
    skill_review_comment_fixes -->|"Confirm that required planned tests were added"| skill_compare_plan_and_tests
    skill_watch_pr -->|"Identify eligible threads while polling a PR"| skill_select_review_threads
    skill_watch_pr -->|"Hand off eligible threads for auto-solve"| skill_address_pr_comments
    skill_watch_pr -->|"Push check fixes with the prescribed Git route"| skill_commit_standards
    skill_review_comment_fixes -->|"Apply only the findings the user selects"| skill_address_verdicts
    skill_address_pr_comments -->|"Resume monitoring after the last push when requested"| skill_watch_pr
    skill_watch_pr -->|"Pass the verified deployment run to the after-deploy workflow"| skill_implement
    skill_select_review_threads -->|"Recognize the staged review signature"| skill_pr_review
```

#### Outcome records preserve developer intent for later learning

```mermaid
flowchart TB
    skill_record_finding_outcome["record-finding-outcome"]
    skill_parse_ai_markers["parse-ai-markers"]
    skill_improve_from_user["improve-from-user"]
    skill_capture_review_results["capture-review-results"]
    skill_address_verdicts["address-verdicts"]
    skill_proof_review["proof-review"]
    skill_prepare_review_verdict["prepare-review-verdict"]
    skill_record_finding_outcome -->|"Interpret the developer mark consistently"| skill_parse_ai_markers
    skill_improve_from_user -->|"Refresh evidence before reading the batch learning window"| skill_capture_review_results
    skill_address_verdicts -->|"Collect validation receipts against the applied fix"| skill_proof_review
    skill_improve_from_user -->|"Send reviewer-missed defects to the verdict authoring rules"| skill_prepare_review_verdict
    skill_improve_from_user -->|"Route approved code patterns to coding standards"| codeRules["code-standards"]
    skill_improve_from_user -->|"Route approved testing strategies to test standards"| testRules["test-standards"]
    skill_improve_from_user -->|"Route approved spec and plan workflow lessons to the shared procedure"| sddRules["spec-driven-development"]
```

### Publishing and artifacts

The composing skill and the artifact router choose the format and verify the result. [PR creation](skills/create-pr/SKILL.md), [artifact routing](skills/render-reader-artifact/SKILL.md).

#### PR publishing shares proof, risk and GitHub operations

```mermaid
flowchart TB
    skill_create_pr["create-pr"]
    skill_format_pr_evidence["format-pr-evidence"]
    skill_gh_cli_usage["gh-cli-usage"]
    skill_rate_change_risk["rate-change-risk"]
    skill_read_plan_tasks["read-plan-tasks"]
    skill_evidence_standards["evidence-standards"]
    skill_commit_standards["commit-standards"]
    skill_quality_gate["quality-gate"]
    skill_prepare_review_verdict["prepare-review-verdict"]
    skill_create_pr -->|"Use the shared PR evidence section"| skill_format_pr_evidence
    skill_create_pr -->|"Update the body through the verified GitHub route"| skill_gh_cli_usage
    skill_create_pr -->|"Size the reading and proof sections from the diff"| skill_rate_change_risk
    skill_create_pr -->|"Read the plan scope relevant to the PR"| skill_read_plan_tasks
    skill_create_pr -->|"Show evidence that establishes the change worked"| skill_evidence_standards
    skill_create_pr -->|"Apply the shared Git conventions before publishing"| skill_commit_standards
    skill_format_pr_evidence -->|"Use the shared proof content and success rules"| skill_evidence_standards
    skill_format_pr_evidence -->|"Render the supplied rating with the evidence"| skill_rate_change_risk
    skill_create_pr -->|"Render the verified review stamp"| skill_quality_gate
    skill_format_pr_evidence -->|"Read the Human attention findings for the file guide"| skill_prepare_review_verdict
```

#### Document and diagram tooling shares presentation rules

```mermaid
flowchart TB
    skill_render_reader_artifact["render-reader-artifact"]
    skill_markdown_to_google_docs["markdown-to-google-docs"]
    skill_check_doc_format["check-doc-format"]
    skill_doc_standards["doc-standards"]
    skill_mermaid_diagrams["mermaid-diagrams"]
    skill_glossary_standards["glossary-standards"]
    skill_docs_and_logging_review["docs-and-logging-review"]
    skill_design_docs["design-docs"]
    skill_render_reader_artifact -->|"Publish Markdown when the chosen format is Google Docs"| skill_markdown_to_google_docs
    skill_render_reader_artifact -->|"Check the density of converted HTML"| skill_check_doc_format
    skill_render_reader_artifact -->|"Apply authoring constraints to the output"| skill_doc_standards
    skill_render_reader_artifact -->|"Split dense diagrams into smaller charts"| skill_mermaid_diagrams
    skill_doc_standards -->|"Select and order terms for reader-facing docs"| skill_glossary_standards
    skill_doc_standards -->|"Measure Markdown formatting violations"| skill_check_doc_format
    skill_doc_standards -->|"Check changed comments at batch end"| skill_docs_and_logging_review
    skill_mermaid_diagrams -->|"Define the terms needed to read the charts"| skill_glossary_standards
    skill_doc_standards -->|"Select the template and ownership rules for a full design document"| skill_design_docs
```

### Harness maintenance

The authoring skills share checks for diagrams, instruction budgets and text formatting. [Skill authoring](skills/skill-standards/SKILL.md), [agent authoring](skills/agent-standards/SKILL.md).

#### Authoring standards share instruction, formatting and verification rules

```mermaid
flowchart TB
    skill_agent_standards["agent-standards"]
    skill_skill_standards["skill-standards"]
    skill_session_work["session-work"]
    skill_performance_check_principles_and_skills["performance-check-principles-and-skills"]
    skill_personal_environment["personal-environment"]
    skill_check_doc_format["check-doc-format"]
    skill_consistency_check_principles_and_skills["consistency-check-principles-and-skills"]
    skill_test_driven_development["test-driven-development"]
    skill_code_standards["code-standards"]
    skill_test_standards["test-standards"]
    skill_debug_standards["debug-standards"]
    skill_commit_standards["commit-standards"]
    skill_doc_standards["doc-standards"]
    skill_agents_md_standards["agents-md-standards"]
    skill_personal_format["personal-format"]
    skill_agent_standards -->|"Use the shared description-writing rules"| skill_skill_standards
    skill_agent_standards -->|"Use the shared dispatch contract"| skill_session_work
    skill_skill_standards -->|"Hand dispatch jobs to the shared workflow"| skill_session_work
    skill_skill_standards -->|"Apply the shared budget override contract"| skill_performance_check_principles_and_skills
    skill_skill_standards -->|"Edit the versioned source behind the installed skill"| skill_personal_environment
    skill_performance_check_principles_and_skills -->|"Apply skill budget rules and pressure-test exceptions"| skill_skill_standards
    skill_performance_check_principles_and_skills -->|"Measure document density and hard wrap"| skill_check_doc_format
    skill_consistency_check_principles_and_skills -->|"Audit instruction and skill coherence against shared rules"| skill_skill_standards
    skill_test_driven_development -->|"Apply implementation conventions during GREEN and refactor"| skill_code_standards
    skill_test_driven_development -->|"Use the shared test design and naming rules"| skill_test_standards
    skill_test_driven_development -->|"Diagnose failures that do not prove the intended behavior"| skill_debug_standards
    skill_test_driven_development -->|"Commit the tested change using the shared rules"| skill_commit_standards
    skill_test_driven_development -->|"Apply documentation conventions to changed comments"| skill_doc_standards
```

#### Skill and agent checks use shared authoring and diagram rules

```mermaid
flowchart TB
    skill_skill_standards["skill-standards"]
    skill_glossary_standards["glossary-standards"]
    skill_check_doc_format["check-doc-format"]
    skill_mermaid_diagrams["mermaid-diagrams"]
    skill_performance_check_principles_and_skills["performance-check-principles-and-skills"]
    skill_agent_standards["agent-standards"]
    skill_test_driven_development["test-driven-development"]
    skill_session_work["session-work"]
    skill_skill_standards -->|"Define terms required in skill flowcharts"| skill_glossary_standards
    skill_skill_standards -->|"Measure density in skill prose"| skill_check_doc_format
    skill_skill_standards -->|"Author and validate the skill flowchart"| skill_mermaid_diagrams
    skill_performance_check_principles_and_skills -->|"Apply the canonical agent-authoring contract"| skill_agent_standards
    skill_test_driven_development -->|"Exclude non-code artifacts from the test-first lane"| skill_session_work
```

### Session continuity and usage

Session skills transfer work through the tasklist and measure usage from transcripts. [Session work](skills/session-work/SKILL.md), [reboot](skills/reboot-session/SKILL.md), [usage audit](skills/usage-audit/SKILL.md).

#### The tasklist and session audit preserve handoffs and evidence

```mermaid
flowchart TB
    skill_reboot_session["reboot-session"]
    skill_offload_tasklist["offload-tasklist"]
    skill_import_tasklist["import-tasklist"]
    skill_session_work["session-work"]
    skill_open_in_tmux["open-in-tmux"]
    skill_lateral_session["lateral-session"]
    skill_usage_audit["usage-audit"]
    skill_capture_review_results["capture-review-results"]
    skill_audit_session["audit-session"]
    skill_personal_cli_discovery["personal-cli-discovery"]
    skill_reboot_session -->|"Persist unfinished tasks before restarting"| skill_offload_tasklist
    skill_reboot_session -->|"Restore retained tasks in the new session"| skill_import_tasklist
    skill_reboot_session -->|"Reuse tasklist and scratchpad rules"| skill_session_work
    skill_session_work -->|"Show the full tasklist in a pane on request"| skill_open_in_tmux
    skill_session_work -->|"Route a side item to a new session only when asked"| skill_lateral_session
    skill_import_tasklist -->|"Restore task state into the live tasklist"| skill_session_work
    skill_usage_audit -->|"Capture finished reviews for usage and learning snapshots"| skill_capture_review_results
    skill_audit_session -->|"Read the shared usage and skill-cost measures"| skill_usage_audit
```

#### Independent tools act on their own domain inputs

```mermaid
flowchart TB
    skill_set_issue_priority["set-issue-priority"]
    skill_jira_cli["jira-cli"]
    skill_brag["brag"]
    skill_debug_sync_agreement_flow["debug-sync-agreement-flow"]
    skill_slack_format["slack-format"]
    skill_set_issue_priority -->|"Read and update Jira issues"| skill_jira_cli
    skill_brag -->|"Fetch ticket context for the achievements"| skill_jira_cli
```

### Locally synced skills

These nodes come from Claude's local sync directory. Identical skill entrypoints share a node. The two sync identifiers distinguish differing copies of `google-workspace`, `pptx`, and `xlsx`.

#### Claude sync supplies office document workflows

```mermaid
flowchart TB
    skill_docs["docs"]
    skill_docx["docx"]
    skill_pdf["pdf"]
    skill_pptx__sync_19205fdd["pptx (sync 19205fdd)"]
    skill_pptx__sync_906ecd05["pptx (sync 906ecd05)"]
    skill_xlsx__sync_19205fdd["xlsx (sync 19205fdd)"]
    skill_xlsx__sync_906ecd05["xlsx (sync 906ecd05)"]
    skill_google_workspace__sync_19205fdd["google-workspace (sync 19205fdd)"]
    skill_google_workspace__sync_906ecd05["google-workspace (sync 906ecd05)"]
    skill_docx -->|"Route a general document to the available Claude Docs workflow"| skill_docs
    skill_docs -->|"Use the Word workflow for a requested Word file or tracked changes"| skill_docx
```

#### Claude sync supplies research, browser and session workflows

```mermaid
flowchart TB
    skill_built_in_browser["built-in-browser"]
    skill_chrome_browser["chrome-browser"]
    skill_computer_use["computer-use"]
    skill_deep_research["deep-research"]
    skill_import_memory["import-memory"]
    skill_morning["morning"]
    skill_skill_creator["skill-creator"]
    skill_computer_use -->|"Route website work to Claude in Chrome when selected"| skill_chrome_browser
    skill_computer_use -->|"Route website work to the built-in browser when selected"| skill_built_in_browser
```

## How skills and agents work together

The arrows name the caller and explain what it asks the other component to do. See the [agent definitions](agents/) and [skill definitions](skills/).

### Agent dispatch and skill loads

A skill dispatches an agent to give it a separate task and context. An agent loads a skill to follow its procedure. Claude supplies the two marked frontmatter preloads at startup. The Codex renderer omits the `skills` field. [Codex agent renderer](scripts/render-codex-agents.py)

```mermaid
flowchart TD
    n1["to-spec"]
    n2["Specification agents"]
    n3["to-plan"]
    n4["Planning agents"]
    n5["implement"]
    n6["Implementation agents"]
    n7["Pull request agents"]
    n8["quality-gate"]
    n9["Review agents"]
    n10["audit-session"]
    n11["Audit and research agents"]
    n12["offload-tasklist"]
    n13["Tasklists and formatting agents"]
    n14["Implementation standards"]
    n15["Read-only advice"]
    n16["direct-coder"]
    n1 -->|"Dispatches drafting, editing and review"| n2
    n3 -->|"Dispatches drafting, editing and review"| n4
    n5 -->|"Dispatches edits and suite checks"| n6
    n5 -->|"Delegates end-of-batch composition"| n7
    n8 -->|"Dispatches independent review legs"| n9
    n10 -->|"Delegates transcript analysis"| n11
    n12 -->|"Delegates tasklist cleanup"| n13
    n5 -->|"Coding agents load standards as needed"| n14
    n16 -->|"Can request independent advice"| n15
```

### Specification agents

```mermaid
flowchart TD
    n1["to-spec"]
    n2["spec-writer"]
    n3["spec-editor"]
    n4["spec-reviewer"]
    n5["spec-driven-development"]
    n6["design-docs"]
    n7["glossary-standards"]
    n8["evidence-standards"]
    n9["code-standards"]
    n10["test-standards"]
    n11["check-doc-format"]
    n1 -->|"Dispatches to draft a specification"| n2
    n1 -->|"Dispatches to revise a specification"| n3
    n1 -->|"Dispatches to judge scope and behavior"| n4
    n5 -->|"Dispatches an independent spec gate"| n4
    n2 -->|"Uses the spec template and authoring rules"| n5
    n2 -->|"Consults a worked example when a section is unclear"| n1
    n2 -->|"Loads document scope and ownership rules"| n6
    n2 -->|"Uses shared glossary conventions"| n7
    n2 -->|"Loads proof criteria when specifying verification"| n8
    n2 -->|"Loads rules for named code shapes"| n9
    n2 -->|"Loads rules for acceptance tests"| n10
    n2 -->|"Checks prose density and structure"| n11
    n3 -->|"Reads naming and editing conventions"| n5
    n3 -->|"Loads length and section rules when relevant"| n6
    n3 -->|"Uses shared glossary conventions"| n7
    n3 -->|"Loads criteria when editing verification"| n8
    n3 -->|"Checks the revised spec"| n11
    n4 -->|"Loads rules when judging code shapes"| n9
    n4 -->|"Loads rules when judging proposed tests"| n10
```

### Planning agents

```mermaid
flowchart TD
    n1["to-plan"]
    n2["plan-writer"]
    n3["plan-editor"]
    n4["plan-reviewer"]
    n5["spec-driven-development"]
    n6["code-standards"]
    n7["test-standards"]
    n8["design-docs"]
    n9["glossary-standards"]
    n10["evidence-standards"]
    n11["task-breakdown"]
    n12["check-doc-format"]
    n1 -->|"Dispatches to draft a task plan"| n2
    n1 -->|"Dispatches to apply specific revisions"| n3
    n1 -->|"Dispatches to judge traceability and test coverage"| n4
    n5 -->|"Dispatches an independent plan gate"| n4
    n2 -->|"Uses the plan template and authoring rules"| n5
    n2 -->|"Consults a worked example when a section is unclear"| n1
    n2 -->|"Loads rules for proposed code"| n6
    n2 -->|"Loads rules for proposed tests"| n7
    n2 -->|"Loads document scope and ownership rules"| n8
    n2 -->|"Uses shared glossary conventions"| n9
    n2 -->|"Loads criteria when planning proof"| n10
    n2 -->|"Uses ordered and sized task boundaries"| n11
    n2 -->|"Checks the finished plan"| n12
    n3 -->|"Reads rules when editing a plan without a spec"| n5
    n3 -->|"Loads rules when changing document structure"| n8
    n3 -->|"Uses shared glossary conventions"| n9
    n3 -->|"Loads criteria when editing proof"| n10
    n3 -->|"Checks the revised plan"| n12
    n4 -->|"Loads rules when judging proposed code"| n6
    n4 -->|"Loads rules when judging planned tests"| n7
    n4 -->|"Applies PR slicing requirements when judging the plan"| n5
```

### Implementation agents

The `refactor` agent also names a `refactor` skill. Its corresponding skill entrypoint is absent from the [versioned skills](skills/).

```mermaid
flowchart TD
    n1["implement"]
    n2["tdd-coder"]
    n3["direct-coder"]
    n4["repo-green-runner"]
    n5["address-pr-comments"]
    n6["session-work"]
    n7["address-verdicts"]
    n8["refactor"]
    n9["quality-gate"]
    n10["debug-standards"]
    n11["commit-standards"]
    n1 -->|"Dispatches tasks with behavioral tests"| n2
    n1 -->|"Dispatches prose and nonbehavioral changes"| n3
    n1 -->|"Dispatches baseline and end-of-batch suite checks"| n4
    n5 -->|"Dispatches optional suite verification"| n4
    n6 -->|"Routes testable tasklist changes"| n2
    n6 -->|"Routes documentation and nonbehavioral changes"| n3
    n7 -->|"Dispatches behavior fixes for selected findings"| n2
    n7 -->|"Dispatches selected prose fixes"| n3
    n7 -->|"Dispatches behavior-preserving fixes"| n8
    n9 -->|"Dispatches planned-test and executable harness fixes"| n2
    n9 -->|"Dispatches prose-only harness fixes"| n3
    n4 -->|"Loads failure diagnosis before fixing suite regressions"| n10
    n8 -->|"Loads rules for committing verified refactors"| n11
```

### Implementation standards

```mermaid
flowchart TD
    n1["tdd-coder"]
    n2["test-driven-development"]
    n3["test-standards"]
    n4["code-standards"]
    n5["doc-standards"]
    n6["commit-standards"]
    n7["debug-standards"]
    n8["Explore"]
    n9["direct-coder"]
    n1 -->|"Claude preloads the test-first workflow"| n2
    n1 -->|"Loads before writing the first test"| n3
    n1 -->|"Loads before editing production code"| n4
    n1 -->|"Loads when editing docs or comments"| n5
    n1 -->|"Loads at the commit phase"| n6
    n1 -->|"Loads for an unexpected test failure"| n7
    n1 -->|"Can dispatch read-only searches"| n8
    n9 -->|"Loads before editing prose"| n5
    n9 -->|"Loads before changing executable code"| n4
    n9 -->|"Loads before the first commit"| n6
```

### Pull request agents

```mermaid
flowchart TD
    n1["implement"]
    n2["pr-creator"]
    n3["create-pr"]
    n4["changes-gatherer"]
    n5["pr-writer"]
    n6["pr-finalizer"]
    n7["doc-standards"]
    n8["format-pr-evidence"]
    n9["rate-change-risk"]
    n10["mermaid-fixer"]
    n1 -->|"Dispatches opted-in batch PR composition"| n2
    n3 -->|"Dispatches to summarize the compared revisions"| n4
    n3 -->|"Dispatches to draft the description"| n5
    n3 -->|"Dispatches to fit and validate the template"| n6
    n2 -->|"Loads PR structure and evidence conventions"| n3
    n2 -->|"Dispatches to gather changes for composition"| n4
    n2 -->|"Dispatches to author the description"| n5
    n2 -->|"Dispatches to fit the repository template"| n6
    n4 -->|"Reads the default change digest format"| n3
    n5 -->|"Loads the section order and writing style"| n3
    n5 -->|"Loads prose and density rules"| n7
    n5 -->|"Renders the evidence section"| n8
    n5 -->|"Reads the stored risk tier for proof requirements"| n9
    n5 -->|"Dispatches if a diagram fails to render"| n10
    n6 -->|"Reads the template merge contract"| n3
    n6 -->|"Loads density rules for the final description"| n7
    n6 -->|"Dispatches if the merged diagram fails"| n10
```

### Review agents

```mermaid
flowchart TD
    n1["quality-gate"]
    n2["reviewer"]
    n3["test-reviewer"]
    n4["compare-plan-and-tests"]
    n5["metrics-review"]
    n6["refactor-check"]
    n7["scout-review"]
    n8["address-pr-comments"]
    n9["address-verdicts"]
    n10["prepare-review-context"]
    n11["prepare-review-verdict"]
    n12["measure-code-changes"]
    n13["Explore"]
    n1 -->|"Dispatches independent review and merge judgments"| n2
    n1 -->|"Dispatches a planned-test presence check"| n3
    n4 -->|"Dispatches a focused plan-to-suite comparison"| n3
    n5 -->|"Dispatches to judge branch metrics"| n2
    n6 -->|"Dispatches to judge simplification candidates"| n2
    n7 -->|"Dispatches to judge pending discoveries"| n2
    n8 -->|"Dispatches to judge threads, fixes and replies"| n2
    n9 -->|"Dispatches to verify selected fixes"| n2
    n2 -->|"Uses the supplied pinned comparison"| n10
    n2 -->|"Uses the shared verdict format"| n11
    n12 -->|"Dispatches to identify undocumented measuring tools"| n13
```

#### Standalone review skills dispatch a fresh reviewer

```mermaid
flowchart TD
    n1["correctness-review"]
    n2["testing-review"]
    n3["security-review"]
    n4["docs-and-logging-review"]
    n5["proof-review"]
    n6["reviewer"]
    n1 -->|"Dispatches to judge runtime behavior against intent"| n6
    n2 -->|"Dispatches to judge test coverage and assertions"| n6
    n3 -->|"Dispatches to inspect trust boundaries and authorization"| n6
    n4 -->|"Dispatches to judge accuracy and diagnostic value"| n6
    n5 -->|"Dispatches to judge the prepared proof against risk"| n6
```

Standalone `agents-md-review` checks the pinned comparison and writes its verdict in the invoking session. [Repository instruction review](skills/agents-md-review/SKILL.md)

### Audit and research agents

```mermaid
flowchart TD
    n1["audit-session"]
    n2["session-auditor"]
    n3["general-purpose"]
    n4["deep-research"]
    n5["improve-from-user"]
    n6["tech-doc-review"]
    n7["address-ai-comments"]
    n8["skill-standards"]
    n9["consistency-check-principles-and-skills"]
    n10["consistency-shard-orchestrator"]
    n11["consistency-ensemble-child"]
    n12["performance-check-principles-and-skills"]
    n13["performance-check-auditor"]
    n14["usage-audit"]
    n1 -->|"Dispatches transcript analysis and report assembly"| n2
    n2 -->|"Uses the timeline extractor and report renderer"| n1
    n2 -->|"Obtains a cost snapshot for the audited session"| n14
    n2 -->|"Dispatches four analysis shards then one synthesis shard"| n3
    n4 -->|"Dispatches fact gathering and report synthesis"| n3
    n5 -->|"Dispatches session feedback extraction"| n3
    n6 -->|"Dispatches fresh-context review of the draft"| n3
    n7 -->|"Can dispatch marker discovery and classification"| n3
    n8 -->|"Dispatches isolated skill evaluations"| n3
    n9 -->|"Dispatches one orchestrator per shard"| n10
    n10 -->|"Dispatches three samples for the majority vote"| n11
    n10 -->|"Reads the majority vote procedure"| n9
    n11 -->|"Loads heuristics unless the caller supplies them inline"| n9
    n12 -->|"Dispatches to rank cuts for over-budget instructions"| n13
    n13 -->|"Claude preloads the budget audit"| n12
    n13 -->|"Loads marker rules before proposing cuts"| n8
```

### Tasklists and formatting agents

```mermaid
flowchart TD
    n1["offload-tasklist"]
    n2["tasklist-sweeper"]
    n3["import-tasklist"]
    n4["personal-format"]
    n5["comment-format-fixer"]
    n6["markdown-standards-fixer"]
    n7["doc-standards"]
    n8["code-review-guide"]
    n9["mermaid-fixer"]
    n10["skill-standards"]
    n11["spec-driven-development"]
    n1 -->|"Dispatches to deduplicate and renumber saved work"| n2
    n3 -->|"Dispatches to remove imported entries"| n2
    n4 -->|"Dispatches approved source comment fixes"| n5
    n4 -->|"Dispatches approved Markdown fixes"| n6
    n5 -->|"Reads rules for retained comments"| n7
    n6 -->|"Reads safe prose rewrite rules"| n7
    n7 -->|"Dispatches to verify and retarget rule citations"| n6
    n8 -->|"Dispatches to repair a failed review-guide diagram"| n9
    n10 -->|"Dispatches to repair a failed skill flowchart"| n9
    n11 -->|"Dispatches to repair a failed spec or plan diagram"| n9
```

#### Human feedback can change what authors and reviewers check

The user approves each change before the learning workflow updates an agent. [Spec and plan learning targets](skills/improve-from-user/references/spec-plan-lesson-targets.md)

```mermaid
flowchart TB
    learn["improve-from-user"] -->|"Update how specifications express acceptance criteria"| specWriter["spec-writer"]
    learn -->|"Update which task kinds the plan must include"| planWriter["plan-writer"]
    learn -->|"Record what a specification review should catch"| specReviewer["spec-reviewer"]
    learn -->|"Record what a plan review should catch"| planReviewer["plan-reviewer"]
```

### Read-only advice

Nine Claude source definitions explicitly allow `custom-advisor` in `allowedSubagents`. In both clients the shared policy requires the advisor switch to be on and a user request, an unresolved blocker, or a decision with costly consequences. [Shared instructions](CLAUDE.md) · [Dispatch guard](hooks/subagent-model-guard.py)

```mermaid
flowchart TD
    n1["tdd-coder"]
    n2["custom-advisor"]
    n3["direct-coder"]
    n4["repo-green-runner"]
    n5["reviewer"]
    n6["consistency-ensemble-child"]
    n7["comment-format-fixer"]
    n8["markdown-standards-fixer"]
    n9["mermaid-fixer"]
    n10["tasklist-sweeper"]
    n1 -->|"Can request a second opinion under the shared advisor policy"| n2
    n3 -->|"Can request a second opinion under the shared advisor policy"| n2
    n4 -->|"Can request a second opinion under the shared advisor policy"| n2
    n5 -->|"Can request a second opinion under the shared advisor policy"| n2
    n6 -->|"Can request a second opinion under the shared advisor policy"| n2
    n7 -->|"Can request a second opinion under the shared advisor policy"| n2
    n8 -->|"Can request a second opinion under the shared advisor policy"| n2
    n9 -->|"Can request a second opinion under the shared advisor policy"| n2
    n10 -->|"Can request a second opinion under the shared advisor policy"| n2
```

#### Codex grants consultation in rendered worker instructions

```mermaid
flowchart TD
    n1["render-codex-agents.py"]
    n2["Generated Codex worker definitions"]
    n3["custom-advisor"]
    n4["codex/agents/custom-advisor.toml"]
    n1 -->|"Adds advisor permission to each generated worker"| n2
    n2 -->|"Can consult in a fresh context when the shared switch is on"| n3
    n4 -->|"Defines the advisor role separately and forbids spawning"| n3
```

The permission applies to all generated workers, including those without a Claude advisor allowlist. Codex replaces the generated advisor definition with a hand-authored TOML that uses its own model pin and inherits the session's effort. [Codex advisor definition](codex/agents/custom-advisor.toml)

## How hooks enforce the harness

A hook is a command a client runs on an event. PreToolUse runs before a tool call and PostToolUse runs after a successful call. Agent-local hooks are declared in the agent definition.

The clients register their shared hooks in [Claude settings](settings.json) and [Codex hooks](codex/hooks.json). The executable hook entrypoints live in [hooks/](hooks/).

```mermaid
flowchart TB
    Claude["Claude Code"] -->|"Runs before and after Bash"| Shell["Shell command guards"]
    Codex["Codex CLI"] -->|"Runs before Bash"| Shell
    Claude -->|"Runs around editing and publishing"| Edits["Edit and publication checks"]
    Codex -->|"Runs around apply_patch"| Edits
    Claude -->|"Runs around Agent and search tools"| Dispatch["Dispatch and search checks"]
    Codex -->|"Runs before spawn_agent"| Dispatch
    Claude -->|"Runs hooks scoped to the caller"| Scoped["Agent-local checks"]
    Codex -->|"Emulates a caller-scoped Bash check"| Scoped
    Claude -->|"Prepares and restores context"| Startup["Session start and compaction"]
    Codex -->|"Prepares and restores context"| Startup
    Claude -->|"Runs checks before notifying on stop"| Stop["Claude stop checks"]
    Claude -->|"Updates attention and handles failed turns"| Tmux["tmux attention and recovery"]
    Codex -->|"Updates attention and titles"| Tmux
```

### Shell command guards

```mermaid
flowchart TB
    Bash["Claude and Codex Bash PreToolUse"] -->|"Enforces approved Git command forms"| Git["claude-git-guard.py"]
    Bash -->|"Gates Terraform apply commands"| Tf["terraform-apply-guard.py"]
    Git -->|"Enforces command and commit policy"| Commits["commit-standards"]
    Old["claude-git-guard.sh"] -->|"Forwards legacy Claude Bash registrations"| Git
    Codex["Codex Bash PreToolUse"] -->|"Enforces the Claude secret path deny list for shell reads"| Secrets["secret-read-guard.py"]
    Claude["Claude Bash PreToolUse"] -->|"Blocks forbidden removal commands"| Rm["claude-rm-guard.sh"]
    Claude -->|"Prevents scans likely to hang"| Scan["claude-scan-hang-guard.sh"]
    Claude -->|"Prevents shell writes that bypass the edit tools"| Write["claude-bash-write-guard.sh"]
    Claude -->|"Snapshots scratch prose before Bash runs"| Prose["claude-bash-prose-aftercheck.sh"]
    Post["Claude Bash PostToolUse and PostToolUseFailure"] -->|"Finds unchecked prose writes even after a command fails"| Prose
    Prose -->|"Passes changed prose for format checks"| Format["claude-prose-format-posttool-hook.sh"]
```

The shell Git wrapper remains an entrypoint for older Claude sessions. Both checked-in client registrations call the Python guard directly. [Shell wrapper](hooks/claude-git-guard.sh)

### Edit and publication checks

```mermaid
flowchart TB
    Edit["Claude Write or Edit and Codex apply_patch"] -->|"Checks Mermaid edits before and after the tool call"| Mermaid["mermaid-complexity-hook.py"]
    Mermaid -->|"Runs the diagram complexity checker"| Diagrams["mermaid-diagrams"]
    Pre["Claude document edit tools and Codex apply_patch PreToolUse"] -->|"Checks the configured dash rule"| Dash["dash-guard.py"]
    Publish["Claude Slack and Linear write PreToolUse"] -->|"Checks the configured dash rule"| Dash
    Pre -->|"Restricts writes to subagent notes"| Notes["subagent-notes-guard.py"]
    Pre -->|"Checks TypeScript casts"| Cast["type-cast-guard.py"]
    Post["Claude Write and Edit PostToolUse"] -->|"Checks the edited prose"| Format["claude-prose-format-posttool-hook.sh"]
    Format -->|"Enforces density, hard wrap and bullet rules"| Docs["doc-standards"]
    PostMulti["Claude Edit, MultiEdit and Write PostToolUse"] -->|"Checks lint suppression directives"| Suppress["check-lint-suppressions.py"]
    Patch["Codex apply_patch PostToolUse"] -->|"Watches Markdown and Codex-only TOML agent sources"| Render["render-codex-agents-hook.py"]
    Render -->|"Refreshes the installed TOML agent definitions"| Agents["Codex agent definitions"]
```

### Dispatch and search checks

```mermaid
flowchart TB
    Dispatch["Claude Agent and Codex spawn_agent PreToolUse"] -->|"Enforces the target agent model policy"| Model["subagent-model-guard.py"]
    Model -->|"Reads pins and permitted model overrides"| Definitions["Agent definitions"]
    Model -->|"Checks whether consultation is enabled and prevents recursive advice"| Advisor["custom-advisor"]
    Claude["Claude Agent or Workflow PreToolUse"] -->|"Checks who may dispatch agents"| Deny["subagent-disallowed-tools-guard.py"]
    Search["Claude Grep or Glob PreToolUse"] -->|"Routes repeated exploration to the Explore agent"| Mandate["claude-explore-mandate-hook.sh"]
    Mandate -->|"Requests an Explore dispatch when the search budget runs out"| Explore["Explore"]
    Returned["Claude Agent PostToolUse"] -->|"Resets the search budget after delegation"| Mandate
    Ended["Claude SubagentStop"] -->|"Reconciles subagent compaction with the owning session title"| Bump["resolve-subagent-compaction-bump.py"]
    Ended -->|"Flags results the parent still needs to collect"| Output["check-uncollected-background-output.py"]
    Tool["Claude PostToolUse or UserPromptSubmit"] -->|"Looks for stalled subagents during work"| Stale["check-stale-subagents.py"]
    Start["Claude SessionStart outside compact"] -->|"Initializes stale-subagent tracking"| Stale
```

### Agent-local checks

```mermaid
flowchart TB
    Reviewer["reviewer"] -->|"Gates Write, Edit and Bash at PreToolUse"| Writes["check-reviewer-writes.sh"]
    Plan["plan-reviewer"] -->|"Gates Write, Edit and Bash at PreToolUse"| Writes
    Spec["spec-reviewer"] -->|"Gates Write, Edit and Bash at PreToolUse"| Writes
    Test["test-reviewer"] -->|"Gates Write, Edit and Bash at PreToolUse"| Writes
    Audit["performance-check-auditor"] -->|"Gates Write, Edit and Bash at PreToolUse"| Writes
    Tdd["tdd-coder"] -->|"Claude Bash PreToolUse and Stop run committed checks"| Committed["run-committed-hook.py"]
    Shell["Codex Bash PreToolUse"] -->|"Runs the commit gate scoped to tdd-coder"| Committed
    Committed -->|"Uses the committed gate to verify test-cycle stamps at commit"| Evidence["check-tdd-coder-commit-evidence.py"]
    Committed -->|"On Claude Stop, verifies evidence file placement and reporting"| Reports["check-tdd-coder-report-files.py"]
    Mermaid["mermaid-fixer"] -->|"Claude Bash PreToolUse allows rendering"| Mmdc["mmdc"]
    Markdown["markdown-standards-fixer"] -->|"Claude Bash PreToolUse allows the Markdown format checkers"| Docs["doc-standards"]
    Comment["comment-format-fixer"] -->|"Claude Bash PreToolUse allows the comment checker"| Docs
```

The three fixer permissions use inline commands in their agent definitions. The reviewer write gate restricts outputs to verdicts, inferred layer maps, and scratch files. [Agent definitions](agents/)

### Session start and compaction

```mermaid
flowchart TB
    CStart["Claude SessionStart outside compact"] -->|"Warns if a review learning source is stale"| Capture["claude-capture-staleness-hook.py"]
    Capture -->|"Reads review capture results used by the learning pipeline"| Learning["capture-review-results"]
    CStart -->|"Asks which client owns an ambiguous nested session"| Nested["session-start-nested-vendor.py"]
    Start["Codex SessionStart"] -->|"Asks which client owns an ambiguous nested session"| Nested
    Start -->|"Writes the session-start marker and warns when workspace policy can block hooks"| Policy["check-codex-session-policy.py"]
    Start -->|"Refreshes Codex agents from source definitions"| Render["render-codex-agents-hook.py"]
    Init["Codex SessionStart outside compact"] -->|"Provides the session scratchpad path"| Scratch["codex_scratchpad.py"]
    Scratch -->|"Locates the live tasklist"| Tasks["session-work"]
    Compact["Claude and Codex SessionStart compact"] -->|"Restores unfinished implementation steps"| Reminder["claude-implement-compact-reminder.sh"]
    Reminder -->|"Reminds the session which batch step remains"| Implementation["implement"]
    ClaudeCompact["Claude SessionStart compact"] -->|"Recovers recorded Skill invocations"| Reload["claude-compact-skill-reload.sh"]
    Reload -->|"Prioritizes reloading this workflow if still needed"| Brainstorm["brainstorm-why"]
    Reload -->|"Prioritizes reloading this workflow if still needed"| Implementation
```

### Claude stop checks

```mermaid
flowchart TB
    Prompt["Claude UserPromptSubmit"] -->|"Records user intent to start an implementation batch"| Marker["build-implement-invocation-marker.sh"]
    Marker -->|"Lets the stop gate identify an active batch"| Implementation["claude-implement-stop-hook.sh"]
    Stop["Claude Stop"] -->|"Runs gates in sequence before the done notification"| Coordinator["claude-stop-orchestrator.sh"]
    Coordinator -->|"Checks changed agent definitions at handoff"| Agents["claude-agent-contract-stop-hook.sh"]
    Agents -->|"Validates definitions against the agent contract"| Standard["agent-standards"]
    Coordinator -->|"Keeps unfinished implementation work active"| Implementation
    Implementation -->|"Identifies the unfinished batch step"| Implement["implement"]
    Coordinator -->|"Checks spec and plan coverage at handoff"| Sdd["claude-sdd-stop-hook.sh"]
    Sdd -->|"Runs the coverage and test-distribution checks"| Spec["spec-driven-development"]
    Coordinator -->|"Blocks handoff when a script move left a broken reference"| Rename["claude-rename-guard-stop-hook.sh"]
    Rename -->|"Checks script paths for dangling references"| Checker["check-rename-references.py"]
    Coordinator -->|"Notifies after gates pass and implementation and background work are idle"| Tmux["claude-tmux-notification.sh"]
```

### tmux attention and recovery

```mermaid
flowchart TB
    Start["Claude and Codex SessionStart outside compact"] -->|"Prompts the session to name its tmux window"| Title["claude-tmux-title-reminder.sh"]
    Start -->|"Resets the title compaction counter"| Window["tmux-window-title.sh"]
    Ended["Claude and Codex SessionEnd"] -->|"Releases window title ownership"| Window
    CCompact["Claude SessionStart compact"] -->|"Prompts for the root title after compaction"| CompactTitle["claude-tmux-title-compact-reminder.sh"]
    CCompact -->|"Bumps the title compaction counter"| Window
    XCompact["Codex PostCompact"] -->|"Routes manual and automatic compaction events"| Compact["post-codex-tmux-compact.py"]
    Compact -->|"Bumps the title compaction counter"| Window
    Attention["Codex PermissionRequest, Stop, and question tool hooks"] -->|"Signals attention or idle state"| State["post-codex-tmux-state.py"]
    Notice["Claude Notification"] -->|"Signals that user attention is needed"| Notify["claude-tmux-notification.sh"]
    Failed["Claude StopFailure"] -->|"Schedules a bounded tmux retry for transient API errors"| Retry["claude-stopfailure-resume.sh"]
    Stop["Claude Stop"] -->|"Clears the consecutive retry counter"| Retry
```
