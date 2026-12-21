# Skipped test setup

The script calls each workspace's test runner directly, skipping npm/yarn lifecycle hooks such as `pretest`.

If the tests need a service that the hook starts, every test fails and the coverage report shows a failed build with a misleading 0% score.

The measurement step returns a `setup ask` record with the workspace, the `pre<script>` hook name, its full command chain and the source's `error` line.

The main session handles the request because subagents never start services or ask the user.
- [Why] A hook running `docker volume prune -f` can delete volumes belonging to other projects.

1. Follow every `yarn <x>` and `npm run <x>` the hook calls, including any further scripts those commands call.

2. Check first whether each service is already running (for example `docker compose ps`), and start only what is not.

3. Run only safe steps that start a service (for example `docker compose up -d <service>`), wait for it or check its health.
   - Wrap each heavy step as `check-machine-headroom.py --wait && <cmd>`, never with `;`, which starts the command even if the machine lacks capacity.

4. Skip steps that delete state, including `prune`, `down`, `--volumes`, `rm` and `clean`. Skip commands that access resources outside the workspace's compose project. Record each skipped step.

5. Repeat the affected measurement with the services running. Record what changed in the test setup.
   - Never run the test runner by hand, and never substitute a figure the script did not produce.
   - [Why] The main session evaluates its own branch. Only the script can supply the score.

6. At the end, stop only what the main session started in that compose project. Never run a global prune.

7. If the build still fails, score coverage at 0% because the build failed. Name the service or step in the reason. Never report `not measured`.

8. Tell the reviewer what happened in the repository’s test setup. The reviewer records it as a `[Harness]` finding ([judge file](../../metrics-review/SKILL.md)).
   - The reviewer quotes the destructive or missing setup step with its `path:line` and names the fix to make in the repository.
   - Report every workaround for a skipped hook, even if the next measurement succeeds.
   - [Why] The main session’s workaround fixes one run. A repository fix lets future runs measure coverage without it.
   - [Example] A `pretest` of `yarn localstack:clean && yarn localstack:up && yarn localstack:wait`, where `localstack:clean` runs `docker volume prune -f`.
   - [Example] The repository can separate a safe `pretest` from cleanup or limit cleanup to the project’s own volumes.
