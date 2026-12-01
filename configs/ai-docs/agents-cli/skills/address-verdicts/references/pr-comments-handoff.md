# Apply PR-comment findings from a pinned verdict

Use this handoff when `address-pr-comments` calls in-session with an exact
`verdict_pr-comments_*.md` path, an explicit list of numbered fix IDs, and
`--auto`. A known test command may accompany the selection.
Read its `pr-comments` context for the mode, repository and PR, branch, expected
HEAD, selected IDs, mark provenance, thread and source IDs, and rules and sites.
The caller owns the combined fix and reply review and publication. Skip any
standalone fix review during this handoff.

## Pin the selection

- Require the current branch, HEAD, and verdict header to match the caller's
  context. Resolve every ID to exactly one numbered finding in this file
  outside code fences. Abort before edits on a missing, duplicate, or
  ineligible ID. Skip lens discovery, stack setup, branch switching and publishing.

- In apply mode, accept only requested findings with a settled `AI!` fix
  instruction. If a note or question led to a fix, take its settled instruction
  from the caller's recorded decisions and preserve the original mark. Preserve
  the instruction's wording and developer or judge provenance. Leave unselected
  findings and reply-only decisions untouched.

## Apply or correct

- In apply mode, use §2 through §4 and the existing worker routes. Findings carry
  `[auto-review]` for task grouping. Route by actual edit, including prose
  and structure-only edits. Pass the full site list. One unit may cover related
  IDs that share a patch and proof. Return evidence for each source finding.

- In correct mode, route the exact previously applied IDs the caller sends
  back. Require each original applied commit and evidence, the reviewer's
  correction, and current HEAD. Verify the corrective commit and focused proof.

- Pass any caller-required commit trailer to the worker before it commits. Verify
  the trailer when accepting the SHA.

- Return each selected ID with its status, applicable SHAs and focused proof.
  Return final HEAD and the §6 branch-validation result. Report any result
  that lacks proof. In both modes, defer §5 for these findings until the caller
  settles the batch. This keeps provisional outcomes out of the learning queue.

## Finalize settled fixes

- In finalize mode, accept only the requested IDs with final results and evidence.
  Confirm the commits and proof match the finding and still exist at the expected
  HEAD. Apply the §5 verdict annotations once to settled results, using the final
  corrective SHA if one landed. Keep unresolved IDs marked.

- Return the final per-finding record inputs with PR source and mark provenance.
  The caller appends the learning record once with its PR thread proof key.
  Skip the standalone done marker in every handoff mode.
