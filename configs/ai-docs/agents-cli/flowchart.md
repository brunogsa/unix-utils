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
    Impl -->|Run a task without planned tests| Direct["direct-coder"]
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
