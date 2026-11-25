# Self-AI gate

Step 3d of the fetch in `fetch-cluster-propose.md`: always applied, before user filters.

A candidate item - inline thread, top-level comment, or review-summary body - proceeds only if ALL hold:

- **Not resolved, or resolved with no reply of this skill's.** An inline thread passes when `isResolved == false`, or when it is resolved and no comment holds this skill's reply signature.
  - That signature is `_via Claude Code (`address-pr-comments`)_`, from `reply-patterns.md`, or its `--auto-solve` form from `auto-solve-judge.md`.

  - Why: a reviewer, or the user, may resolve a thread before the skill addressed its note, and only the skill's own signed reply proves a resolved thread was handled.

  - Top-level comments and review-summary bodies have no resolved concept, so they pass.

  - The gate only reads the resolved state: the skill never resolves or reopens a thread.

- **Self-flagged (marker kinds only).** A comment authored by `ME` (`is_self == true`) may hold a line whose first non-blank, non-list-marker token starts with `AI!`, `AI?` or `AI:`.
  - It decides an item's marker kind, never whether the item becomes a finding: an item with no marked note still does.

  - The match is case-insensitive; the colon is optional after `AI!`/`AI?` and required on `AI:`, so "AI-generated" or "AIM" never matches.

- **Not already answered.** An item is already answered, and dropped, per its kind:
  - Inline thread, ordered by `createdAt` over every page of comments: answered by the latest-comment rule below, signed or not.
    - Why: step 9 posts dictated replies unsigned, and they are still answers.

  - Opened by someone else: answered once the thread's latest comment is `ME`'s.

  - Opened by `ME`: answered once `ME` replied to someone else's reply, or once the latest comment is this skill's traced reply.

  - Top-level comment or review summary: a later issue comment by `ME` (`created_at`) holding step 9's reply prefix from `reply-patterns.md`.

  - That prefix is `re: <that comment's html_url> - `, including the trailing ` - `.
    - Why: the delimiter keeps `re: ...#issuecomment-12` from matching a reply to `#issuecomment-123`.

  - A new marked note posted after that reply makes the item a candidate again, because the user is asking for more.
    - Why: a reply means a prior run addressed the marker, and the user resolving threads by hand must not be the only thing that stops a re-run.

- **Not pr-review's guide comment.** A top-level comment whose body opens with `<details>` then `<summary><strong>Guia de review</strong>` is the guide `code-review-guide` posts, and it makes no finding.
  - Why: it is a reading aid for reviewers, not a request to the developer, and its posting script wraps every guide this way.

Tag each such marker `command` for `AI!`, `note` for `AI:` (a note the AI judge weighs, per the shared mark grammar), `question` for `AI?`. A comment holding several marked lines yields one tagged marker per line, each with its own sub-step and reply decision.

Drop anything failing a check before clustering: no reply is owed and no cluster entry exists. Failing the resolved check (a resolved thread holding a signed reply of this skill's) or the guide-comment check is silent; an item dropped as already answered is listed in the proposal block's `Dropped as already answered` section.

Why: a later `ME` comment is not proof the marker was handled - it may be the user's own hand-typed reply to the reviewer while their `AI!` command is still undone - so the drop stays visible and reversible.
