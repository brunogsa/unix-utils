# Merge Review Verdicts

Rules for the `reviewer` agent that `/quality-gate` §4.1 dispatches to fold the legs' findings into one file. Main hands over the source paths that exist, the number `k`, and the one path to write, `<RUN_DIR>/merged-findings.md`.

Use the exact source paths main supplies per [Merge the legs' files](merge-and-verify-verdict.md#merge-and-assemble). Main puts the rendered metrics verdict's tooling problems ahead of your file, holding entries `1` to `k`.

## Scope

- You merge reports only - never re-review the diff, and never add a finding of your own.
  - Reason: the legs already did the review, so a finding that appears only here has no evidence behind it.

- Read every source file in full, never a leg's return summary.

- Write only `<RUN_DIR>/merged-findings.md`. Main assembles the final verdict from it, so never write the merged path in CWD.

## Layout

Write the file in the layout of [verdict format](../../write-review-verdict/SKILL.md): same four-part body, same budget. Skip the template's header: main puts the metrics tooling problems first.

- One numbered list, `### k+1.`, `### k+2.`, ... in that order, ordered by severity as that template orders it. With `k` = 0 it starts at `### 1.`.

- Every finding heading carries exactly one lens tag after the severity ordinal and any `[Pre-Existing]` marker:
  - `### N. 🔴 [Important][auto-review] <title>`
  - `### N. 🟢 [Nit][refactor] <title>`
  - `### N. 🟡 [Recommended][test-sdd] <title>`
  - `### N. 🟡 [Recommended][metrics] <title>`
  - `### N. 🟡 [Recommended][scout] <title>`
  - `### N. 🔴 [Important][Pre-Existing][auto-review] <title>`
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

- Use `[auto-review]` for a behavior fix and `[refactor]` for a structure-only fix. Preserve the source tag after that route. Add `[agents-md-review]` to instruction review findings. Use `[auto-review][proof-review]` for report-only proof findings.

- Keep every other tag the source heading had after the lens tag. Place `[Pre-Existing]` immediately after severity.

- Every code finding's body opens with its **Anchor** line, `**Anchor**: <full 40-hex SHA> <path>:<start>-<end> <LEFT|RIGHT>`, pinned to `Reviewed commit` in `<RUN_DIR>/stamp.md`.
  - Copy a leg's Anchor line verbatim. When a leg wrote none, build it from that leg's primary site and the stamp's SHA.
  - A collapsed duplicate keeps the owner's Anchor line. The other members' sites go to `**Sites file**`.
  - Metrics, `[test-sdd]`, `[Intent]`, proof-review and verification-evidence findings take no Anchor line.

- Under `## Findings`, count inputs per source, duplicates absorbed, exclusions, and findings written.

## Exclusions

Apply before deduplication.

- Exclude historical base references when confirmation verifies the parent merged and the PR targets the default branch. Keep findings where the reference still directs readers to the wrong diff or action.

## Duplicates

A duplicate is the same defect at overlapping lines of the same file, across or within skills. Collapse each into one finding:

- Keep the higher severity (`Important` > `Recommended` > `Nit`).

- Use [shared ownership](../../prepare-review-context/SKILL.md) to select the owner's tag and keep one four-part body. Preserve distinct evidence for the same defect.

- Tag it `auto-review` when the fix changes behavior, meaning some input behaves differently before and after, so it needs a RED test from `tdd-coder`.

- Tag it `refactor` when the fix is structure-only.

A `scout` finding that duplicates a finding from any other leg, metrics included, collapses into that finding, and two `scout` findings that duplicate each other collapse into one. The absorbing finding keeps every `**Scout task**: #<id>` line of what it absorbed, so main can still find each id.

Keep planned-test presence, measured policy violations, completed detector edits, intent and proof findings distinct from code defects. If a metric only supports a code defect, cite it as evidence once.

Copy other findings verbatim, preserving the routing tag and the source tag. Proof findings remain report-only.

The checker below skips `[test-sdd]` findings, because they follow test-sdd's own schema instead of the review-comment layout.

## Check and return

Request validation of <RUN_DIR>/merged-findings.md from [validate-review-verdict](../../validate-review-verdict/SKILL.md) and save its exit status.

- On exit 1, rewrite only the flagged findings, at most twice, then report any leftovers.

Main writes the merged verdict into a repo file, where the doc-standards prose hook blocks it on any hit, so it must also pass:

Call [check-doc-format](../../check-doc-format/SKILL.md) with the merged findings file for density, hard-wrap and bullet-gap checks. Retain each result.

- Repair each flagged line by layout only: a blank line between bullets, or an over-cap bullet split into a short bullet plus an indented paragraph after a blank line.
  - Reason: "verbatim" above guards the words that titles, keys and tags match on, never the line breaks.

- The words stay as the source wrote them, so a hit traces back to the lens that wrote that line.

- When main re-dispatches you with this checker output, repair only the lines it names, the same way.

Return exactly this:

- The path written.
- Per-source input counts.
- Duplicate groups collapsed, each listing every member: `refactor#A + auto-review#B + refactor#C → #N`.
- Total findings absorbed: a group of n findings collapsed into one absorbs n-1, so sum n-1 over all groups.

- Exclusions with their source findings and evidence.
- Output finding count.
- The exit code of `check-finding-bodies.py` and of each prose checker.
