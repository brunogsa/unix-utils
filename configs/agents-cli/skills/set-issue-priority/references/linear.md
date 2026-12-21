# Set issue priority in Linear

Use the [issue-tracker skill](../../issue-tracker/SKILL.md) with tracker `linear` for every call in `../SKILL.md`. This reference maps rubric levels to Linear values.

## Read the issue (step 1)

Run the read operation through the issue-tracker skill, so the rationale accounts for the comments already posted.

## Priority mapping (steps 3-4)

Set Linear's `priority` using the numeric scale `0=None, 1=Urgent, 2=High, 3=Medium, 4=Low`.

| Rubric level | `priority` |
|---|---|
| Highest | 1 (Urgent) |
| High | 2 |
| Medium | 3 |
| Low | 4 |
| Lowest | 4 (Low) |

- Linear has no Lowest. Set priority to 4 (Low) and use `Lowest (Linear: Low)` in the comment heading.
- Never use 0 "No priority" for Lowest. It leaves the issue looking untriaged.

## Post the comment (step 5)

Run the comment operation through the issue-tracker skill with the PT-BR rationale.

## Mark as triaged (step 6)

- Use the issue-tracker skill to check whether the issue's team has the label `pre-refined-ai`.
- If it exists, add it to the issue.
- If it does not exist, skip it, because the comment footer already marks the issue as triaged.
- Never create the label without asking the user.

## Verify (step 7)

Run the issue-tracker skill's verify operation for the priority, the comment and the label.

## Batch over a project

- List the project's issues through the issue-tracker skill, including archived ones.
- By default, triage only open issues (statusType excludes completed, canceled, and duplicate). A comment on a closed issue notifies subscribers without changing any decision.
