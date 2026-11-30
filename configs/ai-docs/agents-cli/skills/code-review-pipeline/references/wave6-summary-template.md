# Wave 6 - Summary template

Print a terminal summary reporting the review-level counts. Both modes share the structure below; only the output path / review URL differ.

## github mode

```
PR #<n>: <title>
<pr-url>

PENDING review created: <review_url>
Review ID: <review_id>

Findings posted: <N>
  IMPORTANT: <m>
  RECOMMENDED: <p>
  NIT: <q>

Dropped findings (one line each, for validation):
  [Wave 3 FP ]  path:line - <first 80 chars of body> - dropped because <reason>
  [Wave 4 off]  path:start-end - <first 80 chars of body>

Totals: <y> false positives, <z> off-diff dropped.

Focus matched: yes|no|none

Resolved (one line per removed over-limit function, local mode with measured metrics):
  resolved: <function> (<path>), last <metric> <value>

Skipped files (not reviewed):
  binary: <list from work_dir/skipped-binary.txt>
  deleted: <list from work_dir/skipped-deleted.txt>

Doc-standards flags (comment-format flags outside the diff's changed lines):
  <path>: <count> <KIND>
  (none)

Open <pr-url>/files to filter and submit.
```

`Focus matched` is `none` when no focus was given, `yes` when a changed file matched it, and `no` otherwise.

Both drop lists are read from disk, not from memory: `$work_dir/wave3-drop-log.txt` and `$work_dir/wave4-drop-log.txt`. A compaction between Wave 3 and here costs nothing that way.

The per-finding drop list exists so you can sanity-check the filter while the threshold is tuned LOW. If real findings are disappearing, tighten Wave 3. If noise is surviving, loosen.

## Doc-standards flags

The block lists, per changed file, the count and kind (`WIDTH`, `PARAGRAPH`, `SENTENCE-BREAK`, `BULLET-SPACING`, `BULLET-BLANK`, `CODE-GAP`) of comment-format flags on lines the diff did not change. A flag on a changed line is a lens finding already, so it is left out here. Print `(none)` when the file is empty.

Fill it from `$work_dir/doc-standards-flags.txt`, which this command writes. Run it from the reviewed tree: the repo root in local mode, `$work_dir/repo` in github mode.

```bash
while IFS= read -r f; do
  [ -f "$f" ] || continue
  node ~/.claude/skills/doc-standards/scripts/check-comment-format.js \
    --skip-unknown "$f" > "$work_dir/ccf.out" 2>&1
  rc=$?
  if [ "$rc" -gt 1 ]; then echo "$f: checker exit $rc"; continue; fi
  awk -v f="$f" -v cl="$work_dir/commentable-lines.txt" '
    BEGIN { while ((getline l < cl) > 0)
              if (index(l, f ":") == 1) chg[substr(l, length(f) + 2)] = 1 }
    /^== / { next }
    { split($2, a, /[:-]/); if (!(a[1] in chg)) n[$1]++ }
    END { for (k in n) printf "%s: %d %s\n", f, n[k], k }' "$work_dir/ccf.out"
done < "$work_dir/changed-files.txt" > "$work_dir/doc-standards-flags.txt"
```

The diff's changed lines come from `commentable-lines.txt`, not `get-changed-lines.sh`. That script diffs against `HEAD`, so on a committed branch it reports nothing and every flag would read as outside the diff.

A `checker exit 2` line is printed as is, never dropped: a file the checker could not measure is not a clean file.

## local mode

Same structure as github mode, but with `${out_file}` (the timestamped path) as the output path and no review URL or review ID line.
