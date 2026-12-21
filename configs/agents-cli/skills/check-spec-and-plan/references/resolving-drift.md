# Resolving spec/plan drift

Load this only when the plan and spec disagree. Report each conflict before editing either document.

1. **List each disagreement.** State what the spec requires, what the plan says and why they conflict.

2. **Present the choices to the user and wait.** Leave both documents unchanged until the user chooses.
   - Update the spec if planning revealed a better approach.
   - Correct the plan if it misread the spec.
   - Add a `**QUESTION:**` marker if the decision remains open.

3. **Apply only the agreed change.** Edit the chosen document and leave surrounding content alone.

An outdated spec can mislead reviewers because the PR description and quality-gate rely on it.

The plan can also be wrong. Asking the user prevents a mistaken plan from changing the intended requirements.
