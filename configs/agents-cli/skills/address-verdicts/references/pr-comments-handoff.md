# Apply PR-comment findings from a pinned verdict

Use this handoff when `address-pr-comments` calls this skill in the same session with an exact `verdict_pr-comments_*.md` path, numbered fix IDs and `--auto`. The caller may include a known test command.

Read the caller's `pr-comments` context for the mode, repository, PR, branch, expected HEAD, selected IDs, origin of each mark, thread and source IDs, rules and sites.

The caller handles preflight, optional reviews and publication. Its fresh LLM judge checks findings, fixes and draft replies together, including answers without edits. Do not repeat the questions, judgment or optional reviews here.

## Pin the selection

- Check that the branch, HEAD and verdict header match the caller's context. Match each ID to exactly one numbered finding outside code fences in this file.

  Abort before editing if any ID is missing, duplicated or ineligible. Skip lens discovery, stack setup, branch switching and publication.

- In apply mode, accept only requested findings with a settled `AI!` fix instruction.

  If a note or question led to a fix, use the caller's recorded instruction and preserve the original mark.

  Keep the instruction's exact wording and record whether the developer or judge gave it. Leave unselected findings and reply-only decisions untouched.

## Apply or correct

- In apply mode, follow §2 through §4. Group tasks under `[auto-review]`. Use the usual workers for each edit type, including prose and structure-only changes.

  Pass the full site list. Related IDs can share a unit if they share a patch and proof. Return evidence for each original finding.

- In correct mode, handle only applied IDs the caller returns. Require the original commits, evidence, reviewer corrections and current HEAD. Verify each corrective commit and its focused proof.

- Give the worker any commit trailer the caller requires before the worker commits. Verify the trailer when accepting the SHA.

- Return each selected ID with its status, applicable SHAs and focused proof. Include final HEAD and the §6 branch validation result. Flag any result without proof.

  In both modes, wait for the caller to settle the batch before §5. This keeps provisional outcomes out of the learning queue.

## Finalize settled fixes

- In finalize mode, accept only requested IDs with the caller's verified judgment, final results and evidence. Check that commits and proof match each finding and still exist at the expected HEAD.

  Annotate settled results once under §5. If a correction was committed, use its final SHA. Keep unresolved IDs marked.

- Return the final per-finding record inputs with PR source and mark provenance. The caller appends the learning record once with its PR thread proof key.
