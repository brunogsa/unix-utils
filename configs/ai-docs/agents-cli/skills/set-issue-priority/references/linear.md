# Set issue priority in Linear

Run every call for each workflow step in `../SKILL.md` through the [issue-tracker skill](../../issue-tracker/SKILL.md) with tracker `linear`. This file holds only the rubric-specific mappings.

## Read the issue (step 1)

Run the read operation through the issue-tracker skill, so the rationale accounts for the comments already posted.

## Priority mapping (steps 3-4)

Linear's `priority` is a number: `0=None, 1=Urgent, 2=High, 3=Medium, 4=Low`.

| Rubric level | `priority` |
|---|---|
| Highest | 1 (Urgent) |
| High | 2 |
| Medium | 3 |
| Low | 4 |
| Lowest | 4 (Low) |

- Linear has no Lowest, so Lowest maps to 4 Low; the comment heading carries `Lowest (Linear: Low)`.
- Never use 0 "No priority" for Lowest - it reads as untriaged.

## Post the comment (step 5)

Run the comment operation through the issue-tracker skill with the PT-BR rationale.

## Mark as triaged (step 6)

- Check the issue's team labels, through the issue-tracker skill, for `pre-refined-ai`.
- If it exists, add it to the issue.
- If it does not exist, skip it, because the comment footer already marks the issue as triaged.
- Never create the label without asking the user.

## Verify (step 7)

Run the issue-tracker skill's verify operation for the priority, the comment and the label.

## Batch over a project

- List the project's issues through the issue-tracker skill, including archived ones.
- Default scope is open issues (statusType not completed, canceled, or duplicate), because a comment on a closed issue notifies subscribers without changing any decision.
