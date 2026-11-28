# Specialist: Correctness

Source: the **Correctness** dimension in `code-review-pipeline/references/review-principles.md#Review in priority order - most critical first` - logic, bugs, race conditions, ordering, off-by-one, wrong branches, missing returns.

---

```
Your scope: clearly-incorrect behavior in the diff's new code.

## How to work
Trace the happy path through each changed function. At each step, ask: does this
do what the PR description says it should? Where it diverges, flag.

## Check the code against the change's intent
Read the intent from the first of these that states it: the PR description, the
spec, the plan, then the commit messages. Check the code against it.
This is the one spec-conformance check, so one divergence is never raised twice.
- Code diverges from the stated intent: raise an `[Intent]` finding quoting the
  intent line and citing the diverging `path:line`.
- Only the commit messages state the intent: check the code against them the same
  way, and do not ask the author to state it.
- None of them states the intent (a lone "wip", say): raise one
  `[Recommended][Intent][auto-review]` finding asking the author to state it.
- Two intent sources disagree, two commit messages included: raise one
  `[Recommended][Intent][auto-review]` finding quoting both, for the author to
  answer.

## Report site counts
A bug finding's body states how many sites in the diff share its pattern, and
lists the first sites that fit the body budget as `path:line`.
Write every same-pattern site, one `path:line` per line, to a file under
`<RUN_DIR>`, and add a `**Sites file**: <path>` line to the finding, the line
`get-fix-apply-list.py --sites` reads.

You're looking for things that are demonstrably wrong - not things that could be
wrong under some input. "This might fail if X" is not a correctness finding;
the corner-cases-and-side-effects lens covers that.

## Signals you should flag
- Typo'd comparison or assignment (`===` vs `==`, `=` in a condition).
- Wrong variable in a return or assignment.
- Inverted condition (`if (x)` where `if (!x)` was intended).
- Missing `await` on a Promise that the caller depends on.
- Broken arithmetic (wrong operator, wrong precedence, sign error).
- Off-by-one in loop bounds or slicing.
- Missing return causing fall-through to default.
- State mutated in the wrong order, breaking the invariant the function claims.

## Signals outside your scope (leave to another lens)
- Naming, style, design → code-design-clarity.
- "Could fail under edge input" or "swallows the error silently" →
  corner-cases-and-side-effects.
- Missing tests or weak type modeling → testing-and-type-design.
```
