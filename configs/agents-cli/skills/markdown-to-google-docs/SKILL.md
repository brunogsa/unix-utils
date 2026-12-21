---
name: markdown-to-google-docs
description: >-
  Publish a Markdown file as a properly-formatted Google Doc with rendered Mermaid
  diagrams and embedded images. Use this whenever the user wants to get a .md file
  (design doc, HLD, RFC, README, spec, notes) into Google Docs - phrases like
  "publish this markdown to Google Docs", "turn this .md into a gdoc", "paste the HLD
  into the google doc with the diagrams rendered", "export this design doc to Docs",
  or "fill this google doc with the content of [file].md". Triggers even when the
  user doesn't say "Mermaid" - it handles plain Markdown too, and renders any
  ```mermaid``` blocks and relative image references it finds. The output is a native
  Google Doc (headings, bold, lists, code blocks; tables become bullets and sub-bullets)
  with every diagram as a real embedded image, created fresh or written into an existing
  doc in place.
---

# Markdown → Google Docs (with rendered Mermaid + images)

## What this solves and why the obvious paths fail

Convert Markdown into a native Google Doc with heading styles, code blocks and embedded diagrams. Convert tables to bullets and sub-bullets.

The following import methods lose images or lack the required editing support.

- **Google Docs "Paste from Markdown" / HTML import** formats text well but **silently strips images**.
  - In a test upload, every inline base64 `<img>` became an empty `<img>` tag. The document lost every diagram.

- **The Google Drive MCP `create_file`** converts uploads to Docs but accepts file contents only as part of the request itself.
  - A `.docx` with about 10 or more diagrams can reach 1 MB. Passing roughly 1.4 million base64 characters inline is impractical and risks corrupting the file during transfer.

  - The MCP also has **no Docs edit API**, so it can't write into an existing doc or position images.

- The MCP also lacks the Docs API calls needed to build the document by hand.

Render Mermaid diagrams as PNGs. Use pandoc to embed them in a `.docx`. Upload the file from disk through the Drive REST API to convert it to a native Google Doc.

The images survive conversion because `.docx` stores them as separate media files.

## Dependencies (check first)

- `mmdc` - Mermaid CLI (`npm i -g @mermaid-js/mermaid-cli` or `brew install mermaid-cli`).
  - It includes Chromium, so you can render diagrams without installing Chrome separately.

- `pandoc` - Markdown → `.docx` with embedded media (`brew install pandoc`).

- Sign in to `gcloud` **with permission to access Drive**.
  - The default login grants only `cloud-platform` scopes. A request for a Drive token then fails with `invalid_scope`.

  - The user must run `gcloud auth login --enable-gdrive-access` **once** and complete the sign-in in a browser.

  - This grants full `auth/drive` access. Editing a document the user didn't create requires this permission. The narrower `drive.file` permission doesn't cover it.

  - If a step reports a token error, ask the user to authenticate again. Only the user can complete the browser login.

## Workflow

The [document builder](scripts/render_and_build.py) creates the local file. The [Drive client](scripts/gdoc_upload.py) handles requested uploads and exports.

### 1. Build the `.docx` (no auth needed - do this first)

```bash
python3 <skill>/scripts/render_and_build.py <input.md>
# prints the .docx path on the last stdout line
```

This renders every `​```mermaid​` block to PNG and resolves relative image refs (like `./assets/x.png`) against the markdown's own directory.

It limits image width so diagrams fit the page, then runs pandoc with the bundled house style.

It prints `image refs: N; embedded media in docx: M`. If the counts differ, the script exits with a nonzero status to warn you that an image may be missing.

#### House style (the default, no flags needed)

The command applies the bundled reference document and two Python filters for consistent formatting.

- Pandoc uses [the house style](assets/reference.docx) as its reference document. It comes from a Google Doc in the house style.
  - The body uses Poppins Light with 1.12 line spacing. Side margins are 0.5 inches. Top and bottom margins are 0.75 inches.

  - Each paragraph or list has 6 points of space after it. There are no gaps within a list.

- [The table filter](scripts/tablebullets.py) converts tables to bullets and rejects merged cells.
  - The first cell of each row becomes a top-level bullet. Each remaining nonempty cell becomes a sub-bullet in the form `<header>: <value>`.

  - A table caption becomes a paragraph before the list.

  - Lists make rows easier to scan and edit when the page is too narrow for the table.

- [The list filter](scripts/listend.py) tags the last paragraph of each top-level list item as "List End", including nested bullets.
  - This adds space between items without adding gaps inside them.

Table conversion runs first so the list filter can tag items created from tables.

- Use `--reference-doc PATH` to replace the default reference document and `--lua-filter PATH` to replace the default filters. You can repeat the filter option.
  - If a path does not point to a file, the script exits with `house-style file not found: ...`.

- **To regenerate the [reference document](scripts/mkref.py)**, run `pandoc -o default-ref.docx --print-default-data-file reference.docx`, then `python3 <skill>/scripts/mkref.py default-ref.docx out.docx [body]`. Give the body font size in half-points.

### 2. Use the requested delivery method or ask when it remains open

If the caller hasn't chosen a delivery method, offer these options. Direct uploads require Drive access. Manual import needs no setup.

- **Fill an existing doc in place.** Keep its URL, sharing and revision history while replacing its contents.
  - Prefer this when the user gave you a specific document link. The user needs to sign in again with `--enable-gdrive-access`.

  - **`files.update` replaces all content.** Read the target first to check for work the user wants to keep. A placeholder with a "TODO: paste content" note permits replacement.

  - Preserve any short header, such as a link to the canonical source, by adding it near the top of the Markdown before building.

- **Create a new Doc.** This requires the same Drive authorization and leaves existing docs untouched.

- **Manual import (zero setup).** Give the user the `.docx` to upload to Drive. They select "Open with Google Docs" to convert the file with images intact.
  - This creates a new document without authorizing the script. Offer it when the user prefers to skip another sign-in.

### 3. Verify conversion fidelity once (cheap insurance)

Before replacing a large document, upload the `.docx` as a temporary Doc. Export it to confirm this account preserves images and heading styles.

```bash
python3 <skill>/scripts/gdoc_upload.py test <docx>            # -> {"id": ...}
python3 <skill>/scripts/gdoc_upload.py export <id> <scratchpad>/check.html
grep -o '<img ' <scratchpad>/check.html | wc -l                       # images embedded?
grep -oE '<h[12][^>]*font-size:[0-9]+pt' <scratchpad>/check.html       # real heading styles?
python3 <skill>/scripts/gdoc_upload.py delete <id>            # to Drive trash, restorable 30 days
```

### 4. Upload for real

```bash
# fill an existing doc in place (same URL):
python3 <skill>/scripts/gdoc_upload.py update <fileId> <docx>

# or create a new doc, named, optionally inside a folder:
python3 <skill>/scripts/gdoc_upload.py create <docx> "<title>" [<folderId>]   # id + webViewLink
```

Find `<fileId>` in the Google Doc URL, as in `.../document/d/<fileId>/edit`.

### 5. Verify the result and clean up

Export the final doc. Confirm that it contains the diagrams, headings and key text and that no tables remain.

```bash
python3 <skill>/scripts/gdoc_upload.py export <fileId> <scratchpad>/final.html
grep -o '<img ' <scratchpad>/final.html | wc -l          # = expected total count of rendered diagrams and ordinary images; use -o | wc -l, NOT grep -c
grep -oE '<h[1-6]' <scratchpad>/final.html | sort | uniq -c
grep -o '<table' <scratchpad>/final.html | wc -l          # expected 0: every table became bullets
```

Delete any scratch docs you created during verification so the user's Drive stays clean.

`gdoc_upload.py delete` moves a document to the Drive trash. If you use the wrong ID, you can restore the document for 30 days.

## Maintenance

For changes to the conversion process, check the tests for the [builder](scripts/test_render_and_build.py), [Pandoc filters](scripts/test_pandoc_filters.py), [style generator](scripts/test_mkref.py) and [Drive client](scripts/test_gdoc_upload.py).

## Gotchas worth remembering

- **`grep -c` counts each matching *line* once, even when it contains multiple matches.**

  - Google's HTML export is often one giant line, so `grep -c '<img '` reports `1` for a doc with many diagrams.

  - Always use `grep -o PATTERN | wc -l` when counting things inside an exported Doc.

- **Limit image width.**

  - Wide sequence and flow diagrams can overflow the page without a width attribute.

  - The build script applies `{width=6in}` by default. Adjust it with `--width` if margins differ.

- **Make sure pandoc can find the images when it runs.**

  - Keep the build script's conversion of relative references to absolute paths. It lets pandoc find images regardless of the working directory.

- **`<placeholder>` text outside code vanished from the Doc.**

  - pandoc read `<data a definir>` as raw HTML, which the docx writer drops with no warning.

  - The build script reads markdown with `-raw_html`, so such text stays literal.

- **A standalone image caused whole diagrams to move to the next page.**

  - Pandoc's `implicit_figures` creates a figure paragraph that must stay on the same page as the following "ImageCaption" line.

  - The build script reads markdown with `-implicit_figures`, so images stay inline.

- **Code blocks render as a monospace style, including ```jsonc and unknown languages.**

  - This is the expected formatting.

- **Check Drive permissions before editing an existing document.**

  - Updating a document the user didn't create requires full `auth/drive` access. The narrower `drive.file` permission is insufficient.

  - `--enable-gdrive-access` grants `auth/drive`.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Don't load it. The steps above take precedence. Regenerate the diagram whenever the flow changes.
