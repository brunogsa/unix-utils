# AI harness graph

These three diagrams show representative connections in the installed harness. Each arrow points from the caller or hook to the capability it uses or affects. Edge labels explain what the caller gets from the dependency.

## How skills compose

```mermaid
flowchart TB
    PR["pr-review"] -->|Review a pinned PR comparison| Gate["quality-gate"]
    PR -->|Stage findings for human review| Draft["edit-pending-pr-review"]
    Gate -->|Share a pinned comparison with review legs| Context["prepare-review-context"]
    AI["address-ai-comments"] -->|Read the shared marker syntax| Parse["parse-ai-markers"]
    AI -->|Change the human's pending findings| Draft
    AI -->|Save feedback before editing| Record["record-finding-outcome"]
    Posted["address-pr-comments"] -->|Apply selected fixes| Verdict["address-verdicts"]
    Posted -->|Record finding outcomes| Record
    Learn["improve-from-user"] -->|Refresh review evidence before batch learning| Capture["capture-review-results"]
```

| Workflow | Source |
| --- | --- |
| Stage a review | [PR review](skills/pr-review/SKILL.md), [quality gate](skills/quality-gate/SKILL.md) |
| Address human annotations | [AI comments](skills/address-ai-comments/SKILL.md) |
| Address posted threads | [PR comments](skills/address-pr-comments/SKILL.md) |
| Learn from feedback | [Improve from user](skills/improve-from-user/SKILL.md) |

The two comment workflows share durable outcome capture. The learning workflow lists stored learnings after refreshing review evidence in batch mode.

## How skills and subagents work together

```mermaid
flowchart TB
    Spec["to-spec"] -->|Write the spec| SW["spec-writer"]
    Spec -->|Review the spec with fresh context| SR["spec-reviewer"]
    Plan["to-plan"] -->|Write the implementation plan| PW["plan-writer"]
    Plan -->|Review the plan with fresh context| PR["plan-reviewer"]
    Impl["implement"] -->|Run a task with planned tests| TDD["tdd-coder"]
    Impl -->|Commit prose or a task without a testable change| Direct["direct-coder"]
    TDD -->|Preload the RED, GREEN and refactor procedure| TDDS["test-driven-development"]
    Direct -->|Apply writing rules when editing prose| Docs["doc-standards"]
    Gate["quality-gate"] -->|Judge independent review legs| Reviewer["reviewer"]
    Gate -->|Check planned test presence and coverage| Tests["test-reviewer"]
```

| Handoff | Source |
| --- | --- |
| Author and review | [To spec](skills/to-spec/SKILL.md), [to plan](skills/to-plan/SKILL.md) |
| Implement and load standards | [Implement](skills/implement/SKILL.md), [TDD coder](agents/tdd-coder.md), [direct coder](agents/direct-coder.md) |
| Judge the batch | [Quality gate](skills/quality-gate/SKILL.md) |

## How hooks connect to skills and subagents

```mermaid
flowchart TB
    Spawn["Claude Agent or Codex spawn_agent"] -->|PreToolUse| Model["subagent-model-guard.py"]
    Model -->|Read model pins to gate dispatch| Agents["Agent definitions"]
    ClaudeEdit["Claude Write or Edit"] -->|PreToolUse and PostToolUse| Mermaid["mermaid-complexity-hook.py"]
    CodexEdit["Codex apply_patch"] -->|PreToolUse and PostToolUse| Mermaid
    Mermaid -->|Run the complexity checker maintained by| MermaidSkill["mermaid-diagrams"]
    CodexEdit -->|PostToolUse| Render["render-codex-agents-hook.py"]
    Start["Codex SessionStart"] -->|Refresh on startup or resume| Render
    Render -->|Regenerate TOML from source definitions| Agents
```

The model guard reads agent definitions before dispatch. The renderer reads source definitions to refresh the Codex TOML files after an agent source edit or at session start. The Mermaid hook runs the checker shipped with the skill when it finds affected diagrams.

| Relationship | Source |
| --- | --- |
| Event registration | [Claude settings](settings.json), [Codex hooks](codex/hooks.json) |
| Dispatch policy | [Subagent model guard](hooks/subagent-model-guard.py) |
| Agent rendering | [Codex renderer hook](hooks/render-codex-agents-hook.py) |
| Diagram checking | [Mermaid hook](hooks/mermaid-complexity-hook.py), [Mermaid skill](skills/mermaid-diagrams/SKILL.md) |

## Dependency index

The diagrams show 27 labeled edges. The index adds 29 caller-to-capability relationships from other routes in the versioned harness. Each row combines calls that serve the same purpose. Links point to the instructions or registration. A menu that suggests a follow-up skill is a navigation link and is outside this index.

### Skill calls and contracts

| Caller | Capability used | Operational reason |
| --- | --- | --- |
| [brainstorm-why](skills/brainstorm-why/SKILL.md), [brainstorm-how](skills/brainstorm-how/SKILL.md) | `interview-for-decisions` | Use one decision interview procedure for problem framing and solution design. |
| [to-spec](skills/to-spec/SKILL.md), [to-plan](skills/to-plan/SKILL.md) | `spec-driven-development` | Run the self-review gate appropriate to the artifact. |
| [sdd-to-linear](skills/sdd-to-linear/SKILL.md) | `read-plan-tasks` | Validate the plan graph before exporting PR work to Linear. |
| [implement](skills/implement/SKILL.md) | `session-work`, `read-plan-tasks` | Seed the live tasklist and obtain each task's planned-test routing signal. |
| [proof-review](skills/proof-review/SKILL.md) | `prepare-review-context`, `rate-change-risk` | Pin the standalone comparison and obtain the rating that determines what proof is expected. |
| [correctness-review](skills/correctness-review/SKILL.md), [security-review](skills/security-review/SKILL.md), [testing-review](skills/testing-review/SKILL.md) | `prepare-review-context` | Use the same pinned context and report-only verdict contract for independent judgments. |
| [doc-standards](skills/doc-standards/SKILL.md), [mermaid-diagrams](skills/mermaid-diagrams/SKILL.md) | `glossary-standards` | Select and order glossary terms under one convention for documents and diagrams. |
| [agent-standards](skills/agent-standards/SKILL.md) | `skill-standards` | Apply the shared description-authoring convention to agent descriptions. |

### Agent dispatch and skill loading

| Caller | Agent or skill used | Operational reason |
| --- | --- | --- |
| [create-pr](skills/create-pr/SKILL.md) | `changes-gatherer`, `pr-writer`, `pr-finalizer` | Gather a compact diff digest, draft the PR body and then apply the repository template. |
| [audit-session](skills/audit-session/SKILL.md) | `session-auditor` | Delegate transcript analysis and report assembly to one agent. |
| [offload-tasklist](skills/offload-tasklist/SKILL.md), [import-tasklist](skills/import-tasklist/SKILL.md) | `tasklist-sweeper` | Delegate removal of imported entries and deduplication and renumbering of the saved tasklist. |
| [consistency-check-principles-and-skills](skills/consistency-check-principles-and-skills/SKILL.md) | `consistency-shard-orchestrator` | Review shards independently with separate samples and a majority vote. |
| [performance-check-principles-and-skills](skills/performance-check-principles-and-skills/SKILL.md) | `performance-check-auditor` | Find candidate cuts when a harness instruction file exceeds its budget. |
| [pr-creator](agents/pr-creator.md) | `create-pr` | Apply the established PR composition and publishing workflow. |
| [refactor](agents/refactor.md) | `commit-standards` | Apply the shared commit rules to structure-only work. |

### Hook integrations

| Hook | Skill or agent affected | Operational reason |
| --- | --- | --- |
| [TDD commit evidence check](hooks/check-tdd-coder-commit-evidence.py) | [tdd-coder](agents/tdd-coder.md) | Require recorded evidence at commit time. Claude registers this on the agent and [Codex](codex/hooks.json) routes the same check by caller type. |
| [Claude compaction skill reload](hooks/claude-compact-skill-reload.sh) | Previously loaded workflow skills, including `brainstorm-why` and `implement` | Recover stateful workflow instructions from recorded Claude skill calls after compaction. |
| [Implement compaction reminder](hooks/claude-implement-compact-reminder.sh) | `implement` | Remind the session which task or batch-end step remains after compaction. |
| [Implement stop hook](hooks/claude-implement-stop-hook.sh) | `implement` | Keep an unfinished implementation batch active when the session attempts to stop. |
