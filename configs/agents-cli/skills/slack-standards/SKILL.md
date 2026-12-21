---
name: slack-standards
description: "Layout rules for any Slack message Claude writes - a draft, a send, a scheduled post, a thread reply, or text the user pastes into Slack. Load before calling slack_send_message, slack_send_message_draft or slack_schedule_message."
user-invocable: false
instructions-budget: 5
---

# Slack standards

Follow the language rule in the global AGENTS.md. Use PT-BR for the user's team.

## Layout

- [Instruction] In Slack messages, replace every Markdown table with one bullet per row.
  - [Why] The user rejected a table in a Slack draft, and Slack's mrkdwn reference lists no table syntax.

  - [Example] Bad: `| status | FAILED |` rows under a `|---|---|` line. Good: `- status: FAILED`.

- [Instruction] Put each Slack code block's opening ```` ``` ```` and closing ```` ``` ```` alone on separate lines.
  - [Why] Slack displayed a draft with JSON on the opening fence's line as an attachment instead of a code block.

  - [Example] Bad: ```` ```{"status": "FAILED"}``` ```` on one line. Good: the opening fence alone, the JSON lines, then the closing fence alone.

## JSON payloads

- [Instruction] Format authored JSON payloads in Slack using the [shared JSON rule](../check-doc-format/SKILL.md).
  - [Why] Short payloads fit on one line and longer payloads remain easy to scan field by field.

- [Instruction] Keep only the JSON fields needed to answer the question in the Slack message.
  - [Why] Readers must skip each extra field to find the evidence.

- [Instruction] Copy each JSON field name and value verbatim from its source. Omit any field you would otherwise shorten, rename, or reformat.
  - [Why] An edited value no longer matches the log line the reader needs to verify the evidence.

  - [Example] Bad: the first block below, one line with every field the logger wrote.

  - [Example] Good: the second block keeps only the fields that answer "why did this agreement fail to sync?" It preserves their names and values in compact JSON.

```
{"time":"2026-11-12T14:03:22Z","level":"error","pid":41,"hostname":"ip-10-0-1-12","agreementId":"a1b2","status":"FAILED","reason":"missing shipping type"}
```

```
{"agreementId":"a1b2","status":"FAILED","reason":"missing shipping type"}
```
