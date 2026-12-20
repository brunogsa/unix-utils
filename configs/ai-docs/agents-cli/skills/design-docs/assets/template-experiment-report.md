<!--

Authoring notes for this experiment report. Read them, then delete this comment block before publishing.

Purpose:

- Answer one question with evidence from a run: an eval, an A/B comparison, a spike or a benchmark.

- Record the decision the evidence supports, so an ADR or a change can cite it.

- Let a reader months later rerun the experiment and check the numbers.

When not to use it:

- A survey of sources with no run of your own. A notes file with a summary and a sources list fits better.

Best practices:

- Write the question and the decision rule before the first run, and never edit them after seeing results.

- A rule chosen after the data fits that data, so the experiment proves nothing.

- If a later round changes the method, add it to Method and Results and rewrite Conclusions, so every conclusion covers every round.

- Report every number with its count, as in "63% (19 of 30)".

- Keep the report self-contained: its raw data sits inline in the appendix or in a committed file it links.

- Data left only in /tmp, a scratchpad or a session transcript is gone when they are cleaned, so no reader can recheck the numbers.

- Follow doc-sections-standards for the executive summary, glossary, length and appendix.

Sources:

- Hypothesis, results, verdict and next steps follow [Atlassian's experiment template](https://www.atlassian.com/software/confluence/templates/experiment-plan-and-results).

- The decision rule fixed before the run follows [Square](https://developer.squareup.com/blog/why-you-need-an-experimentation-template/): "agree on the launch criteria ahead of time".

-->

# Experiment: TODO question in a few words

## Executive summary

TODO: At most four short paragraphs of at most four sentences each, written last. Say what was tested and why it mattered, then the decision and the numbers behind it. Explain each term on first use.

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

TODO: what this experiment cannot tell you: sample size, inputs it did not cover, and judge bias.

## Next steps

TODO: one item per follow-up, each with its owner, or "none".

## Appendix (optional reading)

### How to rerun

TODO: the exact commands and the commit or data version they need.

### Raw data

TODO: the per-run data the Results summarize, inline here or in a committed file beside this report, such as a `.csv` or a `-data.md`.
