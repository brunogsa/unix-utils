# Check-round routing

Read this in Step 4, right after the stamp and check commands run - how to route on each exit code and how many rounds a run gets.

Report both exit codes, then route on the stamp exit before the check exit.

- `stamp-reading-time.py` exit 0: go on to the check exit.

- Stamp exit 1: a layer heading or its placeholder is missing. Send `<work_dir>/stamp.txt` to the writer and start the round again.

- Any other stamp exit: stop and show `<work_dir>/stamp.txt`.

- `check-guide.py` exit 0: the guide is clean. Go to Step 5, or to Step 6 when Step 5 already ran.

- Check exit 1: one violation per line, as `<line>: <rule>: <detail>`.
  - First send the `mermaid` lines to the `mermaid-fixer` agent (agent-pinned), naming `<work_dir>/guide.md`, and wait for its completion notification.

  - Then send every other line verbatim to the writer. One agent at a time edits `guide.md`, so neither overwrites the other.

  - Then start the round again.

- Check exit 4: mmdc is missing. Stop and tell the user to run `npm i -g @mermaid-js/mermaid-cli`. Never post a guide whose diagrams went unchecked.

- Any other check exit: stop and show `<work_dir>/check.txt`.

- A failed round is a stamp exit 1 or a check exit 1. One counter covers the whole run, before and after Step 5.

- The run gets 1 retry: at the 2nd failed round, stop without posting. Report the last errors and the path of `guide.md`.
