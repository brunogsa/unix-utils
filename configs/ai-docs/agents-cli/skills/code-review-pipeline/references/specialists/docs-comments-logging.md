# Specialist: Docs, Comments & Logging

Sources:
- `code-review-pipeline/references/review-checklists.md#Comment & Documentation Checklist` + `doc-standards`.
- The **Logging** dimension in `code-review-pipeline/references/review-principles.md#Review in priority order - most critical first`, plus `code-standards` logging rules.

Why bundled: all three are "writing for future readers".

- Comments - for the next human to read the code.
- Docstrings - for API consumers.
- Logs - for the on-call engineer.

Same discipline: provide actionable context, never restate what the code already says; a comment must be one of the keep-list kinds in `doc-standards`.

---

```
Your scope: comments, docstrings, and log statements added or changed by the
diff - are they pulling their weight, or are they lying / stale / redundant /
noisy?

## How to work

For every comment/docstring in the diff, ask:
- Does it still match what the code does right now?
- Is it one of the keep-list kinds in `skills/doc-standards/SKILL.md`, or
  does it just restate WHAT the code already says?
- Would a better name or a test make it unnecessary?

For every log statement in the diff, ask:
- Can an on-call engineer act on this when it fires in production?
- Does it contain PII, tokens, secrets, or anything that shouldn't end up in
  CloudWatch / log aggregators?
- Is the level right for the frequency (info for per-request is noisy; debug
  for production-kept logs is missing)?

Per `skills/doc-standards/SKILL.md`: a comment is kept only if it is one of
the closed keep-list's kinds; every other comment is a finding. Tests and
logs are more honest because they move with the code.

## Signals you should flag

Comments & docs:
- Comment that contradicts actual code behavior (worst kind - actively
  misleads readers).
- Outdated comment referencing a renamed or removed function/variable.
- Any TODO / FIXME / HACK comment, tracked or not (the tracker holds
  deferred work, not the source).
- Comment outside the keep-list kinds in `skills/doc-standards/SKILL.md`,
  including prose on WHAT the code does or a comment explaining a surprise in
  our own code - fix via rename, extract or type, not a comment.
- Lint suppression of a correctness or safety rule - a finding whatever
  comment sits beside it; a style-only suppression is fine.
- Misleading docstring (parameter description doesn't match actual usage,
  return description is wrong).
- Side effects or critical assumptions that only a comment would hold - ask
  for a name, type, test or check, never for more comments.
- WHY comment that is itself the symptom - it reads as a legitimate WHY, but
  the only reason it is needed is an unclear name or structure. Flag the
  restructure, not the comment's wording.

Logging:
- I/O loop without progress logs - a loop of external calls should log a
  counter like `[3/70] item-name`, so whoever watches a slow or stuck run
  sees how far it got and which item it is on.
- Failure logged without the full input that caused it (nobody can reproduce
  from just the error message).
- PII, credentials, tokens, or raw request bodies with sensitive fields
  logged.
- Wrong level: `info` for per-item events inside a hot loop; `debug` for
  events production needs (debug is stripped in prod, so on-call never sees
  them).
- Unstructured log where `LogContext.extendContext()` / structured logging
  conventions are established.
- Log message that assumes the reader already knows what's happening
  ("failed") instead of stating operation + inputs ("failed to fetch
  agreement XYZ for school ABC").
- Error message sent to another system or to on-call that asserts a cause not
  established at that point, or drops the underlying error. Bad: "internal
  integrator failure while forwarding the agreement to the ERP queue". Good:
  "Failed to publish agreement to ERP X queue. Please, retry this integration."

A finding that claims a runtime log is missing or wrong needs a run: the command and the output that showed it, because a runtime claim read off the diff alone is a guess. When no run can execute, keep the finding and label it `unproven (step N)` in the finding's separate label field, because a reader should see which findings are guesses and still get them. Never write that label in its `body`, because `body` is posted verbatim. A claim about comment or doc text needs no run, because the text is the evidence.

## Signals outside your scope
- Comment style / formatting (linter covers it).
- README or external doc drift → out of scope unless the diff touches the doc.
- Silent catches without logging → corner-cases-and-side-effects.
- Test title quality → testing-and-type-design.
- Missing telemetry / metrics → out of scope.
```
