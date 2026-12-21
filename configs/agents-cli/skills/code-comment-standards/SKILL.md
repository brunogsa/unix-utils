---
name: code-comment-standards
description: Use before writing, editing, reviewing or formatting source comments, JSDoc or docstrings. Decide what to keep and how to express the rest in code.
user-invocable: false
instructions-budget: 15
---

# Code comment standards

For unfamiliar terms or source citations, see [doc-standards](../doc-standards/SKILL.md).

[docs-review](../docs-review/SKILL.md) runs the batch-end check. [Comment formatting](references/comment-formatting.md) explains the fixes, supported languages and Python docstring exception.

## What a comment may say

### Allowed comments

- [Instruction] **CRITICAL: Write or keep a comment in files you edit this session only if you can identify its keep-list kind.** Delete all other comments, including uncertain cases.
  - [Why] Comments can fall behind the code. Copying an explanation of a workaround can mislead new callers.
  - [Example] (i) a legal or license header.
  - [Example] (ii) surprising behavior a dependency, platform, vendor or protocol forces on us and we cannot change.
  - [Example] (iii) a comment that suppresses a lint rule about style alone.
  - [Example] (iv) a doc comment defining a public API contract. Script or hook usage comments and docstrings fall outside the keep-list.
  - [Example] (v) a link (issue, RFC, LLD/spec/ADR, `path:line`) when the code cannot express a constraint and readers would benefit from the full explanation.

  - [Example] (vi) a stakeholder business rule no name, type or test can express, with its ticket link.
  - [Example] (vii) a directive a tool reads, such as a shebang, build tag, encoding, type-checker or coverage pragma, or bundler magic comment.
  - [Example] (viii) address-ai-comments' `INVALID (<why>)` line above an `AI!` marker it rejected.

  - [Example] Kind (v) shows how to replace a redundant comment with a link.

```ts
// This repeats the condition.
// Only fires on landing view
const q = useQuery({}, { enabled: view === 'landing' });

// This link explains the constraint.
// Batching rule: docs/designs/errors-lld.md#summary-batching
const q = useQuery({}, { enabled: view === 'landing' });
```

- [Instruction] Recheck stale or incorrect comments against the keep-list. Delete those that fail and reword only those that pass.
  - [Why] Rewording a redundant comment leaves the same maintenance problem.

AI!: The point below is "make the code understandable over commenting it"

- [Instruction] Make the code understandable before adding a comment. Prefer clearer names, types, extracted functions and simpler control flow.
  - [Why] Readers see the intent wherever they use the code. A separate explanation can fall out of date.
  - [Example] Rename `x` to `school_cnpj` instead of explaining what `x` holds.

- [Instruction] Replace `do not remove` with a low-cost type, runtime, test or lint check. Otherwise keep a kind (v) link or delete the comment and report the unenforced constraint.
  - [Why] When only a comment describes a constraint, nothing warns you if the code breaks it.

- [Instruction] Never suppress a correctness or safety lint rule in a comment. Fix the violation or file a `[Scout][Important]` and report the lint failure.
  - [Why] A suppression hides the defect from everyone who relies on the lint result.

- [Instruction] **CRITICAL: Put history in the commit message body.** Keep PR numbers, "main used to" and refactoring notes such as "previously inline" or "moved here from X" out of source.
  - [Why] The commit records what happened at the time. A source comment can mislead readers after later edits.

  - [Example] These comments show the difference between history, mechanics and a constraint imposed by a dependency.

```ts
// History belongs in the commit.
// excludeFlowCodes overrides flowCode - replicates main's last-spread-wins (PR #2034).

// This repeats the loop.
// loop over the conditions and push to the array

// This explains a dependency constraint.
// Prisma's typed builder emits `payload #> ARRAY[...]::jsonb`, which the planner
// cannot match to our partial index. Switching syntax forces a sequential scan.
```

### Purpose and sources

- [Instruction] Describe the *purpose* or the case a guard prevents. Avoid *current state* wording such as "stays", "now", "currently", "as of today", and "we just".
  - [Why] The purpose can stay the same through a refactor. A description of the current state can quickly become inaccurate.

  - [Example] Replace `// Value stays '_loadingDeadlineMs' - browser specs hardcode this URL literal` with `// The vendor SDK requires this exact name: https://vendor.example/docs/loading`.

- [Instruction] When a runtime string needs a source, put an allowed link next to the string. Keep the path out of the output.
  - [Why] An engineer can open the source without exposing its path to users.

- [Instruction] Cite a file path, URL or named anchor readers can open. Summarize evidence that exists only in a private scratch file.
  - [Why] A bare symbol, task number or private link leaves other readers guessing which rule applies.

- [Instruction] Leave out lists of callers, files or dependencies that tools can generate.
  - [Why] A list in a comment goes stale the next time someone adds a caller.

## Formatting

- [Instruction] Limit explanatory prose in an allowed code comment to four sentences. For longer explanations, use a list with one sentence per bullet.
  - [Why] Readers can scan separate points without rereading a long paragraph.

- [Instruction] At the end of a batch, check the formatting of only the source comments that changed and qualify for the keep-list.
  - [Why] Reviewers waste time formatting comments they will delete.

AI!: The bullet below should be removed in favor of describing that directly at the comment-format-fixer subagent

- [Instruction] Give `comment-format-fixer` only source files this session created or edited.
  - [Why] `--changed-only` limits lines, but an untouched file can still make old violations look like this session's work.

- [Instruction] Use ASCII separators such as `=`, `-` and `|` in code comments. Avoid Unicode box-drawing characters.
  - [Why] Box-drawing characters can render incorrectly in terminals and make text searches harder.

AI!: I feel that many bullets here should be removed or at least tweaked, given comments-gatekeeper
