# Risk section and evidence rendering

Read before writing the risk block or `## Evidences`. Checked by `scripts/check-pr-evidence.sh`, whose `--risk` flag is the gate for this file's first section.

## The risk block

- **CRITICAL: Read the tier stored with the reviewed commit's stamp; never rate it again** -- the `review-risk` skill owns the rating and says where the stamp holds it.
  - Two raters on one commit can disagree, which is the failure that skill exists to prevent.
  - A stamped commit with no stored tier, or a branch with no stamped commit, shows High - the rule is `review-risk`'s.

- **One collapsed block, the first thing under the `## Evidences` heading** -- it costs 1 rendered line, whatever it holds.

- **The summary reads `Risk: <tier>`, in the body's language** -- Low, Medium or High in English; Baixo, Médio or Alto in PT-BR, the same labels `code-review-guide` shows.

- **The body gives the reasons, in plain words** -- what the change touches that earned this tier, never a restatement of the tier.

Shape:

    <details>
    <summary>Risk: Medium</summary>

    Stored invoice totals are rewritten with a new rounding rule, so a wrong round changes money values.

    </details>
