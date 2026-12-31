# Mark the fresh verdict

## Manual run

Show the fresh verdict's absolute path and finding count, then ask the developer to mark it. Use `AskUserQuestion` in Claude Code with a recommended confirmation after editing and an option to stop.

In Codex, end the turn so the developer can edit the verdict. Use the numbered chat fallback and end the confirmation question with `?`.

With hooks enabled, the final `?` tells the Stop hook to tint the tmux window. Save the completion marker for the final report.

Save the paused status and exact verdict path. Resume only after explicit confirmation for that run. A fresh invocation fetches again and creates a new verdict.

The confirmed marks authorize the selected fixes. Push and post replies only after the remaining checks pass.

## Auto run

Use [the fresh triage reviewer](candidate-and-judge-contracts.md). Check that every candidate has a ruling with `check-auto-solve-judge-coverage.py --candidates <run>/candidates.json --rulings <run>/judge-rulings.json`.

If coverage or evidence is missing, stop before applying marks or publishing.

The main session writes marks backed by the reviewer to the fresh verdict using the [AI marker format](../../../formats/ai-marker.md).

Convert `AI!` to an `AI!:` fix instruction, `none` to an `AI:` note with the decision, and `AI?` to an `AI?:` question with evidence.

Record each ruling beside its mark. Include [triage marker provenance](../../../formats/ai-marker.md#triage-marker-provenance) so later manual edits are easy to identify.

Record whether the developer or AI judge made each decision. If only the author can answer a question in `--auto`, send a signed question when appropriate and continue without pausing.

## Both modes

Parse the fresh verdict with [parse-ai-markers](../../../internal-skills/parse-ai-markers/SKILL.md). Ignore marks in quoted GitHub history. Warn about each invalid mark and its location.

Leave unmarked findings visible without acting or replying.

Settle marked questions from the thread and cited code before edits.
If a manual `AI:` or `AI?:` decision needs independent judgment, give a fresh read-only `reviewer` the same verdict and context. Record its answer.

Resolve answer-only, declined and deferred findings through the read-only `resolve` operation of [record-learning](../../../internal-skills/record-learning/SKILL.md). Pass through the developer's exact requested treatment when they specify how to answer or decline.
