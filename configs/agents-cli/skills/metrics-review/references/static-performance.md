# Static performance review

Use the prepared diff and trace the affected path to establish its likely workload. Flag regressions introduced or materially worsened by the change. Cite the operation and the input size, rate, or resource lifetime that makes it costly.

## What to inspect

- Look for one database or API call per item when an existing batch interface can provide equivalent results.

- Look for a full-collection scan repeated for each item when an index built once would avoid repeated work.

- Check for synchronous I/O on a busy request path, large eager serialization where streaming would help, and buffers, caches, listeners or subscriptions that grow without a bound or cleanup.

- Check whether the change bypasses an existing cache or raises the volume of work across a resource boundary.

## How to route findings

Report a performance finding only when the individual operation and workload support it. Send incorrect behavior under large inputs to correctness review. Send architecture or naming suggestions to refactor-check. When the same root cause already has a measured metrics finding, add the performance evidence to that finding.

A finding is based on inspection. Cite existing measurements from the shared inputs when they establish the effect. Do not run a benchmark or a command from a PR checkout. If the diff leaves workload or impact unclear, describe the uncertainty without inventing a measured regression.
