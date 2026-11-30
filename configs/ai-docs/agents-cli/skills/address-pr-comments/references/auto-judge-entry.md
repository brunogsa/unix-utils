# Automatic PR comment decisions

**`--auto`:** a judge reads the PR branch's code and rules each thread you did not reply to last (`AI!` act, `none` reply with evidence, `AI?` ask you). It covers unresolved threads, and resolved threads with no reply of this skill's in them.

The run addresses its rulings with no approval and aborts when your checkout is not the PR's head commit. Load [`references/auto-solve-judge.md`](auto-solve-judge.md) at skill start; its overrides win.

Under `--auto`, a comment a review run raised wrong gets an `INVALID` record:

- When the judge rules it `none` with an `Incorreto` case, main writes `INVALID (<why>)` to the run-state file, with the judge's `evidence` directly below it.
  - Use an Edit or Write call, so the line lands in the run's transcript.

- Without `--auto` no `INVALID` is written: the developer decides, and a declined comment is never invalid.

- A comment a human wrote is never marked `INVALID`, written or counted.
