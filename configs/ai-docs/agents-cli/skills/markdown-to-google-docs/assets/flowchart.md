# markdown-to-google-docs - flow overview

Human-facing overview for auditing the flow at a glance. Non-authoritative - the numbered steps in [`../SKILL.md`](../SKILL.md) win on any conflict. Regenerate this file whenever the skill's flow changes.

The control flow renders twice: pseudo-code, then a mermaid diagram. Each pseudo-code comment carries the diagram node id it maps to, so a node with no matching comment is drift a `grep` finds.

## Pseudo-code

Function names stand for the assistant's actions, not real APIs.

```python
def publish(md):                                   # 1 · user wants a .md published as a Google Doc
    check_dependencies()                           # 2 · mmdc, pandoc, gcloud with Drive scope
    # 3 · Step 1 · render mermaid to PNG, resolve relative images, run pandoc
    # with the house style: reference.docx, then tablebullets.lua, then listend.lua
    # (--reference-doc / --lua-filter replace a default)
    docx = render_and_build(md)
    if embedded_media(docx) != image_refs(md):     # 4 · media check
        return fix_missing_image()                 # 4a · build exits non-zero; fix the missing image ref
    match ask_user_delivery():                     # 5 · Step 2 · ask the user how to deliver
        case "in place":
            read_target_and_keep_header()          # 5a · files.update replaces all content
        case "new doc":
            pass                                   # 5b · create a new Doc
        case "zero setup":
            return hand_over_docx()                # 5c · manual import, no auth, done
    if needs_drive_auth():                         # 6 · token errors?
        ask_user("gcloud auth login --enable-gdrive-access")  # 6a · the assistant cannot run it
    verify_on_throwaway_doc()                      # 7 · Step 3 · test, export, count, delete to trash
    upload(docx)                                   # 8 · Step 4 · update in place or create
    verify_final_export()                          # 9 · Step 5 · grep -o | wc -l, never grep -c
    trash_scratch_docs()                           # 10 · Drive trash, restorable for 30 days
```

## Flowchart

```mermaid
flowchart TD
  n1(["1. User wants a .md file published as a Google Doc"]):::start
  n2["2. Check dependencies: mmdc, pandoc, gcloud with Drive scope"]
  n3["3. Step 1 · Run render_and_build.py with no style flags.<br/>Renders each mermaid block to PNG, resolves relative images, runs pandoc in the house style:<br/>reference.docx, then tablebullets.lua, then listend.lua.<br/>--reference-doc / --lua-filter replace a default"]:::hook
  n4{"4. Embedded media in the docx equal the image refs?"}
  n4a(["4a. Build exits non-zero: fix the missing image ref, then rebuild"]):::done
  n5{"5. Step 2 · Ask the user how to deliver"}:::gate
  n5a["5a. Fill an existing doc in place.<br/>Read the target first, since files.update replaces all content.<br/>Keep any header the user had"]
  n5b["5b. Create a new Doc"]
  n5c(["5c. Manual import: hand the user the .docx, they upload it to Drive.<br/>No auth, no further steps"]):::done
  n6{"6. Needs Drive auth and token errors?"}
  n6a["6a. Ask the user to run gcloud auth login --enable-gdrive-access.<br/>The assistant cannot do it for them"]:::gate
  n7["7. Step 3 · Verify conversion fidelity once on a throwaway doc:<br/>test, export, count img tags and heading styles, delete it to the Drive trash"]
  n8["8. Step 4 · Upload for real: gdoc_upload.py update with the fileId,<br/>or create a new doc and read its id"]:::dispatch
  n9["9. Step 5 · Export the final doc and confirm diagrams, headings, tables, key text.<br/>Count with grep -o piped to wc -l, never grep -c"]
  n10(["10. Delete scratch docs: they go to the Drive trash, restorable for 30 days"]):::done

  n1 --> n2 --> n3 --> n4
  n4 -->|"no"| n4a
  n4 -->|"yes"| n5
  n5 -->|"in place"| n5a --> n6
  n5 -->|"new doc"| n5b --> n6
  n5 -->|"zero setup"| n5c
  n6 -->|"yes"| n6a --> n7
  n6 -->|"no"| n7
  n7 --> n8 --> n9 --> n10

  classDef start fill:#d4edda,stroke:#28a745
  classDef gate fill:#fff3cd,stroke:#d39e00
  classDef dispatch fill:#d6e9f8,stroke:#2f7fc1
  classDef hook fill:#e2e3e5,stroke:#6c757d
  classDef done fill:#d4edda,stroke:#28a745
```
