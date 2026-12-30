# Agent settings in Codex

## Choosing the source

The [renderer](../../../scripts/render-codex-agents.py) converts shared Markdown definitions to TOML in `.generated/codex-agents/`. A native file in [codex/agents](../../../codex/agents/) replaces the entire generated file with the same name. For example, Codex loads the [native custom-advisor](../../../codex/agents/custom-advisor.toml).

For shared files, the renderer maps `model` through `MODEL_MAP`, copies `effort` to `model_reasoning_effort` and includes the body in `developer_instructions`. A shadow body becomes instruction text. The renderer does not translate its built-in settings such as `maxTurns`.

## Checking the result

The [render hook](../../../hooks/render-codex-agents-on-edit-or-start.py) runs at session start and after relevant patch edits. From `configs/agents-cli/`, run `scripts/render-codex-agents.py --check` to detect stale output. If needed, run `scripts/render-codex-agents.py` and repeat the check. Inspect the resulting TOML for the intended model and instructions.

## Dispatch and permissions

The [dispatch guard](../../../hooks/check-subagent-dispatch-policy.py) checks `spawn_agent` calls against the shared Markdown model pin and permitted overrides. It consults the native model only when the shared pin is absent. When changing a model, compare the native value with the mapped shared pin so the guard and runtime agree.

The [configuration](../../../codex/config.toml) sets `max_depth` to 4.

The renderer records `tools` and `disallowedTools` as comments and omits `allowedSubagents`. The [registered dispatch guard](../../../codex/hooks.json) reads the caller's shared definition when the event identifies the caller. It checks declared child names and delegation restrictions on spawn. Other tool restrictions need independent enforcement. Follow the [operation checks](operations.md) before dispatch.
