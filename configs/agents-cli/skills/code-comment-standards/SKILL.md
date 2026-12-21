---
name: code-comment-standards
description: Use before writing, editing, reviewing or formatting source comments, JSDoc or docstrings. Decide what to keep and how to express the rest in code.
user-invocable: false
instructions-budget: 15
---

# Code comment standards

Follow [doc-standards](../doc-standards/SKILL.md) for unfamiliar terms, source citations, temporary evidence and lists that tools can generate.

Before a commit that adds comments or docstrings, `comment-gatekeeper` checks staged additions against the eight kinds below. It reports earlier violations separately.

At batch end, [docs-review](../docs-review/SKILL.md) checks changed comments against the same list. Review formatting only for changed comments that qualify.

[Comment formatting](references/comment-formatting.md) covers supported languages, fixes and the Python docstring exception.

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

  - [Example] For kind (v), link to the constraint with `// Batching rule: docs/designs/errors-lld.md#summary-batching`.

- [Instruction] Correct stale or inaccurate comments only when they still qualify. Delete the rest.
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

  - [Example] Kind (ii) permits a dependency constraint such as `// Prisma emits a JSONB cast that prevents the planner from using our partial index.`

### Purpose and sources

- [Instruction] Describe the *purpose* or the case a guard prevents. Avoid *current state* wording such as "stays", "now", "currently", "as of today", and "we just".
  - [Why] The purpose can stay the same through a refactor. A description of the current state can quickly become inaccurate.

  - [Example] Replace `// Value stays '_loadingDeadlineMs' - browser specs hardcode this URL literal` with `// The vendor SDK requires this exact name: https://vendor.example/docs/loading`.

- [Instruction] When a runtime string needs a source, put an allowed link next to the string. Keep the path out of the output.
  - [Why] An engineer can open the source without exposing its path to users.

## Formatting

- [Instruction] Limit explanatory prose in an allowed code comment to four sentences. For longer explanations, use a list with one sentence per bullet.
  - [Why] Readers can scan separate points without rereading a long paragraph.

AI!: The bullet below should be removed in favor of describing that directly at the comment-format-fixer subagent

- [Instruction] Use ASCII separators such as `=`, `-` and `|` in code comments. Avoid Unicode box-drawing characters.
  - [Why] Box-drawing characters can render incorrectly in terminals and make text searches harder.

AI!: I feel that many bullets here should be removed or at least tweaked, given comments-gatekeeper
