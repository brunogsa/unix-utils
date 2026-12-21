# Self-review toggle checks - what each one means and what blocks

## Every line traces to an AC (toggle)

Dispatch `agent(subAgent=plan-reviewer, title=Judge machinery-to-AC traceability)` with the plan and any paired spec.

Trace each implementation detail to a spec AC or requirement. For a plan-only run, use the plan's task acceptance criteria.

List untraceable items except `[Clarify]` tasks. An empty list passes. Otherwise block approval until each item has a supporting AC or the author removes it.

## Right-sized plan (toggle)

Dispatch `agent(subAgent=plan-reviewer, title=Judge spec/plan simplicity)` with the user's request, spec and plan. Check for unnecessary work and the simplest design meeting every AC.

Report findings without blocking approval, even when the toggle is "yes".
