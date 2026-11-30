---
name: spec-driven-development
description: "Self-review gates and living-doc conventions for spec_[slug].md/plan_[slug].md, run before a human reviews the plan. Read by path from to-spec, to-plan, design-docs, plan-writing; run /brainstorm-why to produce them."
---

# Spec-Driven Development

Conventions and gates for the two living documents in CWD that drive development, code review, and PR description generation.

This skill is a library, not a procedure.

It defines what the docs are called, how consumers find them, what shape they take, which checks a plan must pass before a human sees it.

The procedure producing them - interview, spec, plan, self-review, handoff - lives in `brainstorm-why`, `to-spec`, `brainstorm-how`, and `to-plan`.

Why the split: `/implement`, `/auto-review`, `/create-pr` consume these docs without authoring one, so the authoring flow is dead weight in their context.

**Callers reach this file by path, not by a skill load (the glossary's "load a skill")** - `Read ~/.claude/skills/spec-driven-development/SKILL.md`.
## Documents

Two living documents in CWD. Templates live in `assets/`, populated from the user's input.

Each doc is a short human body, then a literal H1 `# Appendix` line, then AI-execution detail in collapsed `<details>` blocks. Reading stops at `# Appendix` - the body alone is the human read, sized by the page target in the `design-docs` skill.

Body guidance lives in `references/spec-writing.md` (spec) and `references/plan-writing.md` (plan). The spec's Testable Acceptance Criteria authoring (EARS titles, Given/When/Then, coverage checklists) lives in `references/spec-acceptance-criteria.md`, read alongside `spec-writing.md`. The plan's Test Design, Task Breakdown, and PR Breakdown sections live in `references/plan-tasks-and-appendix.md`.

Its Task Details and decision logs live in `references/plan-task-details-and-decisions.md`. Read both alongside `plan-writing.md`.

These throwaway docs feed from durable design docs (ADR / HLD / LLD).

Load `design-docs` when authoring the spec, for the ownership + altitude rules keeping spec/plan from re-deriving them.

### Naming convention

Each feature gets a descriptive slug, and its spec and plan **share** that slug:

- `spec_<slug>.md` - e.g. `spec_parallel-sessions.md`
- `plan_<slug>.md` - e.g. `plan_parallel-sessions.md`

`<slug>` is a short kebab-case descriptor of the feature; the shared slug pairs spec with plan by name.

Why: a directory may hold several in-flight features, so a descriptive slug keeps each pair self-identifying.

### Discovery (how consumers find these files)

Downstream skills (`/implement`, `/auto-review`, `/create-pr`, `/quality-gate`) discover the files by glob in CWD, top-level only:

```bash
ls -1 spec_*.md plan_*.md 2>/dev/null
```

Resolve with this shared baseline:

- **Exactly one spec and one plan** → use both; print the resolved paths, no prompt.
- **Multiple specs or multiple plans** → never guess; the matches get listed numbered for a human to pick from.

Everything else diverges per consumer; each consumer's own `SKILL.md` is canonical for anything the bullets below leave out.

- **When and how that pick is asked.** `/auto-review` and `/quality-gate` prompt inline; `/create-pr` folds it into its one up-front interview.
  - `/implement` asks it as one of the only pre-flight questions it has no default for.

- **What happens with no human to ask** - `/quality-gate` under either `--auto` or `--report-only` proceeds without that kind rather than stalling on a prompt.

- **Zero matches, or only one kind.** Only `/implement` stops without a plan; every other consumer degrades to the diff alone.

### Every template section always gets written

Both templates below are one fixed section set - there is no reduced variant, and a caller never picks which sections to write.

Trim inside a section with its own `N/A - <reason>` escape instead, per the Guidelines' lean rule.

Why no variant: a dropped section is invisible, where an `N/A` line shows the author ruled it out.

The literal H1 `# Appendix` line is required in both docs - a boundary, not a `## ` section, never a candidate for the `N/A` escape above.

### A plan may exist without a spec

A caller may write the plan alone - `to-plan` with no spec does exactly that.

Such a plan writes `N/A - plan-only run` on its `Spec:` line, carrying each task's acceptance criteria inline in its own `## Task Details` entry.

In place of the Test Design section's AC → test coverage list it writes `N/A - no spec`.

It runs neither `check-ac-coverage.sh` nor `check-coverage-checklists.sh`, which each need a spec.

So the semantic half of "Every AC has a test" judges the per-task fields above in place of the absent coverage list.

Why the spec is droppable: every downstream consumer degrades gracefully to "no spec", while `/implement` - the one that writes code - refuses to run without a plan.

### spec_<slug>.md (why / what)

Captures background, goals, requirements, testable acceptance criteria and functional decisions.

Owned by the user, refined collaboratively.

Read `./assets/spec-template.md` when starting the spec phase, and populate it.

### plan_<slug>.md (how / tasks)

Technical approach and task breakdown. Generated from spec_<slug>.md (or directly from prompt).

Read `./assets/plan-template.md` when starting the plan phase, and populate it.

The Task Breakdown section is populated from the artifact the `task-breakdown` skill emits.

That skill owns task ordering (unblockers first, riskiest with a proof of concept next), thin contract-task extraction, and sub-step splitting.

The PR Breakdown mirrors the same priority order one level up.

Uses BDD/TDD by default: load the `test-driven-development` skill once per task, before implementing it.

Opt out per task with `**Tests (planned)**: N/A - <reason>` inside the task - the one opt-out with a runner, which `scripts/extract-planned-tests-for-task.sh` short-circuits on.

## Self-review gates

Every plan passes every gate below before a human is asked to review it.

The gates split into two buckets: **deterministic** - a script or a renderer returns the verdict - and **judged**, where a fresh-context reviewer decides.

The judged bucket routes by artifact - `spec-reviewer` over a spec, `plan-reviewer` over a plan.

Run the deterministic bucket first with `scripts/check-deterministic-gates.sh <plan> [<spec>]`, as often as needed; the judged bucket runs as few times as the caller accepts.

**Read [`references/self-review-checks.md`](references/self-review-checks.md) when you run these.**

It carries bucket membership, dispatch tiers, the qualitative-pass checklist, the artifact fixers, and what each check blocks.

Three toggles the caller resolves *before* the plan exists and persists to `<scratchpad>/sdd_<session_id>.json`.

Read the answers from that file when you reach the checks - never ask them here.

A caller may also resolve none of them and run the deterministic bucket plus the two always-on judged checks.

Treat all three as off in that case, and pass the runner no spec.

Name the three fields exactly `traces_to_ac`, `right_sized`, and `qualitative_pass`, so writer and reader never have to guess the same key.

- The first two switch off one formal check each - the last two rows of the table below.
- `qualitative_pass` switches off the qualitative pass's checklist, and only that - the artifact fixers and every always-on check run regardless.

Why: asking after the plan is written lets a check get waived because it failed, not because it never applied.

The formal checks run in sequence:

| Check | Run by | Catches | Toggle? |
|---|---|---|---|
| Every diagram renders | `check-mermaid-renders.sh` | a diagram `mmdc` cannot parse | Always on |
| Every template section is written | `check-sections.sh` | a dropped `## ` heading in either doc | Always on |
| Every AC has a test | `check-ac-coverage.sh`, then `plan-reviewer` | AC↔Test Design coverage | Always on |
| Every cited AC is its task's | `check-ac-task-consistency.py` | a Test Design row citing an AC its own task never declares | Always on |
| Every test has a task | `check-test-distribution.sh` | Test Design↔per-task assignment | Always on |
| How would this break? | `check-coverage-checklists.sh`, then `spec-reviewer` | checklist completeness + inversion sweep, merged | Always on |
| PR dependencies form a DAG | `check-pr-dag.sh` | cyclic, dangling, or duplicate PR-N label in the PR Breakdown | Always on |
| Task dependencies form a DAG | `check-tasks-dag.sh` | cyclic, dangling, or duplicate task id in the Task Breakdown | Always on |
| Task graph fits the PR order | `check-pr-task-projection.py` | a code task in no PR or 2+ PRs, a `[Gate]`/`[Clarify]` task under a PR's `**Tasks**:`, an undefined task id in a PR, or a dependency on a non-ancestor PR's task | Always on |
| Every task file is in the files union | `check-files-union.sh` | a task `Files (logical order)` path missing from the plan's `## Files to Create or Modify` union | Always on |
| Every line traces to an AC | `plan-reviewer` | machinery↔AC traceability | Toggle |
| Right-sized plan | `plan-reviewer` | scope vs. request, simplest design | Toggle |

No toggle removes an always-on check or the Test Design authoring requirement, including the two judged ones - "How would this break?" and the semantic half of "Every AC has a test".

A no-toggle run keeps both: it drops the qualitative pass and the two toggled checks, and runs those two over whatever the plan alone carries.

A toggled-off check or pass is omitted; self-review's output states what was skipped, by request or by mode, so the reviewer never wonders why.

### Iteration rounds and drift (conditional - load only when they fire)

- **Formal-check recovery loop** - on a blocking failure, fix the issue, then re-run only the check that failed.
  - Never re-run the whole block from the top; the others already passed over text the fix didn't touch.

- **Resolving spec/plan drift** - when the plan and the spec disagree, surface each conflict for the user before editing either doc.
  - Load [`references/resolving-drift.md`](references/resolving-drift.md) the moment a conflict first surfaces - any check, qualitative or formal; there is no fixed slot.

## Guidelines

- **CRITICAL: Write the spec and the plan in English** - even when the team, repo, or conversation is in another language:
  - Covers everything in both docs: headings, prose, Given/When/Then, task titles, and planned-test breadcrumbs.
  - Match the code they drive - comments, `describe`/`it` titles, and symbols are English, so a same-language plan stays greppable and copy-paste-ready.
  - Localize only the durable decision docs (ADR/HLD/LLD) and the final PR description - those target human reviewers, not the codebase.
  - Why: a plan in another language forces the implementer to translate every task title and test name into the symbol.

- **CRITICAL: The spec and the plan are session-scoped and untracked**.
  - Never reference them in committed artifacts (code comments, commit bodies, docs).
  - They stay local and get removed after the session; the next reader won't have them.
  - Keep the reasoning: put the why in the commit body, or in a code comment only when it is one of `doc-standards`' keep-list kinds.

- **CRITICAL: Keep spec and plan as lean as the change allows - brief and didactic beats exhaustive**:
  - Fill only the sections the change needs; use each section's `N/A - <reason>` escape freely instead of padding.
  - Short titles, one thought per bullet, terse Given/When/Then - optimize for a fast human read, not formal completeness.
  - Why: verbosity taxes every re-read and buries the decisions that matter.

- **Cross-references inside the planning doc spell out the behavior - never cite `AC-N` IDs** (doc-standards' no-ID-references rule).
  - Anchors, not references - exempt from the ban: the spec's `### AC-N:` definition headings, and the plan's `- **AC-N**` coverage-list headers that `scripts/check-ac-coverage.sh` joins on.

  - Why: specs/plans are scanned non-linearly; an ID reference adds lookup cost on every scan, while the behavior recap alone carries the meaning.

- **CRITICAL: Keep spec and plan up to date** -- Stale docs degrade `/create-pr`.
  - Both files stay living through implementation; decisions are append-only past the divider on both.

- **The plan's tasks and their sub-steps become items on the tasklist** - when running inline.
  - Under `/implement`, only parent tasks go on the orchestrator's tasklist; each task subagent tracks its own sub-steps in a private checklist file.

- **Tasks are commit-sized, never smaller**.

- **CRITICAL: Keep task status updated as you go, in both the tasklist and the plan** - in the plan, status markers (`[Doing]`/`[Done]`/`[Blocked]`/`[Deferred]`/`[Dropped]`, pending needs none) follow `plan-status-markers` exactly.

- **After completing a task note deviations from the original plan**.

- **When a doc warrants a diagram, follow the `mermaid-diagrams` skill** - the self-review's Artifacts Valid check validates every diagram via `mmdc`.

- **Bullet gaps follow `doc-standards`' rule** - gap any bullet that has a sub-bullet or exceeds 80% of the density cap.
  - Two consecutive task-list items (`- [ ]`, `- [x]`, `- [X]`, any nesting) need no gap.
  - The self-review's density check verifies both this and the density cap deterministically, then reports any violation without filing a `[Scout]`.
