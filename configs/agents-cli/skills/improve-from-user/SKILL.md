---
name: improve-from-user
description: "Apply a user correction, rejection or hand edit across related output. On request, review session feedback or stored decisions and propose changes to AGENTS.md or skills."
---

# Improve from User

For a correction during a task, infer the rule behind the edit and apply it to matching cases in this work and later responses. This saves the user from repeating the correction.

Stop there unless the user requested a learning review. A correction alone does not authorize a permanent change to their instructions.

Review feedback in the current session's transcripts and identify lessons to add to AGENTS.md or skills.

Run steps 2 through 7 inline. Only the read stage of step 1 in session-sweep mode can use background subagents, as its reference explains.

Treat input artifacts as **read-only**. Leave AI markers, PR comments and the questions they raise untouched.

Those downstream actions belong to the `address-ai-comments` and `address-pr-comments` skills.

With user approval in step 7, edit AGENTS.md and skill files (SKILL.md, references/, scripts/, assets/) at the tracked paths behind their symlinks. See Scope.

## Usage

`/improve-from-user [feedback-source]`

Interpret `feedback-source` by meaning. It accepts free-form input matching these forms.

| Form | Mode |
|---|---|
| omitted, `this session`, `current session` (± `--since <days>`) | **Session-sweep mode** - verbatim user turns from on-disk transcripts across the last `<days>` (default 7); survives compaction |
| `last <n> weeks`, `<PR>` | **Batch run** - see the Batch run section |

Examples:
- `/improve-from-user`
- `/improve-from-user this session --since 30`

## Batch run

Use `/improve-from-user last <n> weeks` for a time window or `/improve-from-user <PR>` for one PR.
Group learnings by finding class, propose one rule per cluster and commit each accepted rule separately.

Follow the "Batch run" steps in [`references/learn-ledger.md`](references/learn-ledger.md) in order for capture, listing, clustering, proposals and landings.

Its "Batch run recovery" section links to [`references/batch-run-recovery.md`](references/batch-run-recovery.md) for crashes, deferred clusters and earlier landings.

## Scope

- **AGENTS.md** (`~/.claude/CLAUDE.md`) contains high-level principles, workflow rules and TL;DRs.
- **Skills** (`~/.claude/skills/*/SKILL.md`) contain detailed examples, domain knowledge and tool documentation.

Before any write, `scripts/resolve-repo-targets.py` rejects an existing path at `~/.claude/CLAUDE.md` or `~/.claude/skills` unless it is a symlink.
Verify the specific tracked target before writing.

`/config` or `update-config` can replace a symlink with a regular file when renaming a temporary file. The resolver stops before editing that untracked copy.

When the symlink is healthy, the write target is the repo-tracked source path behind it.

From any repo, use `realpath` to locate the global targets behind `~/.claude/CLAUDE.md` and `~/.claude/skills/*`. Every run can edit those tracked files in `~/unix-utils/configs/agents-cli/`.

- Most lessons concern agent behavior that global rules govern. Restricting writes to the current repo would lose those lessons.

Running from any repo other than unix-utils adds a second set, that repo's own `CLAUDE.md` / `.claude/skills/*`, as reported by the resolver.

These write rules apply to every run. Only session-sweep mode limits which `~/.claude/projects/*` transcripts it reads by repo.

## Execution

If step 1 finds no session moments worth quoting, report zero items and stop before analysis.

## Step 1: Extract User Feedback Items (main context)

Run session-sweep mode (empty arg / `this session`): [`references/session-sweep-mode.md`](references/session-sweep-mode.md).

Then drop items an earlier run already decided, per [`references/learn-ledger.md`](references/learn-ledger.md).

Use the unified format for session-sweep items so steps 2 through 7 can process inline and delegated results together.

### Unified item format

Give each item one top-level bullet and five sub-bullets so steps 2 through 7 can parse it.

The same format lets you merge items from read-stage subagents.

```
- **Feedback N: [short title]**
  - **Source**: <session turn marker>
  - **Verbatim**: "<exact words, preserving formatting>"
  - **Context**: <prior turn>
  - **Outcome**: <what changed | still open | best-effort note>
  - **Lesson drawn**: <generalizable takeaway as you currently see it; step 2's clustering will challenge and refine it>
```

Use this list as input for steps 2 through 7. If subagents handled the read stage, merge all their items into the list before step 2.

- Verbatim quotes matter most for an escalated read-stage subagent, which sees only its own file slice.

- A paraphrase can lose details that matter to the lesson.

## Steps 2-7: Analyze, Present, Apply (main context)

2. **Cluster and rank candidate learnings.** Group feedback about the same underlying point into one candidate across sessions.
   - Rank candidates by the number of distinct sessions that raised them. Five sessions provide stronger evidence than one.
   - Grouping avoids repeated proposals for the same point.
   - For each candidate, ask:
     - Is this a recurring pattern or a one-off situation?
     - Would this prevent future bugs or improve code quality?
     - Is it general enough to apply across projects?

3. **Generalize to language-agnostic principles.** Explain why each principle applies across languages. Omit language-specific syntax.

4. **Determine target file** - For each candidate:
   - High-level principle or workflow rule → AGENTS.md (appropriate section)
   - Detailed code example or pattern → `skills/code-standards/SKILL.md`
   - Test example or strategy → `skills/test-standards/SKILL.md`
   - Review process improvement → `write-review-verdict`
   - How a spec or plan is authored or reviewed, or a design principle about the system it specifies → see [`references/spec-plan-lesson-targets.md`](references/spec-plan-lesson-targets.md)
   - Domain-specific knowledge → relevant domain skill
   - New topic not covered by existing skills → propose a new skill

   If the target repo lacks `CLAUDE.md`, propose creating one at its root. Require the same per-item approval as for any edit.

   In every mode, choose the [narrowest scope](../instruct-why-pairs/SKILL.md#audience-and-scope) that reaches the intended readers.
   - Cross-cutting and always-needed → the global AGENTS.md.
   - Domain knowledge or a how-to that holds across repos → a global skill.
   - A repo-specific gotcha, convention, or how-to → the current repo's own `CLAUDE.md` or `.claude/skills/*`.

   The global AGENTS.md loads in every session. A fact about one client repo would consume context in every other project.

   In a unix-utils sweep, repo-specific candidates have no write target. Skip the edit and list each candidate with its source repo in step 6.

   A global edit made from another repo lands in `~/unix-utils`, outside CWD's `git status`, so name each edited unix-utils path in the closing report.

5. **Check against existing content** - Read the target file(s) and verify:
   - Does this learning already exist?
   - Is there a related guideline that needs clarification?
   - Would this contradict any existing content?
   - **When it already exists, don't file it as "Already Covered" and drop it.**
   - A repeated correction shows that the existing wording failed to guide behavior.
   - Identify why the rule failed. Propose a **Strengthen** candidate with the same per-item approval as a new addition in step 7.
     - Wording didn't cover this exact case → reword the `[Instruction]` (or the relevant sentence, in a skill without markers) to close that gap.
     - No concrete illustration → add an `[Example]` showing the missed case.
     - It's been missed more than once, or the cost of missing it is high → promote it to `CRITICAL`.
     - Several near-misses point at the same root cause → fold them into one strengthened bullet rather than stacking near-duplicates.

   - Use "Already Covered" without a proposed edit only for a passing mention or question. A correction of behavior that violated the rule requires a proposal.

6. **Present findings** - Show the user:
   - What learnings were identified
   - How they were generalized
   - Target file for each (AGENTS.md or which skill), and whether it is in the global or the repo set
   - Whether each lesson is new, already covered or a proposal to strengthen an existing rule
   - Each proposed addition or strengthening, with current and proposed wording side by side
   - Repo-specific findings dropped from a unix-utils sweep (not written), each labeled with its originating repo

7. **Apply changes only with approval** - Wait for user confirmation before modifying any file.
   - Record each item's verdict the moment it is final, per [`references/learn-ledger.md`](references/learn-ledger.md).

## Step 8: Post-edit audit reminder (main context)

After completing steps 2 through 7 inline, print the following reminder in the main session.

Run each audit in the fresh session's main context so the user can review every finding.

> Edits applied. Run the audits in a fresh session when you're ready:
> - `/harness-consistency-check` - semantic coherence (3-subagent ensemble, union of 3 samples)
> - `/harness-perf-check` - research-backed budgets

Leave the audits for a fresh session for the following reasons.

- A nested audit could show its three subagents a partially edited set of files. They need the final files.

- In a fresh main session, the user can review each finding as it arrives.

- A single audit after several `/improve-*` calls avoids rerunning both checks after each small edit.

## Output Format

```
## User Feedback Learnings Identified

1. [Learning description]
   - Context: [Session moment]
   - Generalized principle: [Language-agnostic version]
   - Target: [global | repo] [AGENTS.md > SECTION or skills/skill-name/SKILL.md]
   - Status: [New / Already covered / Needs clarification]

## Proposed Additions

Number each proposal so the user can approve/reject by number (e.g., "Apply 1 and 3").

### AGENTS.md > [Section name]
1. **[Guideline title]** - [Description]

### skills/[skill-name]/SKILL.md
2. **[Addition title]** - [Description]

## Strengthen Existing

Number these alongside the additions above so they share the same approve-by-number flow.

3. **[Target file > guideline]** - Why the current wording missed this feedback; current text → proposed text (reword / add `[Example]` / promote to `CRITICAL`).

## Already Covered

- [Existing guideline/skill content that covers this feedback as a passing mention, not a correction - no edit proposed]

## Repo-Specific Findings (unix-utils sweep only, not written)

- [Finding] - repo: [originating repo name]
```

## Guidelines for Generalization

- Identify the principle behind the correction.
- Explain what to do and why it applies across languages.
- Keep each guideline to one or two sentences.
- Put principles in AGENTS.md and examples and domain knowledge in skills.
