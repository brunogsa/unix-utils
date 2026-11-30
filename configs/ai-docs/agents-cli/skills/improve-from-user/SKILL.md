---
name: improve-from-user
description: "Mine the current session's user turns, or a batch window of stored learnings, for CLAUDE.md / skill updates."
---

# Improve from User

Review user feedback - from the current session's transcripts - and identify learnings to add to CLAUDE.md or skills.

Steps 2-7 run inline; only step 1's read stage can fan out to background subagents (session-sweep mode only, per its reference).

This skill is **read-only on input artifacts**: it does NOT strip AI markers, resolve PR comments, or address the questions they raise.

Those downstream actions belong to the `address-ai-comments` and `address-pr-comments` skills.

It DOES write to CLAUDE.md and skill files (SKILL.md, references/, scripts/, assets/), at the repo-tracked path those symlinks resolve to (see Scope) - with user approval per step 7.

## Usage

`/improve-from-user [feedback-source]`

The `feedback-source` arg is freeform; parse it semantically. Recognised forms:

| Form | Mode |
|---|---|
| omitted, `this session`, `current session` (± `--since <days>`) | **Session-sweep mode** - verbatim user turns from on-disk transcripts across the last `<days>` (default 7); survives compaction |
| `last <n> weeks`, `<PR>` | **Batch run** - see the Batch run section |

Examples:
- `/improve-from-user`
- `/improve-from-user this session --since 30`

## Batch run

`/improve-from-user last <n> weeks`, or `/improve-from-user <PR>` for one PR, clusters the window's learnings by finding class and proposes one rule per cluster, each accepted rule landing as its own commit.

Load [`references/learn-ledger.md`](references/learn-ledger.md) "Batch run" and follow its steps in order; it owns the capture, the listing, the clustering, the proposals and the landings.

Its "Batch run recovery" section points to [`references/batch-run-recovery.md`](references/batch-run-recovery.md), which owns what happens when a run crashes, when the developer defers a cluster, and how an earlier landing is found again.

## Scope

- **CLAUDE.md** (`~/.claude/CLAUDE.md`) -- high-level principles, workflow rules, TL;DRs
- **Skills** (`~/.claude/skills/*/SKILL.md`) -- detailed examples, domain knowledge, tool docs

Every run shares one write-target rule, resolved by `scripts/resolve-repo-targets.py`: before writing anywhere, it checks that `~/.claude/CLAUDE.md` and `~/.claude/skills/*` are still live symlinks.

A detached regular file - left behind by `/config` or `update-config`'s temp+rename - makes it die loudly rather than silently write a file the repo no longer tracks.

When the symlink is healthy, the write target is the repo-tracked source path behind it.

Every run, from any repo, can write the global set: the repo-tracked paths behind `~/.claude/CLAUDE.md` and `~/.claude/skills/*` (`realpath` them), which live in `~/unix-utils/configs/ai-docs/agents-cli/`.

- Most lessons are about how the agent works, which global rules govern, so a run that could not write them would lose them.

Running from any repo other than unix-utils adds a second set, that repo's own `CLAUDE.md` / `.claude/skills/*`, as reported by the resolver.

This write-target rule covers every run, but repo-scoping the **read** side only applies to session-sweep mode - which `~/.claude/projects/*` transcripts the session sweep mines.

## Execution

If step 1 yields zero items (no quote-worthy session moments), report that and stop - never run analysis on nothing.

## Step 1: Extract User Feedback Items (main context)

Run session-sweep mode (empty arg / `this session`): [`references/session-sweep-mode.md`](references/session-sweep-mode.md).

Then drop items an earlier run already decided, per [`references/learn-ledger.md`](references/learn-ledger.md).

**Session-sweep items use the unified format below** so steps 2-7 treat them uniformly, whether step 1 ran inline or fanned out to subagents.

### Unified item format

Format each item as a top-level bullet with five sub-bullets - keep the structure consistent so steps 2-7 can parse it.

This also lets an escalated read-stage subagent's returned items merge cleanly with everyone else's:

```
- **Feedback N: [short title]**
  - **Source**: <session turn marker>
  - **Verbatim**: "<exact words, preserving formatting>"
  - **Context**: <prior turn>
  - **Outcome**: <what changed | still open | best-effort note>
  - **Lesson drawn**: <generalizable takeaway as you currently see it; step 2's clustering will challenge and refine it>
```

This list is step 2-7's working input. When session-sweep mode's read stage escalates to subagents, merge every subagent's returned items into this one list before step 2.

- Verbatim quotes matter most for an escalated read-stage subagent, which sees only its own file slice.

- Paraphrases smooth over nuance; verbatim preserves it.

## Steps 2-7: Analyze, Present, Apply (main context)

2. **Cluster and rank candidate learnings** - Group feedback items that raise the same underlying point into a single candidate, whether they came from one session or several.
   - Rank candidates by how many distinct sessions raised each one - a finding raised in 5 sessions is stronger evidence than a one-off.
   - This replaces surfacing N near-duplicate proposals for the same point.
   - For each candidate, ask:
     - Is this a recurring pattern or a one-off situation?
     - Would this prevent future bugs or improve code quality?
     - Is it general enough to apply across projects?

3. **Generalize to language-agnostic principles** - Reframe each candidate as a universal principle, not language-specific syntax. Focus on the *why*, not the *how*.

4. **Determine target file** - For each candidate:
   - High-level principle or workflow rule → CLAUDE.md (appropriate section)
   - Detailed code example or pattern → `skills/code-standards/SKILL.md`
   - Test example or strategy → `skills/test-standards/SKILL.md`
   - Review process improvement → `skills/code-review-pipeline/references/review-principles.md`
   - How a spec or plan is authored or reviewed, or a design principle about the system it specifies → see [`references/spec-plan-lesson-targets.md`](references/spec-plan-lesson-targets.md)
   - Domain-specific knowledge → relevant domain skill
   - New topic not covered by existing skills → propose a new skill

   If the resolved target repo has no `CLAUDE.md` yet, propose creating one at its root - under the same per-item approval gate as any other edit.

   In every mode and from every repo, consider both target sets (see Scope) for each candidate, and place it by the global CLAUDE.md's Foundations rule:
   - Cross-cutting and always-needed → the global CLAUDE.md.
   - Domain knowledge or a how-to that holds across repos → a global skill.
   - A repo-specific gotcha, convention, or how-to → the current repo's own `CLAUDE.md` or `.claude/skills/*`.

   The global CLAUDE.md loads every session, so a client-repo domain fact placed there taxes every future project.

   In a unix-utils sweep, a candidate that only fits the repo-specific bucket has no write target: drop it from what gets written, and list it in step 6 with the repo it came from.

   A global edit made from another repo lands in `~/unix-utils`, outside CWD's `git status`, so name each edited unix-utils path in the closing report.

5. **Check against existing content** - Read the target file(s) and verify:
   - Does this learning already exist?
   - Is there a related guideline that needs clarification?
   - Would this contradict any existing content?
   - **When it already exists, don't file it as "Already Covered" and drop it.**
   - The user raising it again is evidence the current wording isn't landing.
   - Diagnose why it didn't land, then propose the matching fix as a **Strengthen** candidate (same per-item approval as a new addition, step 7):
     - Wording didn't cover this exact case → reword the `[Instruction]` (or the relevant sentence, in a skill without markers) to close that gap.
     - No concrete illustration → add an `[Example]` showing the missed case.
     - It's been missed more than once, or the cost of missing it is high → promote it to `CRITICAL`.
     - Several near-misses point at the same root cause → fold them into one strengthened bullet rather than stacking near-duplicates.

   - Only file as genuinely "Already Covered" (no edit proposed) when the feedback was a passing mention or question, not a correction of behavior that diverged from the existing rule.

6. **Present findings** - Show the user:
   - What learnings were identified
   - How they were generalized
   - Target file for each (CLAUDE.md or which skill), and whether it is in the global or the repo set
   - Which are new vs already covered vs already-covered-but-strengthened
   - Proposed additions (if any), plus proposed strengthenings of existing rules (if any) - each showing the current wording next to the proposed one
   - Repo-specific findings dropped from a unix-utils sweep (not written), each labeled with its originating repo

7. **Apply changes only with approval** - Wait for user confirmation before modifying any file.
   - Record each item's verdict the moment it is final, per [`references/learn-ledger.md`](references/learn-ledger.md).

## Step 8: Post-edit audit reminder (main context)

After steps 2-7 finish inline, the main session prints a short reminder.

Each audit then runs in *that* fresh session's main context, with the user in the loop for every finding:

> Edits applied. Run the audits in a fresh session when you're ready:
> - `/consistency-check-principles-and-skills` - semantic coherence (3-subagent ensemble, ~2/3 majority vote)
> - `/performance-check-principles-and-skills` - research-backed budgets

Why a reminder instead of an automatic run:

- **The audit must read the final files.** Run nested here, its 3 ensemble subagents would sample a half-applied edit set.

- **User-in-the-loop triage.** A fresh main-context session shows the user every finding turn-by-turn.

- **Batching wins.** One audit pass after several `/improve-*` invocations beats N passes per micro-edit.

## Output Format

```
## User Feedback Learnings Identified

1. [Learning description]
   - Context: [Session moment]
   - Generalized principle: [Language-agnostic version]
   - Target: [global | repo] [CLAUDE.md > SECTION or skills/skill-name/SKILL.md]
   - Status: [New / Already covered / Needs clarification]

## Proposed Additions

Number each proposal so the user can approve/reject by number (e.g., "Apply 1 and 3").

### CLAUDE.md > [Section: Counting conventions/Foundations/Communication & Feedback/Task Approach/Tool Use]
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

- Focus on the underlying principle, not syntax
- Describe *what* to do and *why*, not language-specific *how*
- Keep guidelines concise (1-2 sentences max)
- Principles go to CLAUDE.md; examples and domain knowledge go to skills
