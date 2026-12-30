# Review Checklists

Use these checklists alongside `review-principles.md` for code review.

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

- Read `reliability-checklist.md` even if the plan did not use it. It defines the reliability checks.
- Apply only the items whose trigger matches the diff
- For every applicable item the change violates, report one finding and cite the item and the offending `path:line`

---

## Security Checklist

- SQL injection (parameterized queries)
- Command injection (input sanitization)
- Cross-site scripting (XSS) and output encoding
- Deserialization vulnerabilities
- Authentication and authorization checks
- Secret and credential exposure
- Server-side request forgery (SSRF) and remote code execution (RCE)
- Unsafe eval or dynamic code execution

---

## Testing Checklist

- Tests document expected behavior clearly
- Corner cases are covered
- Tests are deterministic (no flakiness)
- Tests are minimal and focused
- Mock only external dependencies
- Test names explain what the test checks and why, using behavior-driven wording when possible
- Missing tests for high-impact behavior (rank gaps in this order, critical > important > edge case > nice-to-have)
- Tests that break when the implementation changes but the behavior stays the same

---

## Silent Failure Checklist

- Catch blocks that swallow errors (empty catch, catch with only console.log)
- Fallback values that hide real failures (default returns masking bugs)
- Error logging without re-throwing or propagating
- Catch blocks that are too broad (catching Error instead of specific types)
- Missing error handling on async operations (unhandled promise rejections)
- User-facing error messages that leak internals or are unhelpful
- Error messages that leave readers unable to identify the failure or fix it
- Hidden failures via default values (`result || []` silently masking a real failure)

---

## Comment & Documentation Checklist

- Comments that contradict the actual code behavior
- Outdated comments referencing removed/renamed code
- Any TODO/FIXME/HACK comment, even if tracked. Keep deferred work in the tracker.
- Misleading descriptions of functions or parameters in docstrings
- Comments outside the [code-comment-standards](../../../skills/code-comment-standards/SKILL.md) keep-list
- Comments explaining unexpected behavior in our code that a rename, extraction or type could clarify
- Side effects and critical assumptions explained only in a comment. Ask for a name, type, test or check, never for more comments.
- Comments likely to become stale as the code changes. Prefer tests or logs.
- Decisions the change introduces or reverses without updating the ticket, ADR or LLD. For example, a parameter takes `boolean` while the ticket says `string`.
  - Ask the author to update the record in this PR and mark a reversed ADR as superseded. Readers may rely on the outdated version.

---

## Type Design Checklist

- Types that allow invalid states. Decide the data structure before writing logic and prefer types that rule out invalid states.
- Missing readonly/immutability on data that shouldn't change
- Overly permissive types (string where union/enum fits)
- Types that let callers violate a required rule, such as using regular arrays when the array must be non-empty
- Unnecessary optional fields that are always present in practice
- Types that leave their guarantees unstated
- Constructors or factories that fail to check whether the object starts in a valid state

---

## Code Design Checklist

- Shared global values that code can change. Prefer parameters and return values.
- I/O in use-case/business layer (layered architecture violation)
- Deep nesting where guard clauses would simplify
- Inheritance where composition fits better
- Falsiness checks where null/undefined checks are needed
- Data left in the wrong format on entry, such as dates or numbers stored as strings
- Functions that take 2+ positional parameters instead of one object with named fields
- Unused code, including imports and functions with no callers
- Dependencies without an exact version, including version ranges
- Loops that perform I/O without logging progress
- Domain terms named inconsistently or missing from the repository's shared vocabulary reference. Record new domain terms there. For a document's glossary, see [Glossaries](../../../skills/doc-sections-standards/SKILL.md).

---

## AI Slop Checklist

Flag the following patterns in AI-authored or AI-assisted diffs for a human to judge.

- Disabling correctness or safety checks in a linter or type checker (`// eslint-disable-*`, `// @ts-expect-error`, `# noqa`, `@SuppressWarnings`, etc.), regardless of any accompanying comment
- Tests disabled (`.skip`, `.only`, `xit`, `xdescribe`) or commented out without a replacement
- Entire tests deleted without replacements
- Snapshot updates without a rationale in the diff or commit message
- Near-duplicate helpers that repeat an existing function's work
- Inline copy of a block that already exists as a helper in the same file or a neighboring module
- Newly introduced variables, imports, types or helpers that nothing uses, or branches that cannot run
- Any `TODO` / `FIXME` / `HACK` comment (Comment & Documentation Checklist)
- Abstractions (interfaces, base classes, generics) introduced with only one caller and no plausible second
- Wrappers that rename an existing call without adding behavior (retry, logging, validation)
