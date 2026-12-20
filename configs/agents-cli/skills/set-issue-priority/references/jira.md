# Set issue priority in Jira

Run every call for each workflow step in `../SKILL.md` through the [issue-tracker skill](../../issue-tracker/SKILL.md) with tracker `jira`. This file holds only the rubric-specific mappings. The rubric levels match the Jira priority names Highest, High, Medium, Low and Lowest.

## Read the issue (step 1)

Run the read operation through the issue-tracker skill, so the rationale accounts for the summary, description, priority, labels and comments.

## Confirm priority values (step 3)

Confirm the instance's available priorities include the selected level.

## Set the priority (step 4)

Run the update operation through the issue-tracker skill with the selected priority name.

## Post the comment (step 5)

Run the comment operation through the issue-tracker skill with the PT-BR rationale.

## Mark as triaged (step 6)

Add `pre-refined-ai` through the issue-tracker skill's update operation, after posting the rationale.

## Verify (step 7)

Run the issue-tracker skill's verify operation for the priority, labels and posted comment.

## Notes

- **Labels are literal.** This Jira accepts colons (`kit1:1`); other instances may reject colons or spaces.

  - If `update` errors on the label, report it and fall back to a hyphenated form rather than silently dropping it.

- **Spikes need a due date** in this project (Tech Spike / Functional Spike). Tech Debt does not.

  - If you set priority on a Spike here and creation/edit fails on `duedate`, that's why.
