# address-verdicts design rationale

Read this rationale only when checking whether a rule in `SKILL.md` still applies. It adds no constraints.

## Why dispatches target about 10 units

In 90% of runs, the `refactor` agent uses at most 44 assistant turns. With 30-50 findings, it can run out of turns before finishing.

## Why the refactor lens keeps its own agent

The refactor agent refuses code edits that change behavior.

A correctness fix needs a test first and a verified RED commit from the TDD chain. The refusal catches a "simplification" that changes behavior.

## Why a prose-covering test-sdd finding is never written

The [dispatch rules](../../dispatch-and-verify-agent/SKILL.md) exclude prose from TDD even when the approved plan names a test.

## Why TDD batches keep independent commits

If the agent runs out of turns mid-batch, the next run needs a record of where it stopped.

Running RED and GREEN once per batch saves runner startups. Separate commits show which tests and findings each patch addresses, even when several lenses found the same defect.

## Why skipping beats guessing

The human can reopen a skipped finding with `AI!:` or `AI:`. A wrong guess creates a commit nobody requested.

## Why newest-by-modification-time and a mandatory recap

The branch in `review_<lens>_<branch>_YYYY-MM-DD_HH:MM.md` sorts before the timestamp, so filename order can differ from chronological order.

A bare finding id in the closing report forces the human to open the verdict file to learn what was decided.

## Why two marks per finding

The heading `[Done]` prefix and the body `APPLIED`/`SKIPPED` line do different jobs.

- A rerun skips completed fixes by their heading marker, and `grep` can count them. The heading alone cannot explain a skip.
- The body records the outcome and evidence. Later runs use `^SKIPPED \(` and `^INVALID \(` to exclude skips and invalid findings.

The file records which fixes went in and which did not.

## Why annotate as each batch returns

If the session ends mid-run, completed batches still have an accurate record.

## Why marked mode selects only `[AI!]` findings, with no fallback

Marked mode commits, pushes, and merges across a whole stack, so each finding it touches must be one the human read and chose.

An `all` fallback would push unread findings to every PR in the stack.

## Why a skipped finding loses its selection mark

Writing the `SKIPPED` line removes the selection mark. Later runs exclude the finding to avoid recording the same decision twice.

The human writes a new `AI!:` or `AI:` mark to reopen the finding. Keeping the outcome line preserves the previous decision for the superseding record.

## Why an `[AI!: <message>]` note wins over the finding's own fix

The reviewer wrote the finding without the human's context, and the note is the human's answer after reading it.

The note stays in the body after `[Done]` replaces the tag, so readers can see why the fix differs from the reviewer's suggestion.

## Why marked mode reads only `review_quality-gate_*` files

Each quality-gate file combines one branch's reviews. A standalone file can contain older versions of the same findings.

## Why a stop covers a subtree

Sibling branches share only the clean parent, so they can continue. Descendants would lack the fixes from the stopped branch.

## Why the tree includes ancestors

A stopped run leaves pushed fixes, now `[Done]`, on the branches below the stop.

A re-run starting at the lowest still-marked branch would never merge them forward, and would report clean.

## Why the CI watch keys on the pushed SHA

A PR's check list can lag behind a push. A watch started immediately can mistake passing checks on the previous commit for the new result.

`gh run list --commit <sha>` names only runs for the pushed commit, so no earlier run can stand in.

## Why merge forward, never rebase

A rebase rewrites every upper branch, so each push becomes a force-push and review threads lose their anchors.

A merge commit keeps pushed history intact and needs no force.

## Why CI is watched only on PRs its gate triggers on

A workflow scoped to `pull_request: branches: [main]` never runs the full gate on a PR into another stack branch.

A watch could mistake passing results from unrelated checks for a passing gate.

## Why one tasklist entry per branch and lens in marked mode

The one-entry-per-lens rule assumes one branch. A stack applies each lens once per branch, so separate entries keep the tasklist in execution order.

## Why every question is asked before the first checkout

A question mid-run can block work after lower branches have already been pushed. Asking all questions up front lets the run proceed unattended after one reply.

## Why any failure stops the whole chain

When an upper branch merges a lower branch with failing checks, it inherits the failure. Each later push spreads it to another PR.

Stopping on the failing branch leaves one place to fix, with nothing above it touched.

## Why a blank line precedes outcomes

Without a blank line, the prose checker reads the outcome as a continuation of the previous paragraph.

## Why the full test run happens once, at the end of §6

The [TDD cycle](../../test-driven-development/SKILL.md) checks individual cases. A regression outside the batch can still escape those checks.

One run after the last batch covers the combined changes. Quality-gate handles that run when it also verifies integration suites on final HEAD.

Marked mode already validates each branch and watches CI, so it needs no second run.

Report failures without fixing them. A fix at this point would come after the annotations and have no corresponding finding.
