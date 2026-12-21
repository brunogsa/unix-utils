---
words-budget: off
lines-budget: off
---

# Reboot session flow overview

Reboot moves the goal and open tasks to a fresh tmux window in the same checkout. The [reboot-session skill](../SKILL.md) defines the workflow.

Numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **32 KiB prompt limit** means the handoff prompt must be smaller than 32 kibibytes (32,768 bytes).

- **Closed-window recovery** uses the command in the handoff to relaunch with the same prompt if the new window closes before import.

- **`--file`** points offload and import at the same dedicated tasklist file.

- **Handoff prompt and lateral session** work together. The prompt records the goal and links to relevant material. The new session starts by importing tasks in the same checkout.

- **HEAD** is the checked-out Git commit. The handoff records it alongside each worktree's branch and status.

- **Offload and tasklist sweeper** save open tasks in `reboot-tasklist.md`, then remove duplicates and renumber the saved tasks before import.

- **`pending` and `in_progress`** mean queued and active. Reboot passes both sets of IDs to the skill that saves the tasks.

- **`[Reminder]`** marks a step still to do. Reboot excludes its own reminders and transfers those of other skills.

- **Scratchpad** holds the session notes, handoff prompt, and dedicated tasklist file.

- **tmux** hosts both sessions. The `TMUX` environment variable tells the skill whether it can open a window.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  offload["Record state and offload"]:::start
  handoff["Prepare and launch the handoff"]
  stopped(["Report why reboot stopped"])
  recovery(["Use saved tasks to relaunch or import here"])
  active(["Fresh session continues the goal"])

  offload -->|"Offload succeeds and the sweeper finishes"| handoff
  offload -->|"Outside tmux or task save fails"| stopped
  handoff -->|"New session launches"| active
  handoff -->|"Launch fails or the window closes"| recovery

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Record state and offload

Continue to [Prepare and launch the handoff](#prepare-and-launch-the-handoff) after the sweeper finishes.

```mermaid
flowchart TD
  n1(["1. Run /reboot-session or ask to start a fresh session"]):::start
  n1 --> n2["2. Step 1 · Check the TMUX environment variable"]
  n2 --> n3{"3. Inside tmux?"}
  n3 -->|"No"| n3a(["3a. Report that reboot requires tmux and stop before offloading"])
  n3 -->|"Yes"| n4["4. Step 2 · Record needed state as tasks and save findings and decisions"]:::state
  n4 --> n5["5. Step 3 · Gather task metadata, mid-run skills, Git state, and user constraints"]
  n5 --> n6["6. Step 4 · Offload open IDs to reboot-tasklist.md, excluding this skill's reminders"]:::skill
  n6 --> n7{"7. Offload append succeeded?"}
  n7 -->|"No"| n7a(["7a. Report the append failure and stop before launching"])
  n7 -->|"Yes"| n8["8. Step 5 · Wait for tasklist-sweeper completion notification"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Prepare and launch the handoff

The completed sweep makes the tasklist safe to import.

```mermaid
flowchart TD
  n9["9. Step 6 · Write reboot-handoff.prompt.md with absolute paths and task titles"]:::state
  n9 --> n10{"10. Prompt under 32 KiB?"}
  n10 -->|"No"| n10a["10a. Shorten the prompt by pointing to source files"] --> n9
  n10 -->|"Yes"| n11["11. Step 7 · Launch lateral-session in the same checkout with import first"]:::skill
  n11 --> n12{"12. Launch exited 0?"}
  n12 -->|"No"| n12a(["12a. Report tasks in reboot-tasklist.md and offer import in this session"])
  n12 -->|"Yes"| n13["13. Step 8 · Share the closed-window recovery line and hand over the goal"]
  n13 -.->|"User reports the window closed at once"| n13a(["13a. Relaunch with the same prompt or import here at the user's preference"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

The function names describe what the agent running the reboot does. This example cannot run.

```python
# 1 · /reboot-session or an equivalent request
def reboot_session():
    tmux = printenv("TMUX")                               # 2 · Step 1
    if not tmux:                                          # 3 ·
        return report_tmux_required()                     # 3a ·

    # 4 · Step 2 · Save one task per needed state and write findings to notes.md.
    flush_session_state()
    # 5 · Step 3 · Gather active tasks, metadata, mid-run skills, user constraints,
    # and branch, commit and short status for each worktree.
    facts = gather_handoff_facts()

    # 6 · Step 4 · Send every pending and in_progress ID except reboot reminders.
    append_result = offload_tasklist(file=scratchpad / "reboot-tasklist.md")
    if append_result.failed:                              # 7 ·
        return report_append_failed()                     # 7a ·

    wait_for_sweeper_notification()                       # 8 · Step 5
    while True:
        # 9 · Step 6 · Use absolute paths and task titles in the handoff template.
        prompt = write_handoff_prompt(facts)
        if size(prompt) < 32 * 1024:                       # 10 ·
            break
        facts = replace_pasted_content_with_paths(facts)   # 10a ·

    # 11 · Step 7 · Use the current working directory and no new worktree.
    result = lateral_session_launch(cwd(), prompt)
    if result.exit_code != 0:                             # 12 ·
        return report_and_offer_import_here()              # 12a ·

    # 13 · Step 8 · Give the recovery line and stop working this session.
    # The new window owns the goal and needs no readback.
    hand_over()
    if user_reports_window_closed_at_once():
        return relaunch_or_import_here_at_user_preference()  # 13a ·
```
