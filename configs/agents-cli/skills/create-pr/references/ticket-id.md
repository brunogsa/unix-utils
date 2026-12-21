# Ticket ID - resolving the Jira/Linear prefix

Read this in step 1 of every `create-pr` run and in any skill that dispatches `pr-creator`. Use the same ticket ID for the title and body.

`pr-finalizer` prefixes the title with the resolved ID as `[<ID>] <Title>`. `pr-writer` uses that ID in the `## Jira link` bullet.

## Candidates

- Look for an ID from the caller or session, a branch key (`feat/acme-2947_x` → `ACME-2947`) or a key or URL in any matching spec or plan.

- Search the spec and plan for keys and URLs (`atlassian.net/browse/KEY-N`, `linear.app/.../issue/KEY-N`) with grep. Never read the full files here. The step 2 agent does that.

- Exclude `<parent>` and tokens like `UTAC-N`, `DTAC-N`, `PR-N` and `UTF-8` when identifying tickets.

## Resolution

- If the caller supplied an ID or "none", use that answer. Never ask again.

- Use the ID automatically only if you found exactly one and are confident. If you found none, several or are unsure, ask **(D) Ticket ID** during step 1’s interview.

- For (D) with candidates, offer up to 3 IDs. Mark the strongest `(Recommended)` and include `No ticket`. Users can type an unlisted ID in Other.

- For (D) without candidates, offer `No ticket (Recommended)` and `Has one, add it later`. The latter means using a plain title now and renaming it on GitHub.

## Subagent callers

- `pr-creator` runs `create-pr` as a subagent that cannot ask, so its caller resolves the ID up front and passes it, or "none".

- `implement` resolves the ID during its §1.2 interview if the user chooses a draft PR. Ask (D) in a follow-up call only if the rule above leaves it open.

- For a stack, pass the same ID to every PR.
