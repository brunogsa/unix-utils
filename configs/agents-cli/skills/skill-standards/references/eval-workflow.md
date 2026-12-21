# Eval / improve workflow

This workflow adapts Anthropic's `skill-creator` plugin to local paths. Read this file only when running an eval loop. You can skip it when writing or lightly editing a SKILL.md.

## Test cases

Write 2 to 3 prompts in the words a user would use. Save them to `evals/evals.json` next to the skill under test.
Wait until the runs start to write assertions.
See `references/schemas.md` for the schema.

Before writing new prompts, search `~/.claude/projects` transcripts with grep for requests that should or should not trigger the skill. See `usage-audit`.
Transcripts show how people use the skill. Invented prompts can only approximate that usage. Use transcripts for trigger-eval queries under `## Description optimization` too.

## Running and grading

1. **Spawn all runs in the same turn.**
   - For each test case, spawn `agent(subAgent=general-purpose, title=Eval <id> with skill, model=sonnet)` together with `agent(subAgent=general-purpose, title=Eval <id> baseline, model=sonnet)`.
   - Run the baseline without the skill or with its pre-change snapshot. Start it in the same turn as the run with the skill.
   - Both runs use `model=sonnet`. SKILL.md explains why "Skill evals target `sonnet`". Most daily sessions run on Sonnet, so a stronger model would set the wrong standard.

   - Save outputs under `<skill-name>-workspace/iteration-<N>/eval-<id>/{with_skill,without_skill}/run-<N>/outputs/`.

2. **Draft assertions while runs execute.** Give each objective check a descriptive name. Leave subjective judgments about style and tone to the human reviewer.

3. **Record timing immediately.** Copy `total_tokens` and `duration_ms` to each run's `timing.json` as task notifications arrive. Only those notifications contain these values.

4. **Grade each run** with `agents/grader.md` in the skill's `agents/` directory. The viewer requires the exact field names `text`/`passed`/`evidence` in `grading.json`.

5. **Aggregate**: `python -m scripts.aggregate_benchmark <workspace>/iteration-N --skill-name <name>` (run from this skill's own directory so `scripts.*` resolves).
   `aggregate_benchmark.py` counts a configuration directory only if it contains a `run-N/` subdirectory.
   Include both `summary` and `expectations` in `grading.json` before aggregating. The script reads pass/fail counts from `summary` and silently reports zeros with `expectations` alone.
6. **Launch the viewer**: `python eval-viewer/generate_review.py <workspace>/iteration-N --skill-name "<name>" --benchmark <workspace>/iteration-N/benchmark.json`.
   In headless environments, add `--static <output_path>` and read the downloaded `feedback.json`.
7. **Read `feedback.json`** after the user finishes reviewing. Empty feedback means "fine as-is," so focus on entries with specific complaints.

## Improving the skill

- Address the underlying problem in the feedback.
  A fix tailored to one test case can fail on other prompts.
- Review the transcripts as well as the outputs. Cut instructions that cause unnecessary work.
- Explain why each instruction matters. If an instruction relies on an all-caps MUST, rewrite it to explain the cost of ignoring it.

- If multiple test runs independently recreate the same helper, such as a parsing script, bundle it once in `scripts/`.
  Future runs can reuse that helper.

After improving, rerun all test cases (including baselines) into a new `iteration-<N+1>/` directory and repeat.

## Description optimization

`scripts/run_eval.py` and `scripts/run_loop.py` isolate each trigger query in a fresh `CLAUDE_CONFIG_DIR` and a temporary project. Only the injected skill is visible.
When dozens of descriptions compete, headless runs trigger no skills proactively. A zero score then tells you nothing about the description.
The scripts use `ANTHROPIC_API_KEY` if set. Otherwise they copy the subscription OAuth credential from the macOS Keychain or `~/.claude/.credentials.json` into each sandbox.
When `CLAUDE_CONFIG_DIR` is set, Claude reads credentials only from that directory.
Without either source, the scripts report an error and exit to avoid recording a false zero.

1. Search real transcripts first, as described under `## Test cases`. Generate ~20 trigger-eval queries that include both should-trigger and should-not-trigger phrasings.
2. Review them with the user via `assets/eval_review.html` (open directly, or serve locally) before running anything expensive.
3. Run the optimization loop from this skill's own directory: `python -m scripts.run_loop --eval-set <path> --skill-path <path> --model claude-sonnet-5 [--max-iterations N]`.
   The loop splits the queries into training and test sets. It rewrites descriptions via `scripts/improve_description.py` and selects the highest *test* score to avoid overfitting visible queries.
4. Apply the resulting `best_description` to the skill's frontmatter once the user signs off.

## Package and validate

`python -m scripts.package_skill <skill-path>` validates frontmatter (via `scripts/quick_validate.py`) and zips the skill folder, excluding `__pycache__`, `node_modules`, and the local `evals/` directory.
