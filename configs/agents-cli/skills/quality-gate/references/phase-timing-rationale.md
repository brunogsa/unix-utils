
## Why the §3 legs have a 30-minute target and per-phase marks

The user waits on the run, and a 2-hour run per PR stalls a stacked series of PRs.

The target bounds the §3 legs only, from the earliest leg start to the latest leg end. The legs are the part a run's design controls, while apply time scales with how many findings get ruled Fix.

The §4.1 merge, the §4.2 judge and the §6 apply sit outside it, and the run total is reported as information, with no target.

The §3 legs are marked once per run: the scout leg never re-runs and no leg re-dispatches after §6, so the span never includes judge or apply time. A run with no measured §3 span reports `timing: not measured`.

The marks are recorded by the clock script, and its ledger exists so the user tunes the gate from where time goes across runs; its history counts runs over target by the §3 span.
