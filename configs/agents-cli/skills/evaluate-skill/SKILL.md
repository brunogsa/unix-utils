---
name: evaluate-skill
description: "Run skill evals to diagnose missed triggers, grade outputs, compare variants or improve a description. Writes local results and recommends changes."
---

# Evaluate a skill

The [flowchart](assets/flowchart.md) is for human readers. Never load it into model context.

Apply [reviewer standards](../reviewer-standards/SKILL.md) to grading. Follow [shared dispatch](../dispatch-and-verify-agents/SKILL.md) to send applicable reviewer and masking instructions in each grader's first message, separate from the prompt and evidence.

## 1. Choose the test

Identify the target skill, client and question. Ask for missing inputs. With `--auto`, use setup defaults, report an error for missing inputs without defaults and let a fresh AI judge make the remaining decisions.

Run commands from this skill's directory. Keep results in a separate workspace for each target. Report the operation, client, model, counts, evidence paths and limits. Missing evidence, unsupported operations and failed runs never count as passes.

- **Missed or unwanted trigger.** Test the current description before rewriting it. Follow [Claude Code evaluation](references/claude-code.md) to check selection or optimize the description. Return the results or a proposed description.

- **Ignored instruction or poor output.** Grade existing runs in step 3. For new runs, start at step 2.

- **Blind comparison.** Follow [A/B evaluations](references/ab-eval.md) before collecting evidence. Compare existing outputs in step 4 or generate fresh pairs in step 2.

Codex can grade artifacts, compare outputs, aggregate results and generate reports. Live Codex trigger testing and description optimization remain unsupported. A different client's score cannot establish whether Codex selects a skill.

## 2. Collect paired outputs

Find real requests in the user's local transcripts before drafting prompts. Use two or three examples in the user's words. Save them under the target skill's `evals/evals.json` using the [evaluation schemas](references/schemas.md).

For each case, dispatch two fresh general-purpose agents together. Give one the current skill and the other its previous version or no skill. Keep inputs, model and effort identical. Require a strict operating system sandbox for headless runs. For Claude Code, use the [reference model and launch settings](references/claude-code.md). Record the actual settings so other runs can reproduce the comparison.

Start all pairs in the same turn when capacity permits. Give each run its own directory under `<skill-name>-workspace/iteration-<N>/eval-<id>/{with_skill,without_skill}/run-<N>/`. Save the transcript and put generated files in `outputs/`.

Write `eval-<id>/eval_metadata.json` for each case. Use the case's numeric `id` as `eval_id` and copy its exact `prompt` so the viewer can match both runs to the request.

While runs execute, name the objective assertions. Reserve style and tone for the reviewer. Capture each completion notification immediately. Save `total_tokens`, `duration_ms` and the duration in seconds as `total_duration_seconds` in `timing.json`. Flag unavailable measurements.

For blind comparisons, continue to step 4. Otherwise grade the outputs and skip step 4.

## 3. Grade and review

Give each fresh reviewer the [grader prompt](references/grader.md), assertions, transcript and outputs. Save each verdict as `grading.json` beside `outputs/`. Check [field names](references/schemas.md) before combining results. If the totals contradict individual grades or a verdict contradicts its evidence, stop and request a corrected grade. Never count a contradiction as a pass.

The [aggregator](scripts/aggregate_benchmark.py) needs numbered run directories and counts in `summary`. The [review generator](scripts/generate_review.py) fills the [viewer template](assets/viewer.html) using `expectations` with `text`, `passed` and `evidence`. Verify that every expected run appears in the benchmark.

```bash
python3 -m scripts.aggregate_benchmark <iteration> --skill-name <name>
python3 scripts/generate_review.py <iteration> --skill-name <name> --benchmark <iteration>/benchmark.json
```

For headless review, append `--static <viewer.html>` to the second command. Ask the reviewer to check "I reviewed this output" for each run and submit the review. With `--auto`, skip the viewer and collect a judgment for every run from the AI judge.

Match entries in the saved or downloaded `feedback.json` to every expected `run_id`. A missing entry or a missing or false `reviewed` flag leaves that run pending. Only `reviewed: true` with blank `feedback` means acceptance. Keep the review open until submission covers all runs.

## 4. Compare anonymously

Give a fresh reviewer the [comparator prompt](references/comparator.md), task and anonymous outputs. Save `comparison.json`. Reveal the variants only after the verdict. Give another reviewer the [analyzer prompt](references/analyzer.md), verdict, variants and transcripts to explain the result in `analysis.json`. Report ties and noise under the A/B rules.

## 5. Recommend changes

For either review, inspect transcripts alongside outputs. Identify what caused the failure across prompts. Recommend cutting unnecessary steps, explaining the consequence of ignoring a rule or bundling a helper that several runs recreated.

Keep proposed edits separate until authorized. Use [skill standards](../skill-standards/SKILL.md) for edits. After each change, repeat all cases and baselines in a new iteration directory to check for regressions.

For maintenance, inspect the [helper modules](scripts/), [type checker configuration](scripts/pyrightconfig.json) and [tests](scripts/tests/). These tools adapt Anthropic's `skill-creator`. Preserve local fixes when reviewing upstream changes.
