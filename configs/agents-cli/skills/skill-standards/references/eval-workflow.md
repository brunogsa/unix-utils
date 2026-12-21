# Eval / improve workflow

This workflow adapts Anthropic's `skill-creator` plugin to local paths. Read this file only when running an eval loop. You can skip it when writing or lightly editing a SKILL.md.

## Test cases

Write 2 to 3 prompts in the words a user would use. Save them to `evals/evals.json` next to the skill under test.

Use the [eval schemas](schemas.md). Write assertions once the runs start.

Before writing new prompts, search `~/.claude/projects` transcripts with grep for requests that should or should not trigger the skill. See `usage-audit`.

Transcripts show how people actually ask for help. Invented prompts can only approximate their language. Use transcripts for the requests that test when the skill runs under `## Description optimization` too.

## Running and grading

1. **Spawn all runs in the same turn.**
   - For each test case, spawn `agent(subAgent=general-purpose, title=Eval <id> with skill, model=sonnet)` together with `agent(subAgent=general-purpose, title=Eval <id> baseline, model=sonnet)`.
   - Run the baseline without the skill or with its pre-change snapshot. Start it in the same turn as the run with the skill.
   - Both runs use `model=sonnet`. SKILL.md explains why the tests use `sonnet`. Most daily sessions run on Sonnet, so a stronger model would set the wrong standard.

   - Save outputs under `<skill-name>-workspace/iteration-<N>/eval-<id>/{with_skill,without_skill}/run-<N>/outputs/`.

2. **Draft assertions while runs execute.** Give each objective check a descriptive name. Leave subjective judgments about style and tone to the human reviewer.

3. **Record timing immediately.** Copy `total_tokens` and `duration_ms` to each run's `timing.json` as task notifications arrive. Only those notifications contain these values.

4. **Grade each run** with [the grader](../agents/grader.md) in the skill's `agents/` directory. The viewer requires the exact field names `text`/`passed`/`evidence` in `grading.json`.

5. **Combine the results** with `python -m scripts.aggregate_benchmark <workspace>/iteration-N --skill-name <name>`. Run it from this skill's directory so Python can find `scripts.*`.

   [The benchmark aggregator](../scripts/aggregate_benchmark.py) counts a configuration directory only if it contains a `run-N/` subdirectory.

   Include both `summary` and `expectations` in `grading.json` before aggregating. The script reads pass/fail counts from `summary` and silently reports zeros with `expectations` alone.
6. **Launch the viewer** with `python eval-viewer/generate_review.py <workspace>/iteration-N --skill-name "<name>" --benchmark <workspace>/iteration-N/benchmark.json`.
   In headless environments, add `--static <output_path>` and read the downloaded `feedback.json`.
7. **Read `feedback.json`** after the user finishes reviewing. Empty feedback means "fine as-is," so focus on entries with specific complaints.

The [review generator](../eval-viewer/generate_review.py) builds the [viewer](../eval-viewer/viewer.html). For blind comparisons, use the [comparator](../agents/comparator.md) and [analyzer](../agents/analyzer.md).

## Improving the skill

- Address the underlying problem in the feedback.
  A fix tailored to one test case can fail on other prompts.
- Review the transcripts as well as the outputs. Cut instructions that cause unnecessary work.
- Explain why each instruction matters. If an instruction relies on an all-caps MUST, rewrite it to explain the cost of ignoring it.

- If multiple test runs independently recreate the same helper, such as a parsing script, bundle it once in `scripts/`.
  Future runs can reuse that helper.

After improving, rerun all test cases (including baselines) into a new `iteration-<N+1>/` directory and repeat.

## Description optimization

[The eval runner](../scripts/run_eval.py) and [optimization loop](../scripts/run_loop.py) test each request in a fresh `CLAUDE_CONFIG_DIR` and a temporary project. Claude sees only the skill under test.

When Claude sees dozens of descriptions in a noninteractive run, it picks no skills on its own. A zero score then tells you nothing about the description.
The scripts use `ANTHROPIC_API_KEY` if set. Otherwise they copy the subscription OAuth credential from the macOS Keychain or `~/.claude/.credentials.json` into each sandbox.
When `CLAUDE_CONFIG_DIR` is set, Claude reads credentials only from that directory.
Without either source, the scripts report an error and exit to avoid recording a false zero.

1. Search real transcripts first, as described under `## Test cases`. Write ~20 requests. Include requests that should trigger the skill and others that should leave it unused.

2. Review them with the user via [the query editor](../assets/eval_review.html) (open directly, or serve locally) before running anything expensive.
3. From this skill's own directory, run `python -m scripts.run_loop --eval-set <path> --skill-path <path> --model claude-sonnet-5 [--max-iterations N]`.

   The loop splits requests into training and test sets. It rewrites descriptions with `scripts/improve_description.py` and picks the highest *test* score to reward performance on requests the writer didn't see.
4. Apply the resulting `best_description` to the skill's frontmatter once the user signs off.

The loop uses the [description editor](../scripts/improve_description.py) and [report generator](../scripts/generate_report.py).

## Package and validate

`python -m scripts.package_skill <skill-path>` validates frontmatter (via `scripts/quick_validate.py`) and zips the skill folder, excluding `__pycache__`, `node_modules`, and the local `evals/` directory.
