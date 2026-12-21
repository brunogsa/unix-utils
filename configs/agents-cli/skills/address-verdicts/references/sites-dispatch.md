# Dispatch a fix across multiple sites

- Before dispatching a finding with a `**Sites file**:` line, run `get-fix-apply-list.py --sites <verdict>`.
  - Give the agent the complete list of sites for that finding so the fix covers every site.
  - [Why] When the same bug occurs in several places, the finding's body may list only some of them.

  - On exit 1 (`sites file missing: <path>`), record Failed to apply and assign no agent to that finding. Continue with the others.

    See Sites file missing in `references/outcome-reopening-and-failures.md`.
