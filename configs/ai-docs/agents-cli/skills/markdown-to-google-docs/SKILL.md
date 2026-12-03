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

The goal: a Markdown file becomes a native Google Doc that looks hand-made - real heading styles, code blocks, tables turned into bullets and sub-bullets, and every diagram as an embedded image.

Three tempting shortcuts are dead ends; don't waste time rediscovering them:

- **Google Docs "Paste from Markdown" / HTML import** formats text well but **silently strips images**.
  - An uploaded HTML with an inline/base64 `<img>` comes back with an empty `<img>` tag - every diagram is lost. Verified, not assumed.

- **The Google Drive MCP `create_file`** converts uploads to Docs, but only takes content *inline*.
  - A real doc with ~10+ diagrams is a ~1 MB `.docx`; inlining ~1.4 M base64 chars is impractical and corrupts in transit.

  - The MCP also has **no Docs edit API**, so it can't write into an existing doc or position images.

- **Hand-building the Doc via the Docs API** isn't available through the MCP either.

**The one path that works: render Mermaid → PNG, build a `.docx` with images embedded (via pandoc), then upload the `.docx` from disk to the Drive REST API, which converts it to a native Google Doc with images intact.**

A `.docx` carries images as real media parts, so they survive the conversion - unlike HTML.

## Dependencies (check first)

- `mmdc` - Mermaid CLI (`npm i -g @mermaid-js/mermaid-cli` or `brew install mermaid-cli`).
  - Its bundled Chromium renders without a system Chrome.

- `pandoc` - Markdown → `.docx` with embedded media (`brew install pandoc`).

- `gcloud` - authenticated, **with Drive scope**.
  - The default login has only `cloud-platform` scopes; minting a Drive token then fails with `invalid_scope`.

  - The user must run `gcloud auth login --enable-gdrive-access` **once** (interactive, opens a browser).

  - This grants full `auth/drive`, which is required to write into a doc the user didn't create (`drive.file` would not cover that).

  - If a step reports a token error, this re-auth is the fix - ask the user to run it; you can't do it for them.

## Workflow

### 1. Build the `.docx` (no auth needed - do this first)

```bash
python3 <skill>/scripts/render_and_build.py <input.md>
# prints the .docx path on the last stdout line
```

This renders every `​```mermaid​` block to PNG and resolves relative image refs (like `./assets/x.png`) against the markdown's own directory.

It width-constrains images so wide diagrams fit the page, then runs pandoc in the bundled house style.

It prints `image refs: N; embedded media in docx: M` and exits non-zero when the two differ, since a dropped image is otherwise silent.

#### House style (the default, no flags needed)

The command above applies three bundled assets, so every doc looks the same without hand-tuning:

- `assets/reference.docx` - pandoc reference doc copied from a house-style Google Doc.
  - Poppins Light body, 1.12 line height, and 0.5in side and 0.75in top/bottom margins.

  - 6pt after a paragraph or a list, and no gap inside a list.

- `assets/tablebullets.lua` - converts tables without merged cells to bullets and rejects tables with merged cells.
  - Each row becomes a top-level bullet holding its first cell; each other column becomes a sub-bullet `<header>: <value>`, skipping empty cells.

  - A table caption becomes a paragraph before the list.

  - A Google Docs table is hard to read and edit at doc width, and its rows don't scan like a list.

- `assets/listend.lua` - tags the last paragraph of each top-level list item, sub-bullets included, as "List End".
  - A gap then follows each item and none falls inside it.

The filters run in that order: tablebullets, then listend.

- **Override:** `--reference-doc PATH` and repeatable `--lua-filter PATH` replace the matching default rather than append to it.
  - A path that is not a file exits with `house-style file not found: ...`.

- **Regenerate the reference doc:** run `pandoc -o default-ref.docx --print-default-data-file reference.docx`, then `python3 <skill>/scripts/mkref.py default-ref.docx out.docx [body]`, with the body size in half-points.

### 2. Use the requested delivery method or ask when it remains open

Filling an **existing** doc in place needs the Drive re-auth above; a zero-setup fallback exists. If the caller has not chosen a method, surface both:

- **Fill an existing doc in place** - same URL, sharing, and revision history are kept; the doc's content is replaced.
  - Best when the user gave you a specific doc link. Needs the `--enable-gdrive-access` re-auth.

  - **`files.update` replaces all content**, so check the target isn't holding work the user wants to keep (read it first; a placeholder with a "TODO: paste content" note is the green light).

  - Preserve any small header the user had (e.g. a link to the canonical source) by injecting it near the top of the markdown before building.

- **Create a new Doc** - same re-auth, but leaves any existing doc untouched.

- **Manual import (zero setup)** - hand the user the `.docx`; they upload it to Drive and "Open with Google Docs", which auto-converts with images intact.
  - Produces a new doc, no auth. Offer this when re-auth is unwelcome.

### 3. Verify conversion fidelity once (cheap insurance)

Before a big in-place overwrite, push the `.docx` through to a **throwaway** doc and export it back, to confirm images + heading styles survive on this account:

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

Get `<fileId>` from the Google Doc URL: `.../document/d/<fileId>/edit`.

### 5. Verify the result and clean up

Export the final doc and confirm content landed - diagrams, headings, key text, and no tables:

```bash
python3 <skill>/scripts/gdoc_upload.py export <fileId> <scratchpad>/final.html
grep -o '<img ' <scratchpad>/final.html | wc -l          # = expected total count of rendered diagrams and ordinary images; use -o | wc -l, NOT grep -c
grep -oE '<h[1-6]' <scratchpad>/final.html | sort | uniq -c
grep -o '<table' <scratchpad>/final.html | wc -l          # expected 0: every table became bullets
```

Delete any scratch docs you created during verification so the user's Drive stays clean.

`gdoc_upload.py delete` moves a doc to the Drive trash, restorable for 30 days, so a wrong id is recoverable.

## Gotchas worth remembering

- **`grep -c` counts matching *lines*, not matches.**

  - Google's HTML export is often one giant line, so `grep -c '<img '` reports `1` for a doc with many diagrams.

  - Always use `grep -o PATTERN | wc -l` when counting things inside an exported Doc.

- **Width-constrain images.**

  - Sequence and flow diagrams are wide; without a width attr they overflow the page.

  - The build script applies `{width=6in}` by default; tune with `--width` if margins differ.

- **Image paths must resolve at pandoc time.**

  - The build script rewrites relative refs to absolute paths so the working directory doesn't matter; keep that behavior if you edit it.

- **`<placeholder>` text outside code vanished from the Doc.**

  - pandoc read `<data a definir>` as raw HTML, which the docx writer drops with no warning.

  - The build script reads markdown with `-raw_html`, so such text stays literal.

- **A lone image dragged whole diagrams to the next page.**

  - pandoc's `implicit_figures` adds a keep-with-next figure paragraph plus an "ImageCaption" line.

  - The build script reads markdown with `-implicit_figures`, so images stay inline.

- **Code blocks render as a monospace style, including ```jsonc and unknown languages.**

  - Expected, not a bug.

- **Scope matters for in-place edits.**

  - Updating a doc the user didn't create needs full `auth/drive`, not `drive.file`.

  - `--enable-gdrive-access` grants the former.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
