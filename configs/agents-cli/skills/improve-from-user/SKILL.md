---
name: improve-from-user
description: "Apply a user correction, rejection or hand edit across related output. On request, review session feedback or stored decisions and propose changes to AGENTS.md or skills."
---

# Improve from User

When the user corrects your work, infer the rule behind the edit. Apply it to every matching case in this task and later responses so the user needn't repeat the correction.

Stop there unless the user requested a learning review. A correction alone does not authorize permanent changes to the user's instructions.

Review feedback in the current session's transcripts and identify lessons to add to AGENTS.md or skills.

Run steps 2 through 7 in the main session. Use background subagents only to read transcripts in step 1 of session-sweep mode, as its reference explains.

Treat all source material as **read-only**. Leave AI markers, PR comments and the questions they raise untouched.

`address-ai-comments` and `address-pr-comments` handle those actions.

With user approval in step 7, edit AGENTS.md and skill files (SKILL.md, references/, scripts/, assets/) at the tracked paths behind their symlinks. See Scope.

## Usage

`/improve-from-user [feedback-source]`

Choose the mode by what `feedback-source` means. The user can phrase these requests in their own words.

| Form | Mode |
|---|---|
| omitted, `this session`, `current session` (with or without `--since <days>`) | **Session-sweep mode** reads the user's exact words from saved transcripts for the last `<days>` (default 7). Compaction preserves those transcripts. |
| `last <n> weeks`, `<PR>` | **Batch run** follows the Batch run section below. |

Examples:
- `/improve-from-user`
- `/improve-from-user this session --since 30`

## Batch run

Use `/improve-from-user last <n> weeks` for a time window or `/improve-from-user <PR>` for one PR.

Group lessons by the kind of problem they describe. Propose one rule per group and commit each accepted rule separately.

Follow the [batch procedure](references/learning-batch.md) in order. Check unrecorded landings and settle pending PRs before collecting lessons so earlier work stays out of new proposals.

Use [batch recovery](references/batch-run-recovery.md) for deferred decisions, interrupted or overlapping runs, failed changes and PR attachment errors.

## Scope

- **AGENTS.md** (`~/.claude/CLAUDE.md`) contains high-level principles, workflow rules and summaries.
- **Skills** (`~/.claude/skills/*/SKILL.md`) contain detailed examples, domain knowledge and tool documentation.

Before any write, the [target resolver](scripts/resolve-repo-targets.py) rejects an existing path at `~/.claude/CLAUDE.md` or `~/.claude/skills` unless it is a symlink.

Verify the specific tracked target before writing.

`/config` or `update-config` can replace a symlink with a regular file when renaming a temporary file. The resolver stops before editing that untracked copy.

When the symlink is healthy, the write target is the repo-tracked source path behind it.

From any repo, use `realpath` to locate the global targets behind `~/.claude/CLAUDE.md` and `~/.claude/skills/*`. Every run can edit those tracked files in `~/unix-utils/configs/agents-cli/`.

- Most lessons concern agent behavior that global rules govern. Restricting writes to the current repo would lose those lessons.

Outside unix-utils, the resolver also lists the current repo's `CLAUDE.md` and `.claude/skills/*` as files you can edit.

These write rules apply to every run. Only session-sweep mode limits which `~/.claude/projects/*` transcripts it reads by repo.

## Execution

If step 1 finds no feedback worth quoting, report zero items and stop before analysis.

## Step 1: Extract User Feedback Items (main context)

For session-sweep mode with no argument or `this session`, follow the [session sweep](references/session-sweep-mode.md) with the [feedback extractor](scripts/extract-session-feedback.py).

### Skip previously decided items

The [local ledger](scripts/learn-ledger.py) tracks earlier decisions. Both commands read a JSON array on stdin with elements of the form `{"origin", "verbatim", ...}`.

- `learn-ledger.py unseen` prints the items not yet in the ledger, in input order, and reports `learn-ledger: dropped N already-handled item(s)` on stderr.
- `learn-ledger.py add --verdict <applied|rejected|covered|dropped>` appends the items. Running it again adds no duplicates.

The script computes a SHA-256 key from `origin` and `verbatim` after normalizing whitespace in the quote. Changing a marker's or comment's wording makes it eligible for review again.

The ledger defaults to `~/.claude/state/learn-ledger.jsonl`. Set the environment variable `LEARN_LEDGER` to choose another path.

- Keep the ledger local and unversioned because it contains work-repo PR URLs and this repo is public.

#### Origin per mode

Keep line numbers in the item's `Source` field. Omit them from the origin so moving lines leaves the key unchanged.

| Mode | Origin |
|---|---|
| Session-sweep | `<session-id>#<turn timestamp>` - the transcript file name without `.jsonl`, plus the `#### turn @ <ts>` value from the extractor |

- In session-sweep mode the extractor gives you the session file path and each turn's timestamp. It provides no message UUID.
  - Both values stay the same across runs because compaction only appends to the transcript.

#### Filter at the end of step 1

Pipe every item through `unseen` using its origin and Verbatim text as the key. Keep only the items it returns.

Report the dropped count. When nothing is left, SKILL.md's zero-items rule stops the run.

- A repeat run on the same session must skip lessons the user already decided.

#### Record at each final verdict

Run `add` the moment an item gets its final verdict. Never wait to record all verdicts at the end.

- `applied`: the user approved the item and the edit landed.
- `rejected`: the user declined it.
- `covered`: filed as Already Covered.
- `dropped`: dropped in step 2 or 4 as a one-off, or as repo-specific in a unix-utils sweep.

Record every feedback item in the cluster, including those the title omits.

- If the session stops early, the next run can pick up every undecided item.

Never record items awaiting approval or deferred by the user.

#### Script failure

On a nonzero exit, report the error. If filtering failed, continue with unfiltered items. If recording failed, skip that call.

- Treating everything as seen would silently discard feedback.

Use the same format for feedback you found yourself and feedback that subagents found. Steps 2 through 7 process them together.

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

- Exact quotes matter most when subagents read the transcripts. Each sees only its assigned files.

- A paraphrase can lose details that matter to the lesson.

## Steps 2-7: Analyze, Present, Apply (main context)

2. **Group and rank possible lessons.** Combine feedback about the same underlying point across sessions into one proposed lesson.
   - Rank candidates by the number of distinct sessions that raised them. Five sessions provide stronger evidence than one.
   - Grouping avoids repeated proposals for the same point.
   - Ask these questions about each lesson.
     - Is this a recurring pattern or a one-off situation?
     - Would this prevent future bugs or improve code quality?
     - Is it general enough to apply across projects?

3. **State each principle in terms that apply across programming languages.** Explain why it applies across languages. Omit language-specific syntax.

4. **Choose a target file for each candidate.**
   - Put high-level principles and workflow rules in the appropriate AGENTS.md section.
   - Put detailed code examples and patterns in `skills/code-standards/SKILL.md`.
   - Put test examples and strategies in `skills/test-standards/SKILL.md`.
   - Put review process improvements in `write-review-verdict`.
   - For spec or plan writing, review, or design principles about the specified system, follow [`references/spec-plan-lesson-targets.md`](references/spec-plan-lesson-targets.md).
   - Put domain knowledge in the relevant domain skill.
   - Propose a new skill if no existing skill covers the topic.

   If the target repo lacks `CLAUDE.md`, propose creating one at its root. Require the same per-item approval as for any edit.

   In every mode, choose the [narrowest scope](../instruct-why-pairs/SKILL.md) that reaches everyone who needs the rule.
   - Use the global AGENTS.md for rules that apply across projects in every session.
   - Use a global skill for domain knowledge or procedures shared across repositories.
   - Use the current repo's `CLAUDE.md` or `.claude/skills/*` for its pitfalls, conventions and procedures.

   The global AGENTS.md loads in every session. A fact about one client repo would consume context in every other project.

   When reviewing sessions from unix-utils, skip edits for lessons that apply only to a specific repo. In step 6, list each of those lessons with its source repo.

   Global edits go into `~/unix-utils`. Another repo's `git status` won't show them, so list each unix-utils path you edited in the final report.

5. **Check existing content.** Read each target file and answer these questions.
   - Does a rule already cover this lesson?
   - Is there a related guideline that needs clarification?
   - Would this contradict any existing content?
   - **When it already exists, don't file it as "Already Covered" and drop it.**
   - A repeated correction shows that the existing wording failed to guide behavior.
   - Identify why the rule failed. Propose a revision under **Strengthen**. In step 7, get approval for each revision just as you would for each new rule.
     - If the wording missed this case, revise the `[Instruction]` or the relevant sentence in a skill without markers.
     - If the rule lacks a concrete illustration, add an `[Example]` showing the missed case.
     - If the rule failed more than once or a failure is costly, promote it to `CRITICAL`.
     - If several near-misses share a cause, combine them in one stronger bullet.

   - Use "Already Covered" without a proposed edit only for a passing mention or question. A correction of behavior that violated the rule requires a proposal.

6. **Present findings.** Show the user the following details.
   - What you learned
   - How each lesson applies beyond the original case
   - Which file each lesson belongs in (AGENTS.md or a named skill) and whether the file is global or specific to a repo
   - Whether each lesson is new, already covered or a proposal to strengthen an existing rule
   - Each proposed addition or strengthening, with current and proposed wording side by side
   - Which findings you left out of the edits during a unix-utils sweep and which repo each came from

7. **Apply changes only with approval.** Wait for user confirmation before modifying any file.
   - Record each item's verdict the moment it is final, using the [ledger rules](#record-at-each-final-verdict).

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

## Ledger maintenance

For older records without a landing date, see the [date backfill](scripts/backfill-landed-at.py). For input selection, see [learning sources](scripts/learning_sources.py). For maintenance, see the [helpers](scripts/), [type checking settings](scripts/pyrightconfig.json) and [tests](scripts/tests/).
