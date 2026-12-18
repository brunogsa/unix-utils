# Top-down TDD dispatch

Read this at §4.0 only when the plan's header sets `tdd-mode: top-down`. A plan with `tdd-mode: bottom-up`, or with no `tdd-mode:` line, keeps the default flow of §4.1: the three-step chain, innermost layer first.

Top-down (outside-in) TDD starts each testable acceptance criterion (TAC) from a black-box end-to-end test, then drives the code in from the entry layer. It is built on the three-step chain in the [test-driven-development skill](../../test-driven-development/SKILL.md): every layer below runs that chain's three dispatches.

Why a selectable mode: bottom-up stays the default until the [A/B eval](top-down-ab-eval.md) shows which mode delivers better, so the user picks top-down per plan in the to-plan interview.

## Order of work per TAC

The plan's `Layers per slice` part lists, per TAC, the e2e test and the layers from the entry point inward. Run the slices in plan order.

1. **The e2e RED commit.** The slice's first task is the TAC's black-box e2e test.
   - There is no walking skeleton: the first slice is the first TAC's e2e.
   - `tdd-test-writer` writes it, with external services mocked and AWS services served by localstack.
   - `tdd-red-verifier` confirms it fails for the intended reason and makes the RED commit.

2. **The entry layer.** Its inner ports are faked, so it goes RED then GREEN through the three-step chain's dispatches without any inner layer existing.

3. **The next layers, breadth-first.** Each collaborator the layer above stubbed or faked becomes its own task with its own RED test, run through the same three dispatches.
   - Every task of one layer finishes before the next layer starts.

4. **The e2e GREEN run, at PR end.** The e2e runs twice per slice: once as the RED proof at the start, once green at the end, inside the repo-green gate.

The AI writes the e2e test. The user reviews it in the PR, so nothing stops mid-run for approval.

## Commits are not green mid-PR

Commits record the order the work was implemented in, so a reviewer can follow the outside-in path.

- A commit need not be green mid-PR: the e2e RED commit stays red until its last layer lands.

- Repo-green is required only at PR end, through §8.3's repo-green gate.

## The e2e hash lock

The e2e test is the TAC's contract, so after its RED commit it is frozen.

- The verifier records the frozen file's digest as a line `e2e-sha256: <digest>` in the RED commit's message, the sha256 of the file's committed bytes.

- Any later change to that file needs its own commit whose subject starts `unfreeze(e2e):` followed by the reason, and whose message carries the new `e2e-sha256:` line.

- The PR body lists every `unfreeze(e2e):` commit, so the reviewer sees each time the contract moved.

[`check-e2e-hash-lock.py <base>..<head>`](../scripts/check-e2e-hash-lock.py) enforces this lock, exiting 1 on a violation, and prints the `unfreeze(e2e):` commits as JSON for the PR body.

## What the orchestrator checks

Each layer follows the "What the orchestrator checks" section of the [test-driven-development skill](../../test-driven-development/SKILL.md)'s three-step chain, including the `check-green-revert.py` run on each GREEN commit.

The e2e RED commit has no GREEN commit of its own, so `check-green-revert.py` never runs against it. Its GREEN proof is the repo-green gate at PR end.
