# Mark the fresh verdict

## Manual run

Show the fresh verdict's absolute path and finding count. Ask the developer
to mark it and confirm when the marks are ready. Use `AskUserQuestion` in
Claude Code with a recommended confirmation after editing and an option to
stop. In Codex, follow the ask-me glossary: present numbered chat options and
make the final sentence the confirmation question ending in `?`. With hooks
enabled, the Stop hook treats the final question as a notification and tints
the tmux window. Leave `request_user_input` unused on this path. Save the
completion marker for the final report so the pause still ends in `?`.

Persist the pause and the exact artifact path. Resume on explicit
confirmation for that run only. A fresh invocation fetches again and creates
a new verdict. The confirmed marks authorize their fixes, push and replies
subject to the remaining checks.

## Auto run

Use [the fresh triage reviewer](candidate-and-judge-contracts.md). Validate full
coverage with
`check-auto-solve-judge-coverage.py --candidates <run>/candidates.json --rulings <run>/judge-rulings.json`.
If coverage or evidence is missing, stop before applying marks or publishing.

Main writes the reviewer-supported marks to the fresh verdict using the
[mark grammar](../../parse-ai-markers/SKILL.md). Map
`AI!` to an `AI!:` fix instruction, `none` to an `AI:` note with the
disposition, and `AI?` to an `AI?:` question with its evidence. Record
the ruling beside its mark and the exact generated marker under
`## Triage marker provenance`. Identify each generated mark by finding and exact text so a later manual edit can be distinguished from AI triage.
Retain the distinction between the developer and AI judge in the outcome
provenance. An author-only question in
`--auto` gets a signed question reply where appropriate. It does not pause
the run.

## Both modes

Read marks only from the fresh verdict, outside the quoted GitHub history.
Keep unmarked findings visible with no action or reply. Warn about invalid
marks according to the shared grammar.

Settle marked questions from the thread and cited code before edits. For a
manual `AI:` or `AI?:` decision that needs independent judgment, use a fresh
read-only `reviewer` with the same verdict and context, then record its
answer. Resolve answer-only, declined and deferred findings through the read-only `resolve` operation of [record-finding-outcome](../../record-finding-outcome/SKILL.md). Pass through the developer's exact requested treatment
when they specify how to answer or decline.
