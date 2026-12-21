<!--

Authoring notes for this experiment report. Read them, then delete this comment block before publishing.

Purpose:

- Answer one question with evidence from an eval, an A/B comparison, a spike or a benchmark.

- Record the decision the evidence supports, so an ADR or a change can cite it.

- Give readers enough detail to rerun the experiment and check the numbers months later.

When not to use it:

- If you only surveyed sources, use a notes file with a summary and a list of sources.

Best practices:

- Write the question and the decision rule before the first run, and never edit them after seeing results.

- If you choose a rule to fit the results, the run cannot test that rule independently.

- If a later round changes the method, document that round in Method and Results. Rewrite Conclusions to account for all rounds.

- Report every number with its count, as in "63% (19 of 30)".

- Include raw data in the appendix or link to a committed file that contains it.

- Readers cannot check the numbers if cleanup removes the only copy of the data in /tmp, a scratchpad or a session transcript.

- Follow doc-sections-standards for the executive summary, glossary, length and appendix.

Sources:

- Hypothesis, results, verdict and next steps follow [Atlassian's experiment template](https://www.atlassian.com/software/confluence/templates/experiment-plan-and-results).

- The decision rule fixed before the run follows [Square](https://developer.squareup.com/blog/why-you-need-an-experimentation-template/): "agree on the launch criteria ahead of time".

-->

# Experiment: TODO question in a few words

## Executive summary

TODO: Write this section last. Use at most four short paragraphs of at most four sentences each.
Say what you tested and why it mattered, then give the decision and the numbers behind it. Explain each term on first use.

## Glossary

TODO: only terms the reader needs to follow Method and Results, sorted alphabetically.

## Question and decision rule

TODO: the one question this experiment answers, and when it ran.

TODO: the hypothesis, as "we expect X because Y".

TODO: the decision rule fixed before the run. State what happens if the result is a win, a loss, or inconclusive.

## Method

TODO: what was compared, on which inputs, how many runs, and how results were judged.

TODO: what was held fixed, such as the commit, the model or the data.

## Results

TODO: the observed numbers, without interpretation, as a table where possible.

| Measure | Variant A | Variant B | Rule threshold |
|---|---|---|---|
| TODO | TODO | TODO | TODO |

## Conclusions and decision

TODO: what the results mean, and the decision the rule gives.

TODO: the cause behind the result, if the data shows one.

## Limitations

TODO: explain how sample size, untested inputs and judge bias limit the conclusions.

## Next steps

TODO: one item per follow-up, each with its owner, or "none".

## Appendix (optional reading)

### How to rerun

TODO: the exact commands and the commit or data version they need.

### Raw data

TODO: the per-run data the Results summarize, inline here or in a committed file beside this report, such as a `.csv` or a `-data.md`.
