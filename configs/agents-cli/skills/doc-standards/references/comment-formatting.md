# Comment formatting - fix shapes & worked examples

Read this when [check-doc-format](../../check-doc-format/SKILL.md) flags a comment or when a comment contains bullets.

This file pairs fixes with examples for each cap in `SKILL.md`.

## Contents

- [What the script reads](#what-the-script-reads)
- [WIDTH - over-64-char lines](#width---over-64-char-lines)
- [CODE-GAP - a comment block glued to the code above](#code-gap---a-comment-block-glued-to-the-code-above)
- [PARAGRAPH and SENTENCE-BREAK - where a break may land](#paragraph-and-sentence-break---where-a-break-may-land)
- [Bullets inside comments](#bullets-inside-comments)
- [ASCII-only separators](#ascii-only-separators)

## What the script reads

The script checks TypeScript, JavaScript, shell and Python. It checks the file extension first, then the `#!` shebang. Pass `--lang` when both are missing.

A Python docstring is the first statement of a module, class or function body. Only the width cap applies because the other checks expect `#` comments.

The script ignores other triple-quoted strings as data.

## WIDTH - over-64-char lines

- [Instruction] When a trailing comment makes a line exceed 64 characters, move the comment above the code. Keep its full text and wrap it as needed.
  - [Why] An overflowing end-of-line comment stays out of sight at the right margin.

```ts
// Bad (88 chars total; comment squeezed onto the code line):
quantidadeVenda: 7, // 1058.33 / 7 = 151.19 exactly (LLD formula) vs 1058.33 (the code)

// Good (moved above, wrapped under 64 chars each):
// 1058.33 / 7 = 151.19 exactly per the LLD formula,
// vs 1058.33 in the code.
quantidadeVenda: 7,
```

## CODE-GAP - a comment block glued to the code above

- [Instruction] If the line immediately above a standalone comment block contains code, insert a blank line between them.
  - [Why] A blank line separates the comment from the code above and associates it with the code below.

- [Instruction] Skip the blank line after a `#!` shebang or a line that opens the scope by ending in `{`, `(`, `[` or a `case`/`default` label.
  - [Why] At the start of a block, readers have no earlier statement in that block to associate with the comment.

```ts
// Bad (promoted comment glued to the previous line's code):
quantidadeVenda: 7,
// 1058.33 / 7 = 151.19 exactly per the LLD formula,
// vs 1058.33 in the code.
unitPrice: 151.19,

// Good (blank line separates the promoted comment from prior code):
quantidadeVenda: 7,

// 1058.33 / 7 = 151.19 exactly per the LLD formula,
// vs 1058.33 in the code.
unitPrice: 151.19,

// Good (exempt: the comment opens the scope `{` just opened):
const envOverrides = {
    // Sibling ERPs' consumers stay disabled so this
    // spec's assertions see only its own ERP's calls.
    BATCH_SIZE_QUEUE_PIC_SGE_SYNC_AGREEMENT: '0',
};
```

## PARAGRAPH and SENTENCE-BREAK - where a break may land

- [Instruction] If a paragraph still exceeds 4 lines after you break it between sentences, shorten or split a sentence. Never break a sentence just to reach a line count.
  - [Why] Breaking a sentence to hit four lines makes the paragraph harder to read.

```ts
Bad (7-line paragraph, no break):
/**
 * Line 1
 * Line 2
 * Line 3
 * Line 4
 * Line 5
 * Line 6
 */

Good (blank comment line splits it into two 3-line paragraphs):
/**
 * Line 1
 * Line 2
 * Line 3
 *
 * Line 4
 * Line 5
 * Line 6
 */

Bad (break lands mid-sentence - "still" / "depends on." is one clause):
/**
 * `createDynamoTable` is idempotent (checks `ListTablesCommand`
 * first), so calling it here is safe either way - but this spec
 * deliberately does NOT call `deleteDynamoTable` in `afterAll`:
 * doing so would drop a table a sibling agent's run still
 *
 * depends on.
 */

Good (rewritten as two complete sentences, break lands on the period):
/**
 * `createDynamoTable` is idempotent (checks `ListTablesCommand`
 * first), so calling it here is safe either way.
 *
 * This spec deliberately skips `deleteDynamoTable` in `afterAll`:
 * dropping the table would break a sibling agent's run that
 * still depends on it.
 */
```

## Bullets inside comments

- [Instruction] Limit explanatory prose in an allowed code comment to four sentences. For longer explanations, use a list with one sentence per bullet.
  - [Why] Readers can scan separate points without rereading a long paragraph.

- [Instruction] When a bullet spans 2 or more lines, leave a blank comment line before the next bullet or paragraph.
  - [Why] A wrapped bullet's last line blurs into the next bullet without a gap.

- [Instruction] Indent a top-level bullet marker with exactly one space after the comment prefix (` * - text`, `// - text`).
  - [Why] Extra spaces before a top-level bullet imply a nesting level that doesn't exist.

- [Instruction] Use the file's usual indentation (a tab, 2 spaces or 4 spaces) for sub-bullets throughout the list.
  - [Why] Inconsistent indentation can make bullets at the same level look nested.

```ts
Bad (bullet over-indented; no blank line after a 2-line-wrapped bullet):
 *   - Material 1 has 6 kits spread unevenly across all 4
 *     bimestres (3/1/1/1) - proves per-kit/bimestre line
 *     generation across an uneven split.
 *   - Material 2 carries a `suplementar` item.

Good (single space before the dash; blank line after the wrapped bullet):
 * - Material 1 has 6 kits spread unevenly across all 4
 *   bimestres (3/1/1/1) - proves per-kit/bimestre line
 *   generation across an uneven split.
 *
 * - Material 2 carries a `suplementar` item.
```

## ASCII-only separators

```
Bad:  // ── Helpers ───────────────────────
Good: // Helpers
      // ================================
```
