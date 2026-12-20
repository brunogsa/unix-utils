
## Call failures

Check the failure kind in this order.

- An auth failure from `gh` on a PR (a 403 with no rate-limit signal): the PR leaves the watched set at once, with no retry, settled red "auth failure".

- A permission prompt that blocks a call: the PR is reported red "infra failure: permission prompt blocked <command>", naming the blocked command.

- The watch's own `gh` or `git` call failing on a network drop, a timeout, an HTTP 5xx or a rate limit: retry it once.
  - Run the retry right away for a one-off failure such as a 502.

  - When the retry fails too, the PR leaves the watched set, red "infra failure: <error>".

  - A rate limit pauses every call of the watch until after its reset time, and the PR that hit it ends red "infra failure: rate limit", never "auth failure".

- Fetching origin failing on its first try and on its retry: every PR that depends on that fetch leaves the watched set, each red "infra failure: <error>" naming that error.
  - Why: the one failed fetch is the shared cause, so each dependent PR reports it instead of waiting on a poll that cannot read origin.

- Any other `gh` or `git` call failure: the PR leaves at once, with no retry, red "infra failure: <error>" naming its error.
  - Example: a 404 on a gone branch, a 422 on fix PR creation, a push a branch-protection rule refuses, or a git call on a dirty tree.

  - A push rejected because the branch moved on origin is not a failure; `references/push-and-conflicts.md` owns that rule.

- A failed PR creation, comment post or push: check whether the first try already landed before trying again.
  - Why: a dropped response can hide a call GitHub did complete, and a blind retry opens a second fix PR or posts a second link comment.

  - Example: a fix PR creation whose response dropped mid-call finds the PR already created, so the retry opens no second PR and posts no second link comment.
