
## Step 5: Q&A + debate (main, in chat)

Send one message (the order `address-ai-comments` step 4 uses) that answers **every** finding the developer marked `AI?` in the verdict file first, composing each answer from the finding and the code at its `path:line` and writing it into the verdict file (`../address-verdicts/references/mark-grammar.md`), then challenges each one marked `AI!` that you disagree with, naming the evidence.

Tie each item to its `path:line`. List the proposal's `Dropped as already answered` items; one the user names by number or URL is a candidate again.

It also lists every `apply` cluster's Rule and Sites, contested or not, and asks for no approval: the "marks are in" message (or the judge under `--auto`) already approved every commit, the push and every reply.

The user wants to be challenged: a command that looks wrong, over-reaching, or already handled gets named out loud, never quietly queued.

Debate rules:

- Mark a question's sub-step done only when the user says it is clear, since an unread answer gets misstated in the reply.

- A bare "ok" while several items are open gets a clarifying question naming the open items - never a guess at which one it closes.

- A conclusion the user names ("change X", "tell the reviewer Y", "drop it") becomes a planned command or reply right away, persisted to the run-state file, with no GitHub round-trip.

- That conclusion gets its own `[Sub-Step]` under the cluster's `[Task]`.

- Wait for a user reply only when this message answered an `AI?` finding or challenged an `AI!` one; with nothing to say, go straight to step 6.

- Leave once a reply, handled, leaves no question or challenge open and changes no decision. A challenge the developer answers can change a decision, but no extra approval round exists.

The "marks are in" message is the single gate for the irreversible writes: `settings.json` runs bypassPermissions, so no commit, push or reply fires a prompt.
