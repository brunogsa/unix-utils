# Merge Review Verdicts

Rules for the `reviewer` agent that `/quality-gate` §4.1 dispatches to fold the legs' findings into one file. Main hands over the source paths that exist, the number `k`, and the one path to write, `<RUN_DIR>/merged-findings.md`.

Use the exact source paths main supplies per [Merge the legs' files](merge-and-verify-verdict.md#merge-and-assemble). Main puts the rendered metrics verdict's tooling problems ahead of your file, holding entries `1` to `k`.

## Scope

- You merge reports only - never re-review the diff, and never add a finding of your own.
  - Reason: the legs already did the review, so a finding that appears only here has no evidence behind it.

- Read every source file in full, never a leg's return summary.

- Write only `<RUN_DIR>/merged-findings.md`. Main assembles the final verdict from it, so never write the merged path in CWD.

## Layout

Write the file in the layout of [`local-review-template.md`](../../code-review-pipeline/references/local-review-template.md): same four-part body, same budget. Skip the template's header: main puts the metrics tooling problems first.

- One numbered list, `### k+1.`, `### k+2.`, ... in that order, ordered by severity as that template orders it. With `k` = 0 it starts at `### 1.`.

- Every finding heading carries exactly one lens tag right after the severity ordinal:
  - `### N. 🔴 [Important][auto-review] <title>`
  - `### N. 🟢 [Nit][refactor] <title>`
  - `### N. 🟡 [Recommended][test-sdd] <title>`
  - `### N. 🟡 [Recommended][metrics] <title>`
  - `### N. 🟡 [Recommended][scout] <title>`
  - Reason: `/address-verdicts` routes on this tag, so a heading with no tag, or two, is a defect.

- A `test-sdd` finding is copied verbatim with `[test-sdd]` inserted right after its severity tag. Keep its title word for word: `get-test-sdd-dispatch-list.py` keys on it.

- A metrics judge finding is copied verbatim; its heading already reads `🟡 [Recommended][metrics]`, or the farol and tag of its own severity, and its `**Record**:` line stays word for word.

- Never copy the judge file's `## Dismissed records` section: `/quality-gate` §7 reports its count and the judge file path.
  - Reason: the human reads the merged file for findings, and a dismissal is a record the judge ruled no finding.

- A `scout` finding keeps its `[scout]` tag, and its `**Scout task**: #<id>` line stays in the body, at column 0 after a blank line.
  - Reason: main reads that line to delete the task, and the tag must stay `[scout]`, never `[scout #<id>]`, since the apply scripts match tags as an exact set.

- Never copy `scout-classification.md`: it is not a source, and only main reads it.

- A `detector-edits.md` finding is copied verbatim, `### N. [Done]🟡 [Recommended][metrics] <title>`, keeping its `[Done]` mark ahead of the severity and its commit SHA.

- Findings from `intent-context.md` keep their title, body, severity, `[auto-review]` and `[Intent]` tags. Count them separately from code findings.

- An `agents-md-compliance` or `verification-evidence` finding takes `[auto-review]` when its fix changes behavior and `[refactor]` when the fix is structure-only, the same test as Duplicates below.
  - Its leg name stays as an extra tag after the lens tag: `### N. 🟡 [Recommended][auto-review][agents-md-compliance] <title>`.
  - Reason: neither leg name is one of the five lens tags, so without this rule the merge agent guesses a tag, or the heading-tag check fails.

- Keep every other tag the source heading had, with the lens tag right after the severity and before any of them: `### N. 🟢 [Nit][refactor][LINTER GAP] <title>`.

- Start the file with one line of counts under a `## Findings` heading: findings taken from each source, findings absorbed by duplicate groups, findings written.

## Duplicates

A duplicate is the same defect at overlapping lines of the same file, across the `refactor` and `auto-review` lenses or within one. Collapse each into one finding:

- Keep the higher severity (`Important` > `Recommended` > `Nit`).

- Keep one body in the four-part layout - pick the clearer one, never concatenate two.

- Tag it `auto-review` when the fix changes behavior, meaning some input behaves differently before and after, so it needs a RED test from `tdd-coder`.

- Tag it `refactor` when the fix is structure-only.

A `scout` finding that duplicates a finding from any other leg, metrics included, collapses into that finding, and two `scout` findings that duplicate each other collapse into one. The absorbing finding keeps every `**Scout task**: #<id>` line of what it absorbed, so main can still find each id.

Apart from that scout rule, a `test-sdd`, metrics judge or detector-edit finding never collapses into another, even at the same lines. Keep the intent-context finding separate from code findings.

Everything that is not a duplicate is copied verbatim, with its source lens as its tag, or for an `agents-md-compliance` or `verification-evidence` finding the lens tag the rule above assigns.

The checker below skips `[test-sdd]` findings, because they follow test-sdd's own schema instead of the review-comment layout.

## Check and return

After writing, run:

```bash
python3 ~/.claude/skills/code-review-pipeline/scripts/check-finding-bodies.py <RUN_DIR>/merged-findings.md
```

- On exit 1, rewrite only the flagged findings, at most twice, then report any leftovers.

Main writes the merged verdict into a repo file, where the doc-standards prose hook blocks it on any hit, so it must also pass:

```bash
~/.claude/skills/doc-standards/scripts/check-density.sh <RUN_DIR>/merged-findings.md
~/.claude/skills/doc-standards/scripts/check-hard-wrap.py <RUN_DIR>/merged-findings.md
~/.claude/skills/doc-standards/scripts/check-bullet-gap.py <RUN_DIR>/merged-findings.md
```

- Repair each flagged line by layout only: a blank line between bullets, or an over-cap bullet split into a short bullet plus an indented paragraph after a blank line.
  - Reason: "verbatim" above guards the words that titles, keys and tags match on, never the line breaks.

- The words stay as the source wrote them, so a hit traces back to the lens that wrote that line.

- When main re-dispatches you with this checker output, repair only the lines it names, the same way.

Return exactly this:

- The path written.
- Per-source input counts.
- Duplicate groups collapsed, each listing every member: `refactor#A + auto-review#B + refactor#C → #N`.
- Total findings absorbed: a group of n findings collapsed into one absorbs n-1, so sum n-1 over all groups.
- Output finding count.
- The exit code of `check-finding-bodies.py` and of each prose checker.
