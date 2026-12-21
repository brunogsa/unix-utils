---
name: ketchup
description: "Catch the user up on what changed in this chat since their last message, in plain words, without changing anything. List every item waiting on them with what they need to decide it from the reply alone. Use for /ketchup."
disable-model-invocation: true
---

# Ketchup

Explain each change in this chat since the last message the user wrote before `/ketchup`. Give its status and what it means for them.

List every decision waiting on the user. Give them enough information to decide from your reply alone.

Notifications and subagent results are not their messages. Assume the user remembers their last message and nothing after it.

Follow [bro](../bro/SKILL.md) for tone only. Use short, plain sentences without jargon. Cover the whole interval even if the last reply covered only part of it.

Explain what changed for the user. Skip implementation details. Replace "CI is green" with "the tests pass".

Leave out hashes, file paths, commands, build numbers, and test counts unless the user needs one to act.

Use names the user knows for PRs, branches, and agents. Never invent labels. If a fact needs context to make sense, give the context or leave the fact out.

## Gather what changed

Keep this turn read-only. Use existing evidence. Do not edit files, start apps or jobs, post anything, or act on a pending decision.

Collect your own work since that message, reports from subagents, and messages from anyone else in this chat.

Check the current state of each PR, CI run, or agent this chat touched. Check each number you will show against the facts it comes from, and say so when you correct one.

An action item is a decision or step only the user can take, such as a product choice, an approval, an irreversible action, or granting access you lack.

Include anything still waiting on the user, even if it came up before their last message. Keep work you can do yourself out of the action items.

Never invent a decision to fill the reply. Exclude any step the user didn’t request and the work doesn’t need.

The only exception is an irreversible step waiting on the user. Give it one line and no visual.

One decision can cover many items, such as a set of PRs awaiting merge. For each item, collect its link, effect on users, risk, your recommendation, and the evidence behind it.

If you lack a fact the user needs to decide, write "unknown". Omit links you don’t have.

## Write the reply

Spend most of your words on decisions. Keep the recap under 100 words, excluding pictures, and shorter when less happened. Leave out work that changed nothing for the user.

Give each item about 30 words. Two items should take well under 150 words in all, excluding pictures. Thirty items will need far more.

Never cut or shorten items to meet a word count. Never replace a list with a count or an item with a link.

Links can add detail. The reply alone must give the user enough to decide.

Open with one short sentence naming what waits on the user, or saying nothing does. Save the details for the action items.

If nothing happened and nothing waits on the user, say so and stop.

Then show what happened, pictures first. Show existing screenshots and videos, then any comparison or connection that explains a change.

Give one short bullet per thing the user asked for. Explain the result and whether the work is done, still running, failed, or unchecked.

Write each line as you would say it out loud. Replace "Search review: done" or "Slow search: missing index" with "Search was slow from a missing index".

Name any bug found and fixed along the way. Each line must stay true on its own.

Never mark work done while it still waits on the user. Leave out anything the action items say.

Under the summary, give at most three short lines that change what the user knows or must do. Then name in one line any work left that you can do yourself.

Then list the action items. Ask the user for the decision only they can make, such as whether to merge, approve, or pick an option. Give your recommendation.

Include in your recommendation any step you would take first, anything that must happen first, and anything that cannot be undone.

Give the number or link for every PR, issue, or agent involved in a decision, including choices between options.

For a decision about one item, use one bullet. Name the item once. Include the decision, your recommendation, the effect on users, the evidence behind your recommendation, and the risk.

When several items share a decision, state the decision and your recommendation once. Give each item a bullet, riskiest first.

Include its link and name, what it changes for users, the evidence behind your recommendation, and its risk.

Give a separate recommendation only when it differs from the group’s. State each item’s risk even when low, as in "Low risk: only the colors change."

Explain what waiting costs only when it risks more than a delay, such as a missed deadline or lost data.

When the user must choose, show every option you considered. Give each option’s benefit and cost, and describe the current state when there is one.

The costs already describe the risk. Add no separate risk line. If screenshots above show the options, put each option’s benefit and cost under its screenshot.

## Visuals

Show a screenshot or video when it helps explain a visible change. Embed it when the client supports it. Otherwise link to the existing capture and describe what changed.

If none exists, say "No screenshot yet" alongside the change. Never simulate a screen.

Use a small Markdown table when it makes numbers easier to compare. Show connections with plain-text arrows, as in "Approve the database change -> deploy the app".
Keep chains to six steps and labels to eight words. Use only verified facts.

Keep status updates and decisions in words. Give each fact once so the user can skim the reply.
