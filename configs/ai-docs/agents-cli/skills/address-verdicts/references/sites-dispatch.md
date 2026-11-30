# Dispatch a fix across multiple sites

- Before dispatching a finding with a `**Sites file**:` line, run `get-fix-apply-list.py --sites <verdict>`.
  - Pass that finding's full site list into the dispatch, so the fix covers every site.
  - [Why] A bug-class finding's body lists only some of its sites, and the rest stay broken.

  - On exit 1 (`sites file missing: <path>`), record that finding as Failed to apply and dispatch no agent for it; the other findings still go ahead. Detail: `references/outcome-reopening-and-failures.md`, Sites file missing.
