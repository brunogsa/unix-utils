
## Why the §3 legs have a 30-minute target and per-phase marks

The user waits for each run. A two-hour review per PR delays the whole stack.

The target covers §3 from the first leg's start to the last leg's end. The workflow controls this interval. Time spent applying fixes depends on how many findings the judge selects.

Mark each discovery run as `3-<leg>-<run>`. Close it when its report arrives or it fails. Keep confirmation, consolidation, selection and application outside the `3-` prefix.

Use `4-confirm-<leg>-<run>-<chunk>` for each independent confirmation. Give retries distinct suffixes.

Mark `4.1-consolidation` after the last batch returns through reconciliation and verified merge or fallback. Time `4.2-selection` from candidate selection through validated marks or failure.

Use `6-apply-<n>` for each repair dispatch. Time each verification and final validation separately as `6-verify-<n>` and `6-final-<n>`.

Confirmations can overlap discovery and each other. Read start and end times together. Adding durations would count overlapping minutes twice. Report elapsed total without a target.

Report `timing: not measured` if the run lacks a measured §3 span.

The clock script records marks so the user can compare phase times across runs and tune the gate. Its history counts runs over target using the §3 span.
