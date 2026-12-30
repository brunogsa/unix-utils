# Apply PR-comment findings from a pinned verdict

Use this handoff when `address-pr-comments` calls this skill in the same session with an exact `review_pr-comments_*.md` path, numbered fix IDs and `--auto`.

Read the caller's `pr-comments` context for the mode, repository, PR, branch, expected HEAD, selected IDs, origin of each mark, thread and source IDs, rules and sites.

The caller handles preflight, optional reviews and publication. Its fresh LLM judge checks findings, fixes and draft replies together, including answers without edits. Do not repeat the questions, judgment or optional reviews here.

## Pin the selection

- Check that the branch, HEAD and verdict header match the caller's context. Match each ID to exactly one numbered finding outside code fences in this file.

  Abort before editing if any ID is missing, duplicated or ineligible. Skip lens discovery, stack setup, branch switching and publication.

- In apply mode, accept only requested findings with a settled `AI!` fix instruction.

  If a note or question led to a fix, use the caller's recorded instruction and preserve the original mark.

  Keep the instruction's exact wording and record whether the developer or judge gave it. Leave unselected findings and reply-only decisions untouched.

## Apply or correct

- In apply and correct modes, restrict §2 and workers to [focused checks](../../proof-review/SKILL.md) per authorized ID. Hold findings lacking focused proof. Never substitute a full command.

- In apply mode, follow §2 through §4. Group tasks under `[auto-review]`. Use the usual workers for each edit type, including prose and structure-only changes.

  Pass the full site list. Related IDs can share a unit if they share a patch and proof. Return evidence for each original finding.

- In correct mode, handle only applied IDs the caller returns. Require the original commits, evidence, reviewer corrections and current HEAD. Verify each corrective commit and its focused proof.

- Give the worker any commit trailer the caller requires before the worker commits. Verify the trailer when accepting the SHA.

- Bypass §6 branch validation in both modes. Return provisional status, SHAs and focused proof per selected ID with the resulting HEAD. Flag missing proof and wait for finalize before §5.

  The caller owns any authorized final command after independent review of the committed fixes and drafts. Only finalize accepts settled outcomes.

## Finalize settled fixes

- In finalize mode, bypass §6. Require the caller's verified judgment, results and evidence for every requested ID. Verify each commit and proof against the expected HEAD.

  Annotate settled results once under §5. If a correction was committed, use its final SHA. Keep unresolved IDs marked.

- Return the final per-finding record inputs with PR source and mark provenance. The caller appends the learning record once with its PR thread proof key.
