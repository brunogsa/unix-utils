---
words-budget: off
lines-budget: off
---

# Markdown to Google Docs publishing flow

Build a Word document with embedded images, then verify the converted Google Doc. The [owning skill](../SKILL.md) defines the workflow.

## Glossary

- **DOCX** is the Word document the build produces and Google Drive converts to a native Doc.

- **Drive token error** means the credentials for a Google Drive operation are missing, expired, or insufficient.

- **`--enable-gdrive-access`** requests Drive authorization. The user grants it when a token error blocks a Drive operation.

- **In place, new Doc, and manual import** are the delivery choices. In-place upload replaces the contents and keeps the URL and history.

- **Mermaid CLI, Pandoc, and Google Cloud CLI** render diagrams, build the Word document, and authorize Drive writes, respectively.

- **PNG** means Portable Network Graphics. The build renders Mermaid diagrams to PNG for embedding.

- **`--reference-doc` and `--lua-filter`** replace bundled style assets. The defaults format tables as bullets and add spacing after lists.

- **Scratch Doc** is a temporary Google Doc used to test whether the Word file converts correctly before replacing content.

## Flowchart

~~~mermaid
flowchart TD
  n1(["1. Request publication of a Markdown file"]):::start --> n2["2. Check Mermaid CLI, Pandoc, and Google Cloud CLI"]
  n2 --> n3["3. Step 1 · Render diagrams, resolve images, and build the DOCX"]:::hook
  n3 --> n4{"4. Embedded media count matches the source image count?"}
  n4 -->|"No"| n4a["4a. Fix the missing image reference and rebuild"]
  n4a --> n3
  n4 -->|"Yes"| n5{"5. Step 2 · Ask the user to choose delivery"}:::gate
  n5 -->|"In place"| n5a["5a. Read target, check existing content, and preserve its header"]
  n5 -->|"New Doc"| n5b["5b. Resolve title and optional Drive folder"]
  n5 -->|"Manual"| n5c(["5c. Hand over the DOCX for manual import"])
  n5a --> n6{"6. Drive token error?"}
  n5b --> n6
  n6 -->|"Yes"| n6a["6a. Ask the user to grant Drive access"]:::gate
  n6a --> n6
  n6 -->|"No"| n7["7. Step 3 · Before a large overwrite, test conversion in a throwaway Doc"]:::hook
  n7 --> n8["8. Step 4 · Update the existing Doc or create a new one"]:::state
  n8 --> n9["9. Step 5 · Export and check images, headings, text, and table count"]:::hook
  n9 --> n10(["10. Move scratch Docs to Drive trash"]):::state

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

## Pseudo-code

Function names represent orchestrator actions. Numbered comments match nodes in the flowchart.

~~~python
def publish(markdown):                                           # 1 ·
    check_dependencies()                                         # 2 ·
    while True:
        # 3 · Step 1 · Defaults apply reference.docx, tablebullets.py, then listend.py.
        docx = render_and_build(markdown)
        if embedded_media(docx) == image_refs(markdown):         # 4 ·
            break
        fix_missing_image_reference(markdown)                   # 4a ·

    match ask_user_delivery():                                   # 5 · Step 2
        case "in place":
            # 5a · Read the target and rebuild with its header if one needs preserving.
            target, docx = prepare_existing_target_and_document(markdown, docx)
        case "new Doc":
            target = resolve_title_and_optional_folder()        # 5b ·
        case "manual":
            return hand_over_docx(docx)                          # 5c ·

    while drive_token_error():                                   # 6 ·
        ask_user_to_grant_drive_access()                         # 6a ·
    # 7 · Step 3 · Verify images and headings in the export, then trash the test Doc.
    verify_conversion_before_large_overwrite(docx, target)
    file_id = upload(docx, target)                               # 8 · Step 4
    # 9 · Step 5 · Count HTML matches individually when the export is one line.
    verify_final_export(file_id)
    trash_verification_docs()                                   # 10 ·
~~~
