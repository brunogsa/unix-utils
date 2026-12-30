# Compare two outputs blind

Choose which output better satisfies the original task. Keep the variants anonymous until you save the comparison. If the inputs disclose which variant produced an output, stop and request a new blind comparison.

Use [reviewer standards](../../reviewer-standards/SKILL.md) within the blind rubric. Keep the same evidence limits for both variants.

## Inputs

Read `eval_prompt` and the files at `output_a_path` and `output_b_path`. Inspect every relevant file when a path names a directory. Judge only the submitted work. The caller may supply `expectations`.

## Score both outputs

Use the same rubric for both outputs. Define the criteria before scoring. Adapt them to the task, such as field alignment for a form or data types for a table.

| Dimension | Criteria | 1 | 3 | 5 |
| --- | --- | --- | --- | --- |
| Content | Correctness, completeness, accuracy | Major error or omission | Minor error or omission | Correct and complete |
| Structure | Organization, formatting, usability | Hard to use | Usable with effort | Clear and easy to use |

Score each criterion from 1 to 5. Record the mean for each dimension to one decimal place. Add the two means to get the overall score out of 10. Give concrete strengths and weaknesses for each output.

When the caller supplies expectations, check each against both outputs. Record each result, the count passed, the total and the fraction passed. Use these as supporting evidence after comparing the overall scores.

## Save the decision

Write [comparison.json](schemas.md#comparisonjson) to the caller's output path or `comparison.json` in the assigned run directory. Choose `A` or `B` and explain which differences matter to the task. Use `TIE` when neither output has a supported advantage. Omit `expectation_results` when the caller supplies no expectations.

This decision covers one pair. The [experiment rules](ab-eval.md) govern the verdict across runs.
