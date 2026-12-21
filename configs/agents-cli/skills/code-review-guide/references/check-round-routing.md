# Check-round routing

Read this in Step 4 after running both commands. Their exit codes determine whether to retry, stop or continue.

Report both exit codes. Handle the stamp result before the check result.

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

- Count a round as failed if either command exits 1. Keep one counter across the whole run, including rounds after Step 5.

- Retry once. After the second failed round, stop without posting and report the last errors and the path of `guide.md`.
