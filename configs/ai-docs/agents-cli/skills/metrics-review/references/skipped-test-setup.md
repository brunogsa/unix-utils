# Skipped test setup

The script runs each workspace's test runner directly, so it skips npm/yarn lifecycle hooks such as `pretest`. When the tests need a service that hook starts, every test fails and the coverage source reads as a red build at 0%, a false score.

The leg returns this as a `setup ask` record: the workspace, the `pre<script>` hook's name and its full command chain, and the source's `error` line. Main handles it, since a subagent never starts services and never asks.
- [Why] Running the hook as is can be destructive: a cleanup step such as `docker volume prune -f` deletes other projects' volumes too.

1. Expand the hook's chain recursively, through each `yarn <x>` and `npm run <x>` it calls.

2. Check first whether each service is already running (for example `docker compose ps`), and start only what is not.

3. Run only the safe steps: a service start (for example `docker compose up -d <service>`) and the wait or health-check steps.
   - Wrap each heavy step as `check-machine-headroom.py --wait && <cmd>`, never with `;`, which starts the command even on a NO-GO.

4. Skip every step that deletes state - `prune`, `down`, `--volumes`, `rm`, `clean` - and any command that reaches resources outside the workspace's own compose project. Record each skipped step.

5. Re-dispatch the lens, so the script itself re-measures with the services up.
   - Never run the test runner by hand, and never substitute a figure the script did not produce.
   - [Why] The gate measures main's own branch, so only the script's own figure is one main cannot shape.

6. Tear down, at the end, only what main started, scoped to that compose project, never with a global prune.

7. If the source still reads as a red build, the coverage scores 0% as a red build, with the reason naming the service or step - never `not measured`.

8. Pass a repo-harness observation into the re-dispatched lens prompt, so the lens writes it into the judge file as a `[Harness]` finding (`metrics-lens.md` §6).
   - It quotes the destructive or missing setup step with its `path:line`, and names the repo-side fix.
   - Pass it whenever the skipped hook had to be worked around, even when the re-run measures fine.
   - [Why] Main's workaround fixes one run; only the repo-side fix makes the next run measure without it.
   - [Example] A `pretest` of `yarn localstack:clean && yarn localstack:up && yarn localstack:wait`, where `localstack:clean` runs `docker volume prune -f`.
   - [Example] Repo-side fixes: split a non-destructive `pretest` from the cleanup, or scope the cleanup to the project's own volumes.
