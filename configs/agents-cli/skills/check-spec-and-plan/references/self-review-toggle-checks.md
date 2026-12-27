# Self-review toggle checks - what each one means and what blocks

## Every line traces to an AC (toggle)

When enabled, include this check in the assigned plan review with the public plan and any paired public spec.

For each implementation detail, identify the acceptance criterion (AC) or requirement in the spec that justifies it. Without a spec, use the plan's task acceptance criteria.

List every item you cannot justify, except `[Clarify]` tasks. An empty list passes. Otherwise block approval until each item has a supporting AC or the author removes it.

## Right-sized plan (toggle)

When enabled, include the user's request in that same plan review with the public plan and any paired public spec. Check for unnecessary work and the simplest design meeting every AC.

Report findings without blocking approval, even when the toggle is "yes".
