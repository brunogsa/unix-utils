# Merge Review Verdicts

In `/quality-gate` §4.1, the `reviewer` agent combines the legs' findings. Main supplies the available source paths, the number `k` and the only file to write, `<RUN_DIR>/merged-findings.md`.

Use the exact source paths main supplies per [Merge the legs' files](merge-and-verify-verdict.md#merge-and-assemble). Main puts the rendered metrics verdict's tooling problems ahead of your file, holding entries `1` to `k`.

## Scope

- Merge reports only. Never re-review the diff or add findings.
  - A new finding would lack evidence from the legs that reviewed the change.

- Read every source file in full. Skip leg summaries.

- Write only `<RUN_DIR>/merged-findings.md`. Main uses it to assemble the final verdict in CWD.

## Layout

Use the [verdict format](../../write-review-verdict/SKILL.md) with its four-part body and budget. Omit the template header.

- One numbered list, `### k+1.`, `### k+2.`, ..., ordered by severity as that template orders it. With `k` = 0 it starts at `### 1.`.

- Every finding heading carries exactly one lens tag after the severity ordinal and any `[Pre-Existing]` marker:
  - `### N. 🔴 [Important][auto-review] <title>`
  - `### N. 🟢 [Nit][refactor] <title>`
  - `### N. 🟡 [Recommended][test-sdd] <title>`
  - `### N. 🟡 [Recommended][metrics] <title>`
  - `### N. 🟡 [Recommended][scout] <title>`
  - `### N. 🔴 [Important][Pre-Existing][auto-review] <title>`
  - Reason: `/address-verdicts` routes on this tag, so a heading with no tag, or two, is a defect.

- Copy each `test-sdd` finding verbatim except for inserting `[test-sdd]` immediately after its severity tag. Preserve the exact title because `get-test-sdd-dispatch-list.py` matches it.

- Copy each metrics judge finding verbatim, including the `[metrics]` heading and `**Record**:` line.

- Omit the judge file's `## Dismissed records` section. `/quality-gate` §7 reports its count and the judge file path.
  - The merged file lists findings. The judge ruled out the dismissed records.

- A `scout` finding keeps its `[scout]` tag, and its `**Scout task**: #<id>` line stays in the body, at column 0 after a blank line.
  - Reason: main reads that line to delete the task, and the tag must stay `[scout]`, never `[scout #<id>]`, since the apply scripts match tags as an exact set.

- Never copy `scout-classification.md`. Only main reads it, and it is outside the merge sources.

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

Findings duplicate each other when they describe the same defect on overlapping lines in the same file, within or across skills. Combine each group into one finding.

- Keep the higher severity (`Important` > `Recommended` > `Nit`).

- Use [shared ownership](../../prepare-review-context/SKILL.md) to select the owner's tag and keep one four-part body. Preserve distinct evidence for the same defect.

- Tag it `auto-review` when some input behaves differently after the fix, so it needs a RED test from the [TDD chain](../../test-driven-development/SKILL.md).

- Tag it `refactor` when the fix is structure-only.

Merge duplicate `scout` findings into one. If a `scout` finding duplicates another leg's finding, including metrics, merge it into that finding.
Keep every `**Scout task**: #<id>` line so main can still locate each task.

Keep planned-test presence, measured policy violations, completed detector edits, intent and proof findings distinct from code defects. If a metric only supports a code defect, cite it as evidence once.

Copy other findings verbatim, preserving the routing tag and the source tag. Proof findings remain report-only.

The checker below skips `[test-sdd]` findings, which follow test-sdd's own schema.

## Check and return

Request validation of <RUN_DIR>/merged-findings.md from [validate-review-verdict](../../validate-review-verdict/SKILL.md) and save its exit status.

- On exit 1, rewrite only the flagged findings, at most twice, then report any leftovers.

Run [check-doc-format](../../check-doc-format/SKILL.md) on the merged findings file for density, hard-wrap and bullet-gap checks. Save each result. Any violation blocks main's repository write through the doc-standards hook.

- Change only the flagged line's layout. Add a blank line between bullets or split a long bullet into a short bullet and an indented paragraph after a blank line.
  - The "verbatim" rule protects the words used to match titles, keys and tags. Line breaks can change.

- The words stay as the source wrote them, so a hit traces back to the lens that wrote that line.

- When main re-dispatches you with this checker output, repair only the lines it names, the same way.

Return exactly this:

- The path written.
- Per-source input counts.
- Duplicate groups collapsed, each listing every member: `refactor#A + auto-review#B + refactor#C → #N`.
- Total findings absorbed: the sum of n-1 over every group of n.

- Exclusions with their source findings and evidence.
- Output finding count.
- The exit code of `check-finding-bodies.py` and of each prose checker.
