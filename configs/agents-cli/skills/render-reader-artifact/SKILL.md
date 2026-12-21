---
name: render-reader-artifact
description: "Route a reader-facing artifact to Markdown, Google Docs, or an interactive page (hosted Artifact or local HTML), and produce it. Use before any report, review, research synthesis, or reader-facing doc - even if HTML was not mentioned."
user-invocable: false
---

# Render a reader-facing artifact

Choose the format that makes it easiest for readers to review the material and act on it.

Use Markdown by default. Consider an interactive page only when readers will **read it once**, nobody needs to maintain it and its layout or controls save readers time.

Readers spend more time reviewing the material than you spend generating it. Use extra tokens only when doing so saves readers time.

## Walk the format router before producing a reader-facing artifact

```mermaid
flowchart TD
  start(["AI about to produce<br/>a reader-facing artifact"]):::start

  start --> q1{"Committed, in a PR,<br/>hand-edited, or re-fed to an LLM?"}
  q1 -->|"yes"| md["Markdown<br/><br/>specs, plans, SKILL.md,<br/>CLAUDE.md, verify notes"]
  q1 -->|"no"| q2{"Need others to<br/>comment / give feedback?"}
  q2 -->|"yes"| gdocs["Google Docs<br/>« markdown-to-google-docs »"]
  q2 -->|"no"| q3{"Adds interactivity / layout your MD renderer<br/>lacks, AND > ~50 lines / 500 words?"}
  q3 -->|"no"| md
  q3 -->|"yes"| propose["Propose interactive page<br/>generate on user OK"]
  propose --> q4{"Content OK to publish<br/>to claude.ai hosting?"}
  q4 -->|"yes"| artifact["Artifact tool<br/><br/>« artifact-design » first;<br/>« dataviz » before any chart"]
  q4 -->|"no"| local["Local single-file HTML<br/>never committed"]

  share(["Share an existing .md<br/>with a non-renderer-haver"]):::start
  share --> script["Static render script<br/><br/>md to single-file HTML"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

Check these four conditions in order.

### Gate 1 - Lifecycle exclusion routes living docs to Markdown

Use Markdown for anything people will commit, include in a PR, edit by hand or feed back to an LLM. Skip the interactive page proposal.

This covers specs, plans, SKILL.md, CLAUDE.md edits, README, HLD/LLD design docs, and verification notes.

CSS, HTML tags and JavaScript distract an LLM that uses the document to implement a change. They also make manual edits and inline comments harder.

The user rejected a native HTML spec on first review because it offered nothing beyond the neovim Markdown renderer.

Keep the original in Markdown so you can regenerate any interactive view from it.

### Gate 2 - Feedback need routes to Google Docs

Use `markdown-to-google-docs` when others need to comment or give feedback.

Google Docs supports comments directly. HTML would require hosting and a widget, so reserve it for reading and interaction.

### Gate 3 - Capability test AND one-screen floor, both required

Propose an interactive page only when it meets **both** conditions.

- **Capability test**. The page offers a layout or controls that neovim's Markdown renderer lacks, such as sorting, filtering, collapsible sections, tabs or adjustable settings. Appearance alone never qualifies.

- **One-screen floor**. The document exceeds ~50 rendered lines or ~500 words. Keep shorter documents in Markdown even if they include a table or static diagram.

A static diagram alone never justifies an interactive page. If readers cannot follow a dense diagram, split it using `mermaid-diagrams`.

Only diagrams that require zoom, pan or toggle controls pass the capability test. A large image that cannot be split may qualify.

Neovim already renders styled prose, tables and static Mermaid diagrams. Reproducing these in an interactive page spends tokens without saving readers time.

Size alone would qualify long static documents that neovim already handles. A new control alone would justify a separate file even for a tiny example.

### Gate 4 - Hosted Artifact by default; local HTML only when hosting is wrong

Use the native **Artifact tool** by default. It hosts versioned pages at shareable URLs. Pages adapt to the theme, and the content security policy (CSP) requires each page to be self-contained.

- Load the required `artifact-design` skill before writing the page. Load `dataviz` before any chart, graph or dashboard.
- Publishing sends content to claude.ai for external hosting. Ask for permission in the proposal below.

Use a **local single-file `.html`** when Codex lacks the native Artifact tool or hosting is unsuitable, including when sensitive content must stay local or the page must open offline.

- Run `md-to-html` below to share an existing `.md`. Never reimplement it.
- If you write a local page yourself, keep everything in one file with no external references.
  - Embed CSS in `<style>`, JavaScript in `<script>`, diagrams as inline SVG and images as base64 `data:` URIs.
  - A single external reference can force readers to build the page before they can open it offline.

The HTML and JSON template for recurring reports and other documents is still on hold. See the experiment in `~/unix-utils/workflow-tasks.md`. Republishing with the Artifact tool at the same URL may replace the template.

## Propose first, generate only on user OK

When these checks point to an interactive page, propose it in one line and wait for the user's OK.

Say what readers can do, such as sort and filter findings in ways neovim can't show. Specify whether you propose an Artifact or local HTML.

The user decides whether each page justifies the token cost. For Artifacts, approval also covers publishing to claude.ai. Never generate a page or both formats automatically.

## Generation strategies

### Artifact tool - hosted interactive page

Write the page to a file and publish it with the Artifact tool. To update the page, edit the file and republish at the same URL.

Follow `artifact-design` for how to support themes, adapt to screen sizes, keep the page self-contained and set its favicon. Avoid repeating those rules here.

### Static render - an existing `.md` to single-file HTML

Use the existing converter to share Markdown with someone who lacks a renderer. Never reimplement it.

```bash
md-to-html <input.md> [output.html]   # default output = input path with .html
```

In neovim, `<leader>vM` saves the current `.md` buffer, runs `md-to-html` and opens the result (`open` on macOS, `xdg-open` on Linux). It writes HTML to `/tmp` and keeps it out of the repo.

The converter embeds CSS and converts Mermaid diagrams to inline SVG via `mmdc`. It adds no numbered anchors and reports missing `pandoc` or `mmdc`.

### Mermaid embedding gotcha - applies to Artifact pages and local HTML alike

Render Mermaid to inline SVG with `htmlLabels:false` so labels use native SVG `<text>` instead of `<foreignObject>`.

- `foreignObject` labels have a fixed size. When the diagram scales to fit the available width, those labels can get cut off and show "truncated text".

- Embed the Mermaid runtime only when the diagram itself must remain interactive. This rarely justifies adding megabytes to the page.

## Numbered anchoring for authored pages

By default, number sections or blocks on every hand-authored interactive page, hosted or local. Use a `§N` table of contents, CSS section counters and heading `id`s.

Readers can request "§3.2, do X" without copying text. The number identifies the block to edit.

The `md-to-html` converter is exempt because it only changes format. Specs and plans already have numbered sections in their Markdown source.

## doc-standards apply - check the prose, not the markup

Apply all `doc-standards`, including the same density caps, to interactive pages that replace a `.md`.

Check the rendered **prose**.

- For **HTML converted by pandoc** that contains only the document content, pass the `.html` file to [check-doc-format](../check-doc-format/SKILL.md) for a density check.

- For **pages you write** with embedded CSS or JavaScript, remove `<style>` and `<script>` blocks from a copy before checking its density.
  - One minified `<style>` line can exceed 18,000 characters and trigger a false density violation.

Density caps measure how much prose readers must process. Exclude inline CSS, JavaScript and data.

## Never commit an HTML artifact

Never stage or commit local HTML artifacts or Artifact page sources. Never attach them to a PR. Only the Markdown source, if any, belongs in version control.

Committing a page meant for a single reading gives reviewers extra work and can leave outdated HTML in files that people or an LLM will use again.

## Artifact routing - concrete verdicts

| Artifact | Format | Why |
|----------|--------|-----|
| Spec / Plan | Markdown (numbered sections for comments by §) | People edit the document and pass it back to an LLM. |
| HLD / LLD (long-term design documents) | Markdown + Google Docs for external review | The team commits the document and gathers extensive outside feedback. |
| README / CLAUDE.md / SKILL.md | Markdown | An LLM uses these files as context. |
| brag | Markdown | Neovim already displays this structured prose. An interactive page would add no controls or layout features. |
| Performance / consistency check reports | Markdown | The reports fit on one screen. |
| auto-review / pr-review report | Markdown | `address-verdicts` re-reads it and annotates APPLIED/SKIPPED in place |
| deep-research synthesis | Artifact candidate | It must meet both the capability and size requirements. |
| interactive explanation / dashboard | Artifact (with `dataviz` for charts) | Readers need to interact with the page. |
| large image requiring zoom or pan | Artifact | Readers need to zoom, pan or toggle the view. |
| sensitive interactive report | local single-file HTML | Never publish this content to claude.ai. |
