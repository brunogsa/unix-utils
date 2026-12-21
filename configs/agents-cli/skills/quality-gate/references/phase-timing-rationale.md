
## Why the §3 legs have a 30-minute target and per-phase marks

The user waits for each run. A two-hour review per PR delays the whole stack.

The target covers §3 from the first leg's start to the last leg's end. The workflow controls this span. Apply time depends on how many findings receive a Fix decision.

Exclude the §4.1 merge, §4.2 judge and §6 apply. Report total time without a target.

Mark the §3 legs once per run. The Scout leg never reruns and no leg restarts after §6, so the span excludes judge and apply time.
Report `timing: not measured` if the run lacks a measured §3 span.

The clock script records marks so the user can compare phase times across runs and tune the gate. Its history counts runs over target using the §3 span.
