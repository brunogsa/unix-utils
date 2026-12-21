
## Call failures

Check which rule applies in this order.

- If `gh` returns a 403 for a PR without a rate-limit signal, remove it from the watched set without retrying. Mark it settled red "auth failure".

- If a permission prompt blocks a call, report the PR red "infra failure: permission prompt blocked <command>". Name the blocked command.

- Retry the watch's own `gh` or `git` call once for a network drop, timeout, HTTP 5xx or rate limit.
  - Run the retry right away for a one-off failure such as a 502.

  - If the retry also fails, remove the PR from the watched set and report it red "infra failure: <error>".

  - On a rate limit, pause all watch calls until after reset. The affected PR ends red "infra failure: rate limit", never "auth failure".

- If fetching origin fails twice, remove every dependent PR from the watched set. Report each one red "infra failure: <error>" with the fetch error.
  - The failed fetch blocks every dependent PR. Waiting for a poll that cannot read origin would delay the same report.

- For any other `gh` or `git` failure, remove the PR from the watched set immediately without retrying. Report it red "infra failure: <error>" with the error.
  - Examples include a 404 for a deleted branch, a 422 when creating a fix PR, a push blocked by branch protection or a Git error on a dirty working tree.

  - If origin rejects a push because the branch moved, follow `references/push-and-conflicts.md`. This rejection does not count as a call failure.

- Before retrying a failed PR creation, comment post or push, check whether GitHub applied the first attempt.
  - GitHub may have accepted the request even if the response never arrived. Retrying without checking may duplicate the fix PR or link comment.

  - For example, if the response drops while creating a fix PR and you find the new PR on GitHub, skip both duplicate writes.
