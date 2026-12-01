# Review Checklists

Supplementary checklists for code review. Companion to `review-principles.md`.

---

## Corner Cases to Verify

- Empty inputs (null, undefined, "", [], {})
- Large inputs (pagination limits, memory constraints)
- Boundary values (0, -1, max int, max length)
- Invalid types or formats
- Timeout and retry scenarios
- Concurrent access and race conditions
- Internationalization (encoding, locale, timezone)

---

## Reliability Checklist

- Read `code-review-pipeline/references/reliability-checklist.md`, the one source, even when plan authoring has not adopted it
- Apply only the items whose trigger matches the diff
- Raise one finding per matched item the diff breaks, citing the item and the `path:line` that breaks it

---

## Security Checklist

- SQL injection (parameterized queries)
- Command injection (input sanitization)
- XSS (output encoding)
- Deserialization vulnerabilities
- Authentication and authorization checks
- Secret and credential exposure
- SSRF/RCE risks
- Unsafe eval or dynamic code execution

---

## Testing Checklist

- Tests document expected behavior clearly
- Corner cases are covered
- Tests are deterministic (no flakiness)
- Tests are minimal and focused
- Mock only external dependencies
- Test names describe what and why, BDD-like if possible
- Missing tests for high-impact paths (rate gaps by: critical > important > edge case > nice-to-have)
- Tests coupled to implementation details (would break if implementation changes but behavior stays?)

---

## Silent Failure Checklist

- Catch blocks that swallow errors (empty catch, catch with only console.log)
- Fallback values that hide real failures (default returns masking bugs)
- Error logging without re-throwing or propagating
- Catch blocks that are too broad (catching Error instead of specific types)
- Missing error handling on async operations (unhandled promise rejections)
- User-facing error messages that leak internals or are unhelpful
- Error messages not actionable (reader can't determine what went wrong or how to fix it)
- Hidden failures via default values (`result || []` silently masking a real failure)

---

## Comment & Documentation Checklist

- Comments that contradict the actual code behavior
- Outdated comments referencing removed/renamed code
- Any TODO/FIXME/HACK comment, tracked or not (the tracker holds deferred work, not the source)
- Misleading function/param docstrings
- Comments outside the closed keep-list in `doc-standards`
- A comment explaining a surprise in our own code instead of a rename, extract or type fixing it
- Side effects and critical assumptions that only a comment would hold (ask for a name, type, test or check, never for more comments)
- Comments that will become stale when code changes (comment rot risk -- prefer tests/logs instead)
- A decision the diff adds or reverses that its ticket, ADR or LLD doesn't record, such as a param typed `boolean` where the ticket says `string`
  - Ask to update that record in the same PR, marking a reversed ADR superseded, since readers trust the stale source.

---

## Type Design Checklist

- Types that allow invalid states (prefer types that make illegal states unrepresentable, and settle the data shape before writing logic over it)
- Missing readonly/immutability on data that shouldn't change
- Overly permissive types (string where union/enum fits)
- Types without enforced invariants (e.g., non-empty arrays typed as regular arrays)
- Unnecessary optional fields that are always present in practice
- Type invariants not explicitly named (what invariants does each type maintain?)
- Construction-time validation missing (does the constructor/factory enforce valid state?)

---

## Code Design Checklist

- Global mutable state (prefer params and return values)
- I/O in use-case/business layer (layered architecture violation)
- Deep nesting where guard clauses would simplify
- Inheritance where composition fits better
- Falsiness checks where null/undefined checks are needed
- Data not normalized at entry point (string dates, numbers-as-strings)
- Functions with 2+ positional params instead of named-param object
- Unused code not cleaned up (dead imports, orphaned functions)
- Unpinned dependency versions (ranges instead of exact)
- Loops with I/O missing progress logging
- Domain terms named inconsistently or missing from the repository's shared vocabulary reference. Record new domain terms there. For a document's glossary, see [Glossaries](../../doc-standards/references/glossaries.md).

---

## AI Slop Checklist

Patterns common in AI-authored or AI-assisted diffs that silently erode codebase quality. Flag so a human decides.

- Lint / type-check suppression of a correctness or safety rule (`// eslint-disable-*`, `// @ts-expect-error`, `# noqa`, `@SuppressWarnings`, etc.), whatever comment sits beside it
- Tests disabled (`.skip`, `.only`, `xit`, `xdescribe`) or commented out without a replacement
- Tests wholesale deleted with no replacement added
- Snapshot updates without a rationale in the diff or commit message
- Near-duplicate helpers when an existing function already does the job (reuse would be better than re-implementation)
- Inline copy of a block that already exists as a helper in the same file or a neighboring module
- Dead code introduced: unreferenced variables, imports, types, helpers, or unreachable branches
- Any `TODO` / `FIXME` / `HACK` comment (Comment & Documentation Checklist)
- Abstractions (interfaces, base classes, generics) introduced with only one caller and no plausible second
- Wrappers that rename an existing call without adding behavior (retry, logging, validation)
