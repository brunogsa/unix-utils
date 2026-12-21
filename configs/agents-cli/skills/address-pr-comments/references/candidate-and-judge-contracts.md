# Fresh triage reviewer

In `--auto` mode, start a fresh read-only `reviewer` with Opus high (Claude Code) or Astra high (Codex).

Pass the exact verdict path first, then the candidate JSON, PR diff, recorded head and checkout location.

Ask the reviewer to rule once per eligible thread, considering the developer's comments, later replies by others and the code at that head.

| Ruling | Meaning | Required text |
|---|---|---|
| `AI!` | The proposed change is correct and in scope for this batch | Concrete instruction |
| `none` | The thread needs an answer or a reason to decline | PT-BR reply grounded in code or thread evidence |
| `AI?` | Only the developer can resolve the remaining decision | PT-BR question with evidence and the recommended option |

The reviewer returns the JSON object in its response. The main session saves it as `<run>/judge-rulings.json`. Each thread ID appears exactly once.

Each entry needs `ruling`, nonempty `text` and nonempty `evidence`. Provide `path:line` locations, links or commit SHAs that someone else can check.

The main session runs the existing coverage checker before applying the marks.

~~~json
{
  "PRRT_kwDOAbc123": {
    "ruling": "AI!",
    "text": "Retry the cart fetch once on a timeout.",
    "evidence": ["src/widgets/cart.py:42"]
  }
}
~~~

The reviewer reads files and returns a judgment. The main session writes marks, assigns work and publishes results.
