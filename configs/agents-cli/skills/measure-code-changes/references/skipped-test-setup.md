# Skipped test setup

The script calls each workspace's test runner directly, skipping npm/yarn lifecycle hooks such as `pretest`.
If the tests need a service that the hook starts, every test fails and the coverage source reports a red build with a misleading 0% score.

The leg returns a `setup ask` record with the workspace, the `pre<script>` hook name, its full command chain and the source's `error` line.
Main handles the request because subagents never start services or ask the user.
- [Why] A hook running `docker volume prune -f` can delete volumes belonging to other projects.

1. Expand the hook's chain recursively, through each `yarn <x>` and `npm run <x>` it calls.

2. Check first whether each service is already running (for example `docker compose ps`), and start only what is not.

3. Run only the safe steps: a service start (for example `docker compose up -d <service>`) and the wait or health-check steps.
   - Wrap each heavy step as `check-machine-headroom.py --wait && <cmd>`, never with `;`, which starts the command even on a NO-GO.

4. Skip steps that delete state, including `prune`, `down`, `--volumes`, `rm` and `clean`. Skip commands that access resources outside the workspace's compose project. Record each skipped step.

5. Refresh the affected measurement with the services up. Record the changed fixture state.
   - Never run the test runner by hand, and never substitute a figure the script did not produce.
   - [Why] Main evaluates its own branch. Using only the script's result prevents main from choosing the score.

6. At the end, stop only what main started in that compose project. Never run a global prune.

7. If the build stays red, score coverage at 0% for a red build. Name the service or step in the reason. Never report `not measured`.

8. Pass the repo-harness observation to the reviewer, which writes it as a `[Harness]` finding ([judge file](../../metrics-review/SKILL.md)).
   - It quotes the destructive or missing setup step with its `path:line`, and names the repo-side fix.
   - Report every workaround for a skipped hook, even if the next measurement succeeds.
   - [Why] Main's workaround fixes one run. A repository fix lets future runs measure coverage without it.
   - [Example] A `pretest` of `yarn localstack:clean && yarn localstack:up && yarn localstack:wait`, where `localstack:clean` runs `docker volume prune -f`.
   - [Example] Repo-side fixes: split a non-destructive `pretest` from the cleanup, or scope the cleanup to the project's own volumes.
