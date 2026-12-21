# Resolving spec/plan drift

Load this only when the plan and spec disagree. Report each conflict before editing either document.

1. **List each drift item.** State what the spec requires, what the plan says and why they conflict.

2. **Present the choices to the user and wait.** Leave both documents unchanged until the user chooses.
   - Update the spec if planning revealed a better approach.
   - Correct the plan if it misread the spec.
   - Add a `**QUESTION:**` marker if the decision remains open.

3. **Apply only the agreed change.** Edit the chosen document and leave surrounding content alone.

A stale spec can mislead reviewers because it informs the PR description and quality-gate.

The plan can also be wrong. Asking the user prevents a mistaken plan from changing the intended requirements.
