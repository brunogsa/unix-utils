
## Call failures

Check the failure kind in this order.

- If `gh` returns a 403 for a PR without a rate-limit signal, remove it from the watched set without retrying. Mark it settled red "auth failure".

- If a permission prompt blocks a call, report the PR red "infra failure: permission prompt blocked <command>". Name the blocked command.

- Retry the watch's own `gh` or `git` call once for a network drop, timeout, HTTP 5xx or rate limit.
  - Run the retry right away for a one-off failure such as a 502.

  - When the retry fails too, the PR leaves the watched set, red "infra failure: <error>".

  - On a rate limit, pause all watch calls until after reset. The affected PR ends red "infra failure: rate limit", never "auth failure".

- If fetching origin fails twice, remove every dependent PR from the watched set. Report each one red "infra failure: <error>" with the fetch error.
  - The failed fetch blocks every dependent PR. Waiting for a poll that cannot read origin would delay the same report.

- For any other `gh` or `git` failure, remove the PR from the watched set immediately without retrying. Report it red "infra failure: <error>" with the error.
  - Example: a 404 on a gone branch, a 422 on fix PR creation, a push a branch-protection rule refuses, or a git call on a dirty tree.

  - If origin rejects a push because the branch moved, follow `references/push-and-conflicts.md`. This rejection does not count as a call failure.

- Before retrying a failed PR creation, comment post or push, check whether GitHub applied the first attempt.
  - A lost response can hide success. Retrying without checking may create a duplicate fix PR or link comment.

  - For example, if the response drops while creating a fix PR and you find the new PR on GitHub, skip both duplicate writes.
