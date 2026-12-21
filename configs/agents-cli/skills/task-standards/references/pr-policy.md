# PR scope and release policy

Use the [plan format](../../../formats/plan/FORMAT.md) for field names and placement.

## Scope and dependencies

- [Instruction] Give each PR one deliverable the author can explain to their team in one paragraph. Describe what changes for the team or systems without listing code changes.
  - [Why] One PR mixed five deliverables. Regrouping yielded 13 PRs of equal or smaller size.

- [Instruction] Include code such as a constant, type or schema in the first PR that calls it. Never add it solely for a later PR.
  - [Why] PR-1 shipped constants and an OpenAPI schema before a caller existed to demonstrate their behavior.

  - [Example] Avoid adding a constant and an OpenAPI schema in PR-1 when PR-3 first calls them. Add the constant, the schema and the call together in PR-3.

- [Instruction] Make each PR independently deployable to production after its gate runs. Merge it into the main branch. Never use long-lived feature branches that ship every PR together.
  - [Why] A single release branch makes all seven PRs wait when any one PR blocks.

- [Instruction] Only declare dependencies on PRs whose code this PR calls. Never chain PRs just to enforce order.
  - [Why] A PDP decision blocked every PR above PR-2. Regrouping cut the longest chain from eight to four.

- [Instruction] When refactors exceed 2 files or 64 lines (insertions plus deletions), give them a separate PR before the behavior PR. Otherwise isolate them in commits within the behavior PR.
  - [Why] Separating changes keeps the behavior visible and lets reviewers check the refactor against "existing tests pass".

  - [Example] SmartBear's Cisco study suggests 200-400 lines per review, about 400 at most (https://smartbear.com/learn/code-review/best-practices-for-peer-code-review/).

  - [Example] Google's "Small CLs" says 100 lines is usually reasonable and refactorings get their own CL (https://google.github.io/eng-practices/review/developer/small-cls.html).

  - [Example] No code exists yet, so estimate from the files and functions the task names.

Retune both thresholds with `split-forced-refactors.py`.

## Release gates

- [Instruction] Treat a task with no code as a gate on the PR whose behavior it guards, never as a member of a PR.
  - [Why] Production gates on the last PR left the earliest changes unguarded.

  - [Example] Tasks without code include a Stage proof of concept, a read-only query, a team notice and a production check.

- [Instruction] Run each gate before the PR it guards merges or deploys.
  - [Why] A gate that runs after the merge can no longer stop the behavior it was meant to check.

Use a Clarify task for a question only an external party can answer.

## Exceptions

- [Instruction] Accept a PR that needs a later PR to become usable only if it defines a contract between teams that lets each team develop against mocks.
  - [Why] The contract lets teams start immediately. Waiting for a consumer would force them to work in sequence.

- [Instruction] Accept a PR that ships foundation code with no caller yet only when 2 or more other deliverables use that code.
  - [Why] Two consumers justify a shared PR. Putting it in the first consumer makes later users wait for that review.
