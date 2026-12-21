# Check-round routing

Read this in Step 4 after running both commands. Their exit codes determine whether to retry, stop or continue.

Report both exit codes. Handle the stamp result before the check result.

- If `stamp-reading-time.py` exits 0, check the other command's exit code.

- If it exits 1, a layer heading or its placeholder is missing. Send `<work_dir>/stamp.txt` to the writer and start the round again.

- For any other exit code from the stamping script, stop and show `<work_dir>/stamp.txt`.

- If `check-guide.py` exits 0, the guide passed. Go to Step 5, or to Step 6 if Step 5 already ran.

- If it exits 1, each line reports one violation in the form `<line>: <rule>: <detail>`.
  - First send the `mermaid` lines to `mermaid-fixer` with its configured model and effort (agent-pinned). Name `<work_dir>/guide.md` and wait for the agent to report completion.

  - Then send every other line verbatim to the writer. One agent at a time edits `guide.md`, so neither overwrites the other.

  - Then start the round again.

- If the check exits 4, mmdc is missing. Stop and tell the user to run `npm i -g @mermaid-js/mermaid-cli`. Never post a guide whose diagrams went unchecked.

- For any other exit code from the check, stop and show `<work_dir>/check.txt`.

- Count a round as failed if either command exits 1. Keep one counter across the whole run, including rounds after Step 5.

- Retry once. After the second failed round, stop without posting and report the last errors and the path of `guide.md`.
