# Learn ledger - skip items a prior run decided

Load this at the end of step 1 and again at step 7. It stops any mode from re-mining a source item an earlier run already decided.

`scripts/learn-ledger.py` keeps the memory. Its two commands both read a JSON array on stdin, each element `{"origin", "verbatim", ...}`:

- `learn-ledger.py unseen` prints the items not yet in the ledger, in input order, and reports `learn-ledger: dropped N already-handled item(s)` on stderr.
- `learn-ledger.py add --verdict <applied|rejected|covered|dropped>` appends the items, idempotently.

The key is a sha256 of `origin` plus the whitespace-normalized `verbatim`, so an edited marker or comment is learned again.

The ledger is `~/.claude/state/learn-ledger.jsonl` (override with env `LEARN_LEDGER`).

- Why: it is local and unversioned on purpose - this repo is public, and the ledger holds PR URLs from work repos.

## Origin per mode

The origin must stay stable while the source is edited, so it carries no line number. That is why it differs from an item's `Source` field.

| Mode | Origin |
|---|---|
| Session-sweep | `<session-id>#<turn timestamp>` - the transcript file name without `.jsonl`, plus the `#### turn @ <ts>` value from the extractor |
| PR-comments | the comment's `html_url` |
| File-markers | the repo-relative path of the file holding the marker |
| Verdict-marks | `<verdict file path>#<finding heading text>`, with the status tag and any annotation stripped (see below) |
| Feedback-file | the item's `Origin:` line; otherwise `<feedback file path>#<item heading text>` |

- Session-sweep mode: the extractor emits no message uuid, only the session file path and a timestamp per turn.
  - The pair is stable across re-runs and compactions, since compaction only appends.

- Verdict-marks mode: strip the status tag from the heading text before keying, keeping the number, the lens tag (`auto-review`, `refactor`, `test-sdd` or `metrics`) and any severity tag.

  - A `[metrics]` heading from the rendered verdict (a deferred metric, tooling ask or exception) has no severity tag; a metrics-judge finding has one.

  - Status tags are `[AI!]`, `[AI!: <message>]`, `[AI! <message>]` and `[Done]`; `address-verdicts` swaps `[AI!]` for `[Done]` when it applies a finding, so the raw heading changes between runs.

  - `address-verdicts` writes `APPLIED (<sha>)` and `SKIPPED (<reason>)` in the finding's body, not its heading; strip them too should one appear in the heading.

  - Example: `### 3. [AI!: use helper X]🟡 [Recommended][refactor] Foo` and `### 3. [Done]🟡 [Recommended][refactor] Foo` both key as `### 3. 🟡 [Recommended][refactor] Foo`.

  - Example: `### 3. [AI!][metrics] Bar` and `### 3. [Done][metrics] Bar` both key as `### 3. [metrics] Bar`.

  - Why: a changed heading changes the key, so the same mark would be learned again after `address-verdicts` handled it.

## Filter at the end of step 1

Pipe every item through `unseen`, keyed on its origin and Verbatim, and drop what it removes.

Report the dropped count. When nothing is left, SKILL.md's zero-items rule stops the run.

- Why: a re-run on the same PR, file, verdict or session must not re-propose lessons already decided.

## Record at each final verdict

Run `add` the moment an item gets its final verdict, never in one batch at the end:

- `applied`: the user approved the item and the edit landed.
- `rejected`: the user declined it.
- `covered`: filed as Already Covered.
- `dropped`: dropped in step 2 or 4 as a one-off, or as repo-specific in a unix-utils sweep.

Record every feedback item inside a clustered candidate, not only the one the cluster was titled after.

- Why: an abandoned or interrupted session must leave its undecided items unseen, so the next run picks them up.

Never record an item still open: one awaiting approval, or one the user deferred.

## Script failure

A non-zero exit fails loud. Report the failure, then continue with the unfiltered items, or skip the record call.

- Why: silently treating everything as seen would drop real feedback with no trace.

## Batch run

A batch run (`/improve-from-user last <n> weeks`) turns the learnings queued in the learning store into one proposal per finding class. Run these steps in order.

1. Capture first: run `capture-review-measures.py` (in `skills/usage-audit/scripts/`), so the run lists learnings only after it captured the latest ones.

2. List with `learning_window.read_window(folder, pr=..., weeks=..., transcripts=[...])` from `scripts/learning_window.py`.
   - Pass every transcript path the chat-correction sweep found (`extract-session-feedback.py`).
   - An unreadable transcript, or a window span older than the oldest transcript, then fails completeness.
   - When `complete` is False, report its `failure` text and still process every listed learning.
   - Present every queued learning, however many the window holds (about 130 included); drop none and cut none for size.
   - The developer may defer any learning; a deferred one counts as reported, not failed.
   - When a record supersedes an already decided learning, present that learning again next to its old outcome (`earlier_outcome`).
     - When the store already deleted the superseded record, present the learning as new and note the superseded record as deleted.

3. Cluster the listed learnings by finding class, across PRs, and propose one rule per cluster.
   - The rule is such as a CLAUDE.md convention or a lint rule, approved by the developer as one cluster.
   - Count a class's recurrence from the queued learnings plus the learnings earlier runs closed as one-offs in that class.
     - A one-off whose record the store already deleted adds nothing, since its history went with it.

   - List the clusters holding a human-source learning first, then the AI-only clusters.
   - A cluster holding only CI learnings ranks in the AI-only group.
   - Inside each group, the higher recurrence comes first.

4. Pick each proposal's target by the learning's kind.
   - A class an existing reliability-checklist item already covers: propose a Strengthen of that item and add no new item.
     - Close the escape as "covered by the landed Strengthen of <item>" only once the approved Strengthen lands; when it fails to land, the escape carries no outcome and stays queued.

   - An applied AI-caught learning: target a stage before review (implement, a standards skill, or a deterministic check that runs before the reviewer).
     - For an applied low-agreement finding, target the primary reviewer as well.

   - A cluster of 1 learning, a one-off: the proposal is "no change, because one-off: <evidence>".

5. Decide each cluster with the developer, then record outcomes per learning.
   - Approved one-off: close the learning as "no change, because one-off: <evidence>", no longer queued.
   - Rejected: close every learning in the cluster as "no change, because the developer rejected <proposal>".
   - Rejected with a different change given: that change becomes the cluster's proposal in the same run.
   - The outcomes then follow its landing as "change landed", never the rejected text.
   - Approved for only some learnings: split the cluster, the approved ones follow the proposal's landing, and present the rest as their own cluster with their own proposal and decision.

6. Land each accepted proposal as its own commit.
   - A change that belongs in a work repo becomes a `[Side]` with its own PR in that repo.
   - A change that belongs in the global harness becomes a `[Harness]` fixed within the run.
   - Record each landing date beside the stage dates: the commit's UTC date for a harness change, and the merge date for a `[Side]` PR.
     - A change landed at 22:30 on 2026-12-03 in a UTC-3 zone is dated 2026-12-04.
     - A landed change with no recorded landing date makes the run report completeness failed.

7. Resolve failed capture writes (marks under `<learning folder>/write-failures/`).
   - After the run reports a finding a mark covers, call `learning_store.resolve_write_failures(folder, "reported", pr_url=...)`.
   - When the developer acknowledges a failure, call `learning_store.resolve_write_failures(folder, "acknowledged")`.
   - Until a mark resolves, every run reports completeness failed.
