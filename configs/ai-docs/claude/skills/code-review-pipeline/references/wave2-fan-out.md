# Wave 2 fan-out path

Read this only when `SKILL.md`'s Wave 2 path selection chose the fan-out path. The inline path never opens it.

## Dispatch the lenses

Dispatch, in one message, in the background, one `agent(subAgent=code-reviewer, title=Review lens <name>)` per remaining lens. Each prompt carries:

- the resolved preamble placeholders: `diff_path`, `changed_files_path`, `commentable_lines_path`, `repo_root`, `mode`.
  - The `pr_context` file paths: `pr.json`, `commit-messages.txt`, `issue-context.md` when non-empty; the spec and plan paths in local mode.

- the `Focus` concern text, or `none` when no focus was given, as the preamble's `focus` placeholder.

- the single rubric path `references/specialists/<name>.md`, with the instruction to read `references/common-preamble.md` first, invoke `code-standards`, and honor the preamble's lazy triggers;
- the output path `$work_dir/wave2-lens-<name>.json`, holding the JSON array (an empty array when the lens finds nothing);
- the return contract: one line - output path and finding count - never the findings themselves.

On attempts ≥ 2, run `ListAgents` before dispatching and skip every lens that already has a live `Review lens <name>` agent.

A compaction during the wait leaves those agents running while their files are still missing, so a blind re-dispatch reviews the same lens twice.

The orchestrator never reads the diff on this path; the lens agents do, each in its own window.

## Verify the lens files

Once every completion notification is in, verify each expected file exists and parses: `jq -e 'type=="array"' "$work_dir/wave2-lens-<name>.json"`.

For a missing or unparsable lens, first check `ListAgents` for a live agent with that title - a compaction mid-fan-out cannot tell running from dead - and only then re-dispatch it, once. A second failure aborts Wave 2 naming the lens.

## Merge

Merge, once every lens has a file:

```bash
n=$(ls "$work_dir"/wave2-lens-*.json 2>/dev/null | wc -l | tr -d ' ')
[ "$n" -eq 8 ] || { echo "wave2: expected 8 lens outputs, found $n"; exit 1; }
jq -s 'add' "$work_dir"/wave2-lens-*.json > "$work_dir/wave2-findings.json"
```

The count guard is the point of that block: an absent file and an empty array are indistinguishable downstream.

Without it, a lens skipped by mistake reads as a rubric that found nothing.

Dedup is **not** done here. Eight lenses over the same diff can still flag one defect twice under two `scope_tag`s, so Wave 3 resolves overlaps with the full merged list in hand.
