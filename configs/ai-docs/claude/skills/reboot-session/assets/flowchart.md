# reboot-session - flow overview

Human-facing overview for auditing the flow at a glance. Non-authoritative - the numbered steps in [`../SKILL.md`](../SKILL.md) win on any conflict. Regenerate this file whenever the skill's flow changes.

Two renderings of the same flow, kept cross-checkable on purpose. The `# N` comments in the pseudo-code are the diagram's node ids, so an id with no matching comment is drift.

## Pseudo-code

Python-shaped for readability only; nothing here runs, and the function names stand for steps this skill performs, not real APIs.

```python
# 1 · Entry: /reboot-session, or the user asking for the same thing
def reboot_session():
    # 2 · Step 1 - printenv TMUX, before touching any task
    if not inside_tmux():                                   # 3 · inside tmux?
        return stop("needs tmux")                           # 3a · offload nothing

    # 4 · Step 2 - head-only state becomes tasklist entries;
    #     findings and decisions go to notes.md
    flush_head_state()

    # 5 · Step 3 - while the tasks still exist: tasklist read each
    #     in_progress task, read metadata the offload drops, note
    #     mid-run skills, git branch/HEAD/status per worktree,
    #     and the user's standing constraints
    facts = gather_prompt_facts()

    # 6 · Step 4 - offload-tasklist --file <scratchpad>/reboot-tasklist.md
    #     with every pending and in_progress id, minus this skill's
    #     own [Reminder] entries
    if not offload_every_open_task():                       # 7 · append succeeded?
        return stop("append failed")                        # 7a · nothing moved, launch nothing

    # 8 · Step 5 - wait for the offload sweeper's completion notification
    wait_for_sweeper()

    while True:
        # 9 · Step 6 - write reboot-handoff.prompt.md from the template
        prompt = write_prompt(facts)
        if size(prompt) < 32 * 1024:                        # 10 · under 32 KiB?
            break
        point_at_files_instead_of_pasting(prompt)           # 10a · then rewrite

    # 11 · Step 7 - lateral-session launch, this session's CWD,
    #      no worktree lines
    if launch(cwd(), prompt) != 0:                          # 12 · exited 0?
        # 12a · tasks sit only in reboot-tasklist.md
        return offer("/import-tasklist --file <scratchpad>/reboot-tasklist.md")

    # 13 · Step 8 - tell the user the window-closed line, stop working
    #      the goal here, never read the new window back; if the user
    #      reports the window closed at once, relaunch with the same
    #      prompt or import reboot-tasklist.md here
    return hand_over()
```

## Flowchart

```mermaid
flowchart TD
  n1(["1. /reboot-session"]):::start
  n2["2. Step 1 · printenv TMUX"]
  n3{"3. Inside tmux?"}
  n3a(["3a. Stop: the reboot needs tmux;<br/>offload nothing"])
  n4["4. Step 2 · Write head-only state:<br/>tasklist entries, notes.md"]:::state
  n5["5. Step 3 · Gather prompt facts while tasks exist:<br/>tasklist read in_progress, metadata, mid-run skills,<br/>git branch/HEAD/status per worktree, user constraints"]
  n6["6. Step 4 · offload-tasklist --file scratchpad/reboot-tasklist.md<br/>with every pending + in_progress id,<br/>minus this skill's own Reminders"]:::skill
  n7{"7. Append succeeded?"}
  n7a(["7a. Stop: report the failure;<br/>nothing moved, launch nothing"])
  n8["8. Step 5 · Wait for the offload's<br/>tasklist-sweeper completion notification"]
  n9["9. Step 6 · Write reboot-handoff.prompt.md<br/>from the template, paths not contents"]:::state
  n10{"10. wc -c under 32 KiB?"}
  n10a["10a. Point at files instead of pasting"]
  n11["11. Step 7 · lateral-session launch:<br/>this session's CWD, no worktree lines"]:::hook
  n12{"12. Launch exited 0?"}
  n12a(["12a. Tell the user the tasks sit only in<br/>reboot-tasklist.md; offer /import-tasklist --file here"])
  n13(["13. Step 8 · Tell the user the window-closed line;<br/>stop working the goal; never read the window back.<br/>Window closed at once: relaunch, or import here"])

  n1 --> n2 --> n3
  n3 -- no --> n3a
  n3 -- yes --> n4 --> n5 --> n6 --> n7
  n7 -- no --> n7a
  n7 -- yes --> n8 --> n9 --> n10
  n10 -- no --> n10a --> n9
  n10 -- yes --> n11 --> n12
  n12 -- no --> n12a
  n12 -- yes --> n13

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```
