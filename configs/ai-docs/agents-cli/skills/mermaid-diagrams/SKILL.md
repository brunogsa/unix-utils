---
name: mermaid-diagrams
description: "Best practices for writing Mermaid diagrams. Use when writing, reviewing, or editing any Mermaid diagram - sequence diagrams, flowcharts, C4 context diagrams, or any architecture/flow diagram."
---

# Mermaid Diagrams

## Validate before paste - non-negotiable

Run every diagram through `mmdc` before sharing it. A syntax error can leave readers with raw source.

```bash
# Use the session scratchpad.
mmdc -i <scratchpad>/d.mmd -o <scratchpad>/d.svg
echo "exit: $?"   # non-zero = parse error; read the message, fix, re-run.

# Check every Markdown block before committing or opening a PR.
awk '/^```mermaid/{f=1; n++; out="<scratchpad>/d"n".mmd"; next} /^```$/{if(f){f=0; close(out)}} f{print > out}' file.md
for f in <scratchpad>/d*.mmd; do
  printf "%s: " "$(basename "$f")"
  mmdc -i "$f" -o "${f%.mmd}.svg" >/dev/null 2>&1 && echo OK || echo FAIL
done
```

Install if missing: `npm i -g @mermaid-js/mermaid-cli`.

Validate each fenced block independently - one broken block doesn't fail-fast the renderer for the others.

### Diagram complexity

Run `~/unix-utils/configs/ai-docs/agents-cli/scripts/check-mermaid.py <file.md-or-mmd>`.
To enumerate blocks, pass `--extract` and the files.
Before an edit, `--extract-before-edit` tolerates an unfinished fence.
To check only changed blocks, pass their JSON array on stdin with `--changed-blocks-json`.

The edit hook checks changed diagrams. Move long labels into nearby prose.

| Diagram | Nodes | Edges | Words per node label | Words per edge label | Words per note |
|---|---:|---:|---:|---:|---:|
| Flowchart | 16 | 32 | 16 | 32 | |
| C4 flowchart | 32 | 32 | 16 | 32 | |
| Sequence | 4 | 32 | 16 | 32 | 64 |

Put `%% complexity: c4` immediately above the flowchart declaration for C4L1 and C4L2. In a sequence diagram each lane counts as one node, including lanes introduced by messages. Total words help review density. ER and state diagrams still use the render check.

### Split diagrams with the overview first

- Split at phase or component boundaries when a diagram exceeds the node or edge cap.

- Put the overview first. Show each detail as a named node connected by actual handoffs, branches, loops, or relationships.

- Follow with one smaller diagram per phase or component group in overview reading order.

- Match each detail heading to its overview label so readers can trace the connections between diagrams.

### Target renderer

Author against the locally-installed `mmdc` (`mmdc --version`); validate every diagram with it before committing.

- `mmdc` exit 0 is necessary but only sufficient when your publish target renders the same Mermaid version as your local `mmdc`.
- A different target (e.g. GitHub's pinned version) can still reject what passed locally.
- Prefer conservative forms that render identically across versions: quote every node and edge label, and use `<br/>` (never `\n`) for line breaks.
- Bare `\n` renders as the literal characters `\n` on older renderers.

### Common parse traps that pass eyeball review but fail `mmdc`

- **Unquoted parens / brackets inside pipe-delimited edge labels** - `A -->|label (with parens)| B` fails: mermaid reads `(` as the start of a node shape.
  - Fix: quote the whole label - `A -->|"label (with parens)"| B`.
  - Applies to `()`, `[]`, `{}`, and `(())` inside any pipe label.

- **Special characters in node display text** - `:` `(` `)` `&` `/` are usually fine inside `["..."]` but break inside bare `[...]`.
  - When in doubt, wrap node text in double quotes: `node["Foo: Bar (v2)"]`.

- **`;` inside a `sequenceDiagram` message** - `B-->>Q: rethrown as is; the consumer deletes it` fails: the sequence parser reads `;` as the end of the statement.
  - Fix: use a comma or a parenthetical - `B-->>Q: rethrown as is (the consumer deletes it)`.

- **Reserved words as participant ids** - `end`, `note`, `loop` confuse the parser. Alias them: `participant E as end-state`.
- **`<br/>` line breaks** - only work inside quoted strings. Bare `[Foo<br/>Bar]` fails; `["Foo<br/>Bar"]` works.
- **Bare `%%` separator lines spawn a phantom node** - a line that is *only* `%%` renders as a stray node labelled `%%`, and passes `mmdc` with exit 0 (no error).
  - It's a junk box floating in the diagram - give every comment content (`%% --`, `%% ----`), never a lone `%%`.

- **Arrow tokens inside `%%` comments leak into the parse** - a comment like `%% solid (-->) vs dashed (-.->)` emits a phantom `%%` node; the stripper misfires on `-->`/`-.->`.
  - Keep arrow syntax out of comment text - write "solid vs dashed", not the literal arrows.
  - Detection for both: after rendering, `grep -c 'nodeLabel">%%' out.svg` - must be `0`. Exit code alone won't catch these; they're silent.

When `mmdc` reports `Parse error on line N` with a caret:

- The caret points at the first token the parser couldn't accept.
- The actual cause is usually one or two characters before it (the unbalanced `(`, the reserved word, etc.).
- Read the line right-to-left from the caret.

## Glossary

**CRITICAL** In `flowchart.md` and specs or plans with a glossary, each diagram must be clear with the glossary alone.

Prefer a glossary beside each chart or chart family. Use [Glossaries](../doc-sections-standards/SKILL.md) to select and order terms. Use plain labels for secondary concepts.

Read the chart and its glossary with the surrounding prose and pseudo-code hidden to check that each step is clear.

## Naming

Every node, box, or actor must name the actual component it represents - never generic labels.

- **Architecture / context diagrams** - name the actual system, service, or data store.
  - Good: `Integrator API`, `Acme Omicron`, `Postgres: users_db`, `Redis cache`
  - Bad: `Service A`, `Backend`, `DB`

- **Flow / sequence diagrams** - name the actual module, class, function, or service.
  - Good: `UserController`, `AuthService`, `Kafka: order-events`
  - Bad: `Module A`, `Handler`, `Queue`

## Rich node labels - separate the header from the body with a blank line

When a node carries more than its name - vendor tag, responsibilities, status notes, bullets - split the label into a **header** (identity) and a **body** (details) with a blank line: `<br/><br/>`.

- **Header** = what the node *is*: the name, plus an optional `« Vendor »` tech tag on its own line and/or a short alias like `(SeFaz)` / `(Configurador)`.

- **Body** = what it *does* or what's notable: responsibilities, bullets, caveats, migration intent.

- Put the blank line after the **whole** header block (name + vendor + alias), before the first detail.

~~~text
oms["OMS<br/>« Salesforce »<br/><br/>• Orquestração: Pedidos, Invoice<br/>Atenção: acoplado à nuvem SF"]
cgi["CGI (Cadastro Global)<br/><br/>Fonte da Verdade: Escolas, Faculdades<br/>expõe eventos + API"]
~~~

[Why] The blank line lets the eye grab the name first and drop into details only when needed.



- Without the break the name blurs into the bullets - costs one `<br/>`, saves a re-scan per node.
- **Identity-only nodes get no break.** A bare name, or name + short alias (`Receita Federal<br/>(SeFaz)`), has no body to separate - a blank line just floats a lonely subtitle.
  - Apply the break only where a real details/responsibilities block exists.

- A single parenthetical that *renames or expands* the node (`(Loja B2C 2.0)`, `(Sistema Produção Gráfica)`) is part of the header, not the body - it stays attached, no break.
  - A parenthetical that *describes behavior* (a note, a sentence with a verb) is body - break before it.

## Diagram titles - scannable summaries

Pack the title (in `<details><summary>` or heading) with mechanism + payload + flow direction so readers can pre-read and skip the body when not needed.

Pattern + examples: see [`references/diagram-titles.md`](references/diagram-titles.md).

## Edge semantics - source must be the actor

`A --> B` reads as "A performs an action that affects B" - the source must be the **agent doing the work**, not the data origin.

Flowcharts (unlike sequence diagrams) don't enforce this, so it's the most common architecture-diagram bug.

It hits hardest in client-side caching and any framework that intercepts on the receiver side.

The origin can't reach the destination directly - some other actor puts the data there.

```text
Bad   (says "the BFF reaches into the browser cache"):
  GSA --> Cache

Good  (the UI's useQuery hook caches the response it received from GSA):
  UI -->|"useQuery caches the envelope returned by GSA"| Cache
```

Same issue, different domains:
- **Apollo / RTK Query / SWR** - the *client* normalizes/caches; the GraphQL server / REST endpoint never touches the cache.
- **Webhooks landing in a queue** - the HTTP handler (not the external sender) is what enqueues; arrow source is the handler.
- **Database triggers writing audit rows** - the *trigger* is the actor, not the original `INSERT` caller.

When in doubt, **write the sequence diagram first**.

- Lifelines force each message between actually-connected participants.
- If you can't draw `GSA → Cache` directly there, you can't shortcut it in the flowchart either.
- Mirror the sequence's arrow sources into the flowchart.

Reviewer checklist:

- For every edge `X --> Y`, ask: *does X execute the code that affects Y?* If "X provides data some other component then puts into Y", it's mis-sourced.

- Cross-check against any sibling sequence diagram - if the sequence has `A->>B: data; B->>C: write`, the flowchart edge is `B --> C`, not `A --> C`.

## Diagram Type Selection

| Goal | Diagram type |
|------|-------------|
| System boundaries and external actors | `flowchart TD` (C4L1 style) |
| What runs *inside* each system box | `flowchart TD` with `subgraph` (C4L2 style) |
| Step-by-step interaction between components | `sequenceDiagram` |
| Decision flow / branching logic | `flowchart TD` |
| State transitions | `stateDiagram-v2` |
| Data model - entities, keys, cardinality | `erDiagram` |

## Readability Rules

- One diagram = one question answered. Don't try to show everything in one diagram.
- Aim for 5-10 nodes. Above 15, consider the [overview-first split](#split-diagrams-with-the-overview-first).
- Label edges when the relationship isn't obvious from node names alone.
- Use `subgraph` to group related components, not just for visual decoration - but on dense graphs grouping is a trade-off (see Layout below).

- Direction: default to `TD` (top-down) for small flowcharts. For larger / subgraph-heavy flowcharts, **render both `TD` and `LR` and pick the easier-to-read one** (see Layout below). Don't guess.

- Omit flows that are obvious and add noise without adding insight.

### Layout: render alternatives and pick - don't guess

For subgraph-heavy or > 6-node flowcharts, the same nodes and edges render very differently across layout choices. Render the alternatives and judge from the PNG, never guess.

Load [`references/layout-tuning.md`](references/layout-tuning.md) - covers the subgraph keep-vs-flatten trade-off, TD vs LR, and dagre vs ELK (init directive, not frontmatter), each with a render-both-and-compare workflow.

## Reading start point and flow ordering

A static architecture diagram is read like a map: the reader needs to know **where to enter** and, when a flow has multiple steps, **what order to follow them in**.

Load [`references/flow-ordering.md`](references/flow-ordering.md) whenever a reader could otherwise follow the wrong edge first - it covers the `classDef start` entry-point highlight and the numbering scheme for multi-step flows.

It also carries the don't-over-color rule and routes on to the one added / removed / changed legend for to-be, migration and flowchart-diff diagrams.

Use the visible legend conventions in [diagram lifecycle](references/diagram-lifecycle.md) for every diagram using nonstandard markers.

## C4L1 Context Diagram

System under design + external actors. High-level, `flowchart TD`.

Load [`references/diagram-c4l1.md`](references/diagram-c4l1.md) when drawing one - a minimal example, edge-incidence, abstraction level (roles not fields), uniform-pattern for N entities in one role.

It routes on to [`references/diagram-c4l1-strangler-fig-example.md`](references/diagram-c4l1-strangler-fig-example.md) only for a busy diagram - many third-party systems, or a legacy-vs-target split.

## C4L2 Container Diagram

Right level for a plan / tech-design flowchart. Build on the L1, don't redraw from scratch.

Load [`references/diagram-c4l2.md`](references/diagram-c4l2.md) when drawing one - covers example, build-on-L1 rule, and full convention list (subgraph-per-system, naming, cross-boundary edges, container/box caps).

## Sequence Diagram

Show the execution path between code components with `autonumber`.

Use the [overview-first split](#split-diagrams-with-the-overview-first) for sequences with more than four lanes.

Load [`references/diagram-sequence.md`](references/diagram-sequence.md) when drawing one - covers examples and the fan-out / filter-parameter / external-hop rules for implementation contracts.

## Entity Relationship Diagram

Data model at entity level - entities, their keys, and cardinality. Entity names must be real table names, per Naming above.

Load [`references/diagram-erd.md`](references/diagram-erd.md) when drawing one - covers the cardinality glyphs and which side each describes.

It also carries identifying vs non-identifying lines, the mandatory-label parse trap, and the attribute-scope rule.
