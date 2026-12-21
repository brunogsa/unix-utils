# Session-sweep mode (default)

Load this file only for session-sweep mode in step 1. This includes an empty argument, `this session`, `current session` and equivalent requests.

## Extract session feedback and confirm the survey

**Read feedback from the transcripts on disk.**

Compaction replaces earlier turns in context with a summary that can omit the user's exact corrections.

The JSONL transcript retains those turns because compaction only appends to it. Run the extractor.

```bash
python3 ~/.claude/skills/improve-from-user/scripts/extract-session-feedback.py
```

The default 7-day window captures corrections that still matter days later and usually fits in one context.

Pass `--since <days>` to widen or narrow the window, e.g. a deliberate quarterly sweep:

```bash
python3 ~/.claude/skills/improve-from-user/scripts/extract-session-feedback.py --since 30
```

- Include answers to "ask me" questions that correct a recommendation, such as a different option, free text or notes. This captures corrections during `to-spec` and `to-plan` interviews.

The running session's own transcript is always excluded, even when it otherwise qualifies.

The extractor uses `$CLAUDE_CODE_SESSION_ID` to exclude the current session so a request like "go mine my sessions" does not count as feedback.

Before it emits any session content, the extractor prints a corpus survey: qualifying file count, real user turn count, and an estimated token count.

Confirm with the user that this estimate looks right before mining proceeds.

Checking the estimate before reading transcripts can prevent an unexpectedly large run.

## Escalate large surveys to background subagents

When the survey estimates more than about 80k tokens, delegate the transcript reads to background subagents.

Dispatch one background `agent(subAgent=general-purpose, title=Extract feedback items from transcript slice, model=sonnet)` per file slice. Budget about 40k estimated tokens per slice.

Half the escalation threshold leaves each agent room to process its input.

Use no separate limit on agent count. `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` already limits concurrency.

Each agent runs the extractor over its own slice and returns its unified-format items.

Retry a failed slice once.

If the retry fails, report the slice as unmined and list its files. Distinguish this failure from a completed read that found no feedback.

Below about 80k tokens, read the extractor output for every qualifying transcript inline without dispatch. This is typical for the 7-day default.

## What the extractor's output contains

The extractor groups its output by session in session order.
- **Verbatim user turns + next action** preserve feedback across compactions. Look for corrections in the raw input.

- **Compaction boundaries** mark where compaction summarized the session.

Prefer the extractor's verbatim text over your memory wherever they disagree.

Include the last turn or two still in context. The sweep excludes the current session, and its transcript can lag the conversation.

After the read stage, use steps 2 through 4 of SKILL.md to cluster recurring findings and rank each by the number of sessions that raised it.

Ranking requires all qualifying sessions together.

## Moments to capture and their fields

Then list moments covering:
- Bugs that were found and fixed
- Code patterns that were corrected
- Workflow or process feedback from the user
- Design decisions and their rationale
- Anti-patterns that were identified
- Testing strategies that worked well
- Documentation or communication improvements
- Any user correction of the AI's approach or assumptions

Per-item field hints (the unified format is documented in SKILL.md):
- **Source** includes the extractor's session header and `[line N]`. Indicate when Claude initiated the action without a user prompt.

- **Verbatim** preserves the user's exact words, typos, casing and emphasis. Never paraphrase. If Claude initiated the action, write `(Claude-initiated - no user quote)`.
- **Context** describes what Claude was doing, the misunderstanding or gap, and relevant file paths or commands.
- **Outcome** records actual changes, decisions and discoveries. Omit proposals that went no further than discussion.
- **Lesson drawn** states a general principle in one sentence. Replace "we fixed X" with "Y pattern leads to Z bug."
