# Top-down TDD mode in a plan

Read this when the plan's header line reads `tdd-mode: top-down`. A `tdd-mode: bottom-up` plan, the default, skips it and deletes the template's `Layers per slice` part. A bottom-up plan still groups each TDD task's units by layer, innermost first, per `plan-tasks-and-appendix.md`.

The user picks the mode in the to-plan interview. Bottom-up stays the default until an A/B eval decides between the two modes.

## The header line

- Write `tdd-mode: top-down` or `tdd-mode: bottom-up` below the `Linear:` line, exactly as the user chose it.
  - Why: implement reads this one line to pick its dispatch flow, so any other spelling falls back to bottom-up.

## Layers per slice

The plan-writer infers the layers of each slice from the code the slice touches; the user does not list them.

- Give each testable acceptance criterion (TAC) one slice, in the order the TACs run.

- Open each slice with its black-box e2e test task: external services mocked, AWS services served by localstack.
  - There is no walking-skeleton task: the first slice is the first TAC's e2e.

- List the slice's layers from the entry point inward, one line per layer naming the inner ports it fakes.

- Give each collaborator a layer fakes its own task, with its own planned RED test, in the next layer down.
  - Why: implement runs the layers breadth-first, so a collaborator without a task never gets built.

## Commits and green

- Sketch commits in implementation order: the e2e RED commit, then each layer's RED and GREEN commits.
  - Why: a commit need not be green mid-PR; the e2e goes green only at PR end, through repo-green.

- Note in the e2e task that its RED commit records `e2e-sha256: <digest>`, and that any later change needs an `unfreeze(e2e): <reason>` commit shown in the PR body.
