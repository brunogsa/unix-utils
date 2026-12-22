# Agent settings in Claude Code

Claude Code uses the shared Markdown definitions directly. The [settings](../../../settings.json) register the dispatch and permission hooks and set `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` to 4. Each nested call uses one level.

## Built-in settings

[general-purpose](../../../agents/general-purpose.md) shows the shadow file layout. It overrides `maxTurns` and `deniedModels` while retaining the built-in description. The [Stop checks](../../../hooks/run-session-stop-checks.py) include [agent contract validation](../../../hooks/check-agent-contracts-before-stop.py) for edited definitions.

## Models and nested calls

The [dispatch guard](../../../hooks/check-subagent-dispatch-policy.py) checks the target model on `Agent` calls. For example, [tdd-green-coder](../../../agents/tdd-green-coder.md) normally uses its `sonnet` pin. Its `allowedModelOverrides` permits an explicit `opus` for work that needs that tier.

The [permission hook](../../../hooks/check-subagent-tool-permissions.py) reads the caller's file. A `disallowedTools` entry for `Agent` blocks every child. When the caller declares `allowedSubagents`, the hook checks `tool_input.subagent_type` against that list. An absent list leaves this check inactive.

For example, `tdd-green-coder` permits `Explore`, `custom-advisor` and `comment-gatekeeper`. The source checker rejects an empty list or a list combined with a ban on `Agent`.

## Saving worker output

The repository's recorded workaround covers `Write` calls for Markdown filenames starting with `report`, `findings`, `analysis` or `summary`, regardless of case. A worker can receive a request to return text without a write error. Check that the file exists. Use a permitted name such as `review_example.md` when the format allows it, or return the text to the orchestrator.
