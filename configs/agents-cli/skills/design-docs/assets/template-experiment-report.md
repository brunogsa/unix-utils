<!--

Authoring notes for this experiment report. Read them, then delete this comment block before publishing.

Purpose

- Answer one question with evidence from an eval, an A/B comparison, a spike or a benchmark.

- Record the decision the evidence supports, so an ADR or a change can cite it.

- Give readers enough detail to rerun the experiment and check the numbers months later.

When not to use it

- If you only surveyed sources, use a notes file with a summary and a list of sources.

Best practices

- Write the question and the decision rule before the first run, and never edit them after seeing results.

- If you choose a rule to fit the results, the run cannot test that rule independently.

- If a later round changes the method, document that round in Method and Results. Rewrite Conclusions to account for all rounds.

- Report every number with its count, as in "63% (19 of 30)".

- Include raw data in the appendix or link to a committed file that contains it.

- Readers cannot check the numbers if cleanup removes the only copy of the data in /tmp, a scratchpad or a session transcript.

- Use `doc-standards` for page limits and `doc-sections-standards` for the executive summary, glossary and appendix.

Sources

- Hypothesis, results, verdict and next steps follow [Atlassian's experiment template](https://www.atlassian.com/software/confluence/templates/experiment-plan-and-results).

- Set the decision rule before the run, following [Square](https://developer.squareup.com/blog/why-you-need-an-experimentation-template/)'s advice to "agree on the launch criteria ahead of time".

-->

# Experiment: TODO question in a few words

## Executive summary

TODO: Write this section last. Use at most four short paragraphs of at most four sentences each.
Say what you tested and why it mattered, then give the decision and the numbers behind it. Explain each term on first use.

## Glossary

TODO: List only the terms readers need to understand Method and Results. Sort them alphabetically.

## Question and decision rule

TODO: State the one question this experiment answers and when you ran it.

TODO: Write the hypothesis as "we expect X because Y".

TODO: Give the decision rule you set before the run. State what happens if the result is a win, a loss or inconclusive.

## Method

TODO: Describe what you compared, which inputs you used, how many runs you made and how you judged the results.

TODO: State what you kept the same across runs, such as the commit, the model or the data.

## Results

TODO: Report the numbers you observed without interpreting them. Use a table where possible.

| Measure | Variant A | Variant B | Rule threshold |
|---|---|---|---|
| TODO | TODO | TODO | TODO |

## Conclusions and decision

TODO: Explain what the results mean and which decision follows from the rule.

TODO: Explain what caused the result if the data shows a cause.

## Limitations

TODO: Explain how the sample size, untested inputs and bias in judging the results limit the conclusions.

## Next steps

TODO: List each follow-up separately and name its owner, or write "none".

## Appendix (optional reading)

### How to rerun

TODO: Give the exact commands and the commit or data version they need.

### Raw data

TODO: Include the data for each run summarized in Results. Put it here or in a file committed alongside this report, such as a `.csv` or a `-data.md`.
