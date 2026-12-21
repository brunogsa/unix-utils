# Static performance review

Use the prepared diff to trace the affected code and estimate its likely workload. Flag performance problems the change introduces or makes significantly worse.

Cite the operation and the input size, rate, or resource lifetime that makes it costly.

## What to inspect

- Look for one database or API call per item when an existing batch interface can provide equivalent results.

- Look for a full-collection scan repeated for each item when an index built once would avoid repeated work.

- Check for synchronous I/O on busy request paths and large objects serialized all at once when streaming would help.

- Look for buffers, caches, listeners or subscriptions that keep growing without limits or cleanup.

- Check whether the change bypasses an existing cache or sends more work to another resource, such as a database or service.

## How to route findings

Report a performance finding only when the operation and workload support it. Send incorrect behavior under large inputs to correctness review.

Send architecture or naming suggestions to refactor-check. If a measured finding has the same root cause, add the performance evidence to that finding.

Base findings on inspection. Cite shared measurements when they establish the effect. Do not run a benchmark or a command from a PR checkout.

If the diff leaves workload or impact unclear, describe the uncertainty without claiming a measured regression.
