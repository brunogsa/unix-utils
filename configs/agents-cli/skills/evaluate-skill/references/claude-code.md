# Claude Code evaluation

Use `claude-sonnet-5` for trigger decisions and Sonnet for paired output runs. A stronger model can hide missed triggers. Keep results for other models separate.

For headless runs, launch `claude -p --settings ~/unix-utils/configs/agents-cli/sandbox/headless-strict.settings.json` with the model and prompt. Never bypass permissions. Stop if the [strict sandbox settings](../../../sandbox/headless-strict.settings.json) or sandbox are unavailable.

## Review the requests

Search local transcripts in `~/.claude/projects` for realistic requests. Include cases that should select the skill and cases that should leave it unused. For description optimization, collect about 20 requests. Keep the trigger set separate from output tests.

Use this two-request example only with the selection runner. The optimizer's default holdout reserves at least one request of each kind for testing. This example leaves no requests for training.

```json
[
  {"query": "Compare these two skill outputs without seeing the versions.", "should_trigger": true},
  {"query": "Package my skill for distribution.", "should_trigger": false}
]
```

Run the [query renderer](../scripts/render-queries.py) from the evaluation skill's directory to fill the [editor template](../assets/eval_review.html).

```bash
python3 scripts/render-queries.py --eval-set <queries.json> --skill-path <skill-directory> --output <editor.html>
```

Have the user review the rendered page and export `eval_set.json` before spending model calls. In `--auto` mode, have the judge review the JSON directly.

## Check selection

The [runner](../scripts/run_eval.py) tests one skill in a temporary project with a fresh `CLAUDE_CONFIG_DIR`. This isolates the description from competing skills. Report the result as an isolated test.

The runner uses `ANTHROPIC_API_KEY` when set. Otherwise it copies the subscription credential from the macOS Keychain or `~/.claude/.credentials.json` into each temporary configuration directory. Treat authentication errors as failed runs.

```bash
python3 -m scripts.run_eval --eval-set <eval_set.json> --skill-path <skill-directory> --model claude-sonnet-5
```

Save the JSON output. Read `summary.failed` and inspect each unexpected selection or miss. A successful process exit alone cannot establish a pass.

## Optimize only when requested

```bash
python3 -m scripts.run_loop --eval-set <eval_set.json> --skill-path <skill-directory> --model claude-sonnet-5 --results-dir <workspace>
```

The [loop](../scripts/run_loop.py) separates training and test requests. The [description editor](../scripts/improve_description.py) uses training feedback. The loop selects `best_description` by test score. Inspect the [generated report](../scripts/generate_report.py) for regressions. Add `--report none` to suppress both the browser and the HTML report file.

Return the proposal and its scores. Only apply the description to the target's frontmatter with user approval. An unattended run can leave a proposal for review.
