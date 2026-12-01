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

Judge every added or edited source comment or docstring before checking format.
Use the diff to identify changed comment text and read full spans as needed.
Unchanged trailing text on an edited code line is outside this pass.
Keep a comment only when you can name its `doc-standards` keep-list kind and
point to the constraint or contract it carries. Check the text against the code.
Use one finding to delete a rejected comment, with any needed rename, type,
extract, test, or check in the same suggestion. A rejected comment has no
formatting finding. Leave untouched comments outside this pass.

## Format the comments that survive

Skip the checker when no changed comment survives. For each file with a kept
changed comment, run once in the reviewed tree (`{repo_root}`), in report mode:

    node ~/.claude/skills/doc-standards/scripts/check-comment-format.js --skip-unknown "./<path>"

Use the actual path relative to the checkout. Exit 0 means no rows for a
supported file or an unsupported language skipped. Exit 1 means findings.
Report a checker error as unavailable for the affected comment, using the
error as evidence. Do not infer a formatting violation from an error.

Compare each row's line or inclusive range with the source. Report it only
when the defect and its fix belong to a kept changed comment. For a range or
gap that involves a rejected or untouched neighboring comment, omit the row
unless the fix is confined to the kept comment. Use `commentable-lines.txt`
to anchor the finding to a changed line within that comment. The checker
runs on the full file since its `--changed-only` uses a different git baseline.

Group a comment's checker rows in one Recommended finding. Give the rule,
checker rows, keep-list reason in plain language, and a targeted fix from
the `doc-standards` formatting reference. Apply selected fixes through the
normal batch fix workflow. Scope each suggestion to its comment and any
immediately adjacent spacing it requires. Describe the edit in prose if
its replacement range includes any non-commentable line. Never run the
file-wide fixer.

## Logging review

For every log statement in the diff, ask:
- Can an on-call engineer act on this when it fires in production?
- Does it contain PII, tokens, secrets, or anything that shouldn't end up in
  CloudWatch / log aggregators?
- Is the level right for the frequency (info for per-request is noisy; debug
  for production-kept logs is missing)?

## Signals you should flag

Comments & docs:
- Comment that contradicts actual code behavior (worst kind - actively
  misleads readers).
- Outdated comment referencing a renamed or removed function/variable.
- Any TODO / FIXME / HACK comment (Comment & Documentation Checklist).
- Comment that restates the code or explains a surprise a name, type, or test
  can resolve.
- Misleading docstring (parameter description doesn't match actual usage,
  return description is wrong).
- Side effects or critical assumptions that only a comment would hold - ask
  for a name, type, test or check, never for more comments.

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

A finding that claims a runtime log is missing or wrong needs the command and output that showed it.
Use supplied proof in local review. When proof is unavailable, keep the finding and record
`unproven_step` in its separate field. A claim about comment or doc text uses the text as evidence.

## Signals outside your scope
- Suppression of a correctness or safety check → ai-slop. Leave its removal
  to that suppression finding.
- README or external doc drift → out of scope unless the diff touches the doc.
- Silent catches without logging → corner-cases-and-side-effects.
- Test title quality → testing-and-type-design.
- Missing telemetry / metrics → out of scope.
```
