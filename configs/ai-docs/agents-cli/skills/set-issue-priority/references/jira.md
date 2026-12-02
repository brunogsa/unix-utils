# Set issue priority in Jira

Use [jira-cli](../../jira-cli/SKILL.md) for each operation. The rubric levels match the Jira priority names Highest, High, Medium, Low and Lowest.

## Read the issue (step 1)

Request the issue summary, description, priority, labels and comment history to ground the decision.

## Confirm priority values (step 3)

Request the instance's available priorities and confirm the selected level exists.

## Set the priority (step 4)

Pass the issue key and selected priority name to the issue update.

## Post the comment (step 5)

Pass the prepared PT-BR rationale and target issue key to the comment operation. Request the posted comment's ID for readback.

## Mark as triaged (step 6)

Add `pre-refined-ai` after posting the rationale. Preserve existing labels when updating the issue.

## Verify (step 7)

Read the priority, labels and posted comment back from the issue.

## Notes

- **Labels are literal.** This Jira accepts colons (`kit1:1`); other instances may reject colons or spaces.

  - If `update` errors on the label, report it and fall back to a hyphenated form rather than silently dropping it.

- **Spikes need a due date** in this project (Tech Spike / Functional Spike). Tech Debt does not.

  - If you set priority on a Spike here and creation/edit fails on `duedate`, that's why.
