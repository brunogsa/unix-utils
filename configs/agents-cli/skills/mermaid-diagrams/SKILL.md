---
name: mermaid-diagrams
description: "Best practices for writing Mermaid diagrams. Use when writing, reviewing, or editing any Mermaid diagram - sequence diagrams, flowcharts, C4 context diagrams, or any architecture/flow diagram."
---

# Mermaid Diagrams

## Validate before paste - non-negotiable

Run every diagram through `mmdc` before sharing. Syntax errors can expose raw source.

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

If `mmdc` is missing, run `npm i -g @mermaid-js/mermaid-cli`.

Validate each fenced block independently so one broken block cannot prevent checks on the others.

### Diagram complexity

Run `~/unix-utils/configs/agents-cli/scripts/check-mermaid.py <file.md-or-mmd>`. To list the diagram blocks, pass `--extract` and the files.

Before editing, use `--extract-before-edit` if a code block is still open. To check only changed blocks, send them as a JSON array on stdin with `--changed-blocks-json`.

The edit hook checks changed diagrams. Move long labels into nearby prose.

| Diagram | Nodes | Edges | Words per node label | Words per edge label | Words per note |
|---|---:|---:|---:|---:|---:|
| Flowchart | 16 | 32 | 16 | 32 | |
| C4 flowchart | 32 | 32 | 16 | 32 | |
| Sequence | 4 | 32 | 16 | 32 | 64 |

Put `%% complexity: c4` immediately above the flowchart declaration for C4L1 and C4L2. Count every sequence lane as one node, including lanes introduced by messages.

Count all words when checking density. Keep checking that entity relationship and state diagrams render.

### Split diagrams with the overview first

- Split at phase or component boundaries when a diagram exceeds the node or edge cap.

- Put the overview first. Give each detailed diagram a named node. Connect those nodes to show the actual handoffs, branches, loops or relationships.

- Then show one smaller diagram per phase or component group, in overview order.

- Match each detail heading to its overview label so readers can trace the connections between diagrams.

### Target renderer

Check the installed version with `mmdc --version`. Write for that version and validate every diagram locally before committing.

- `mmdc` must exit 0. That suffices only if the publishing platform and local `mmdc` use the same Mermaid version.
- Other versions, including GitHub’s, can reject locally valid diagrams.
- For consistency across versions, quote every node and edge label. Use `<br/>` for line breaks and avoid `\n`.
- Bare `\n` renders as the literal characters `\n` on older renderers.

### Common parse traps that pass eyeball review but fail `mmdc`

- **Quote parentheses and brackets in pipe-delimited edge labels.** Mermaid reads `(` in `A -->|label (with parens)| B` as the start of a node shape.
  - Quote the whole label as `A -->|"label (with parens)"| B`.
  - Applies to `()`, `[]`, `{}`, and `(())` inside any pipe label.

- **Quote special characters in node labels.** The characters `:` `(` `)` `&` `/` usually work inside `["..."]` but break inside bare `[...]`.
  - If unsure, quote the node text, as in `node["Foo: Bar (v2)"]`.

- **Avoid `;` in a `sequenceDiagram` message.** The example `B-->>Q: rethrown as is; the consumer deletes it` fails because the parser treats `;` as the end of the statement.
  - Use a comma or parentheses, as in `B-->>Q: rethrown as is (the consumer deletes it)`.

- **Avoid reserved participant ids.** Names like `end`, `note` and `loop` confuse the parser. Use an alias such as `participant E as end-state`.
- **Use `<br/>` only inside quoted strings.** Bare `[Foo<br/>Bar]` fails. Use `["Foo<br/>Bar"]`.
- **A bare `%%` creates a stray node.** If `%%` appears alone on a line, `mmdc` renders a node labelled `%%` and still exits 0.
  - Give every `%%` comment content, such as `%% --` or `%% ----`.

- **Avoid arrow tokens in `%%` comments.** The parser mishandles `-->` and `-.->` in `%% solid (-->) vs dashed (-.->)` and emits a stray `%%` node.
  - Describe the arrows in words such as "solid vs dashed".
  - After rendering, check both cases with `grep -c 'nodeLabel">%%' out.svg`. The count must be `0` because the renderer exit code misses both errors.

When `mmdc` reports `Parse error on line N`, use the caret to locate the problem.

- The caret marks the first part of the line the parser could not read.
- The cause is usually one or two characters earlier, such as an unmatched `(` or a reserved word.
- Read the line right-to-left from the caret.

## Glossary

**CRITICAL** In `flowchart.md` and specs or plans with a glossary, each diagram must be clear with the glossary alone.

Prefer a glossary beside each chart or chart family. Use [Glossaries](../doc-sections-standards/SKILL.md) to select and order terms. Use plain labels for secondary concepts.

Read the chart and its glossary with the surrounding prose and pseudo-code hidden to check that each step is clear.

## Naming

Name each node, box or actor after the component it represents. Avoid generic labels.

- **Architecture / context diagrams** - name the actual system, service, or data store.
  - Use names like `Integrator API`, `Acme Omicron`, `Postgres: users_db`, `Redis cache`.
  - Avoid `Service A`, `Backend`, `DB`.

- **Flow / sequence diagrams** - name the actual module, class, function, or service.
  - Use names like `UserController`, `AuthService`, `Kafka: order-events`.
  - Avoid `Module A`, `Handler`, `Queue`.

## Rich node labels - separate the header from the body with a blank line

When a node includes a vendor tag, responsibilities, status notes or bullets, separate the **header** from the **body** with a blank line using `<br/><br/>`.

- The **header** gives the name. It may include a `« Vendor »` tag on its own line, a short alias like `(SeFaz)` or `(Configurador)`, or both.

- Use the **body** for responsibilities, bullet points, caveats or the goal of a migration.

- Put the blank line after the **whole** header, including the name, vendor and alias, and before the first detail.

~~~text
oms["OMS<br/>« Salesforce »<br/><br/>• Orquestração: Pedidos, Invoice<br/>Atenção: acoplado à nuvem SF"]
cgi["CGI (Cadastro Global)<br/><br/>Fonte da Verdade: Escolas, Faculdades<br/>expõe eventos + API"]
~~~

[Why] Readers can identify the node before deciding whether to read the details.



- One extra `<br/>` keeps the name separate from the bullets so readers can scan it once.
- **Skip the blank line when the node only identifies a component.** Keep a bare name or a name and short alias like `Receita Federal<br/>(SeFaz)` together.
  - Add the blank line only when the node includes details or responsibilities.

- Keep an alias or expansion like `(Loja B2C 2.0)` or `(Sistema Produção Gráfica)` in the header without a break.
  - Place a parenthetical describing behavior in the body after the break.

## Diagram titles - scannable summaries

In the heading or `<details><summary>`, explain how the data moves, what it contains and where it goes. Readers use this to decide whether to open the diagram.

See [`references/diagram-titles.md`](references/diagram-titles.md) for the pattern and examples.

## Edge semantics - source must be the actor

`A --> B` means "A performs an action that affects B". Start the arrow at the **actor doing the work**, even when the data comes from elsewhere.

Sequence diagrams constrain which participants can exchange messages. Flowcharts lack that constraint, so starting an arrow at the wrong component is the most common error in architecture diagrams.

Check client-side caches and frameworks that intercept incoming messages carefully.

Another component may write the data because its source cannot reach the destination directly.

```text
Bad   (says "the BFF reaches into the browser cache"):
  GSA --> Cache

Good  (the UI's useQuery hook caches the response it received from GSA):
  UI -->|"useQuery caches the envelope returned by GSA"| Cache
```

The following examples identify the actor in each case.
- With **Apollo / RTK Query / SWR**, the client normalizes or caches data. The GraphQL server or REST endpoint never touches the cache.
- For **webhooks**, start the arrow at the HTTP handler that enqueues the data. The external sender only calls the handler.
- For **database triggers**, the trigger writes audit rows. Start the arrow there instead of at the original `INSERT` caller.

When in doubt, **write the sequence diagram first**.

- Each participant has a vertical line. Each message must connect the two participants that actually exchange it.
- If you can't draw `GSA → Cache` directly there, you can't shortcut it in the flowchart either.
- Start each arrow in the flowchart at the same component as in the sequence diagram.

Reviewers should check who performs each write and compare the arrows with related sequence diagrams.

- For each `X --> Y` arrow, check who writes to Y. If X supplies data and another component writes it to Y, start the arrow at the writer.

- Check related sequence diagrams. A sequence of `A->>B: data; B->>C: write` requires `B --> C` in the flowchart. `A --> C` skips the writer.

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

The [complexity check](scripts/check-mermaid-complexity.py) measures diagram size. For maintenance, see the [helper modules](scripts/) and [tests](scripts/tests/).

- Answer one question per diagram.
- Aim for 5-10 nodes. Above 15, consider the [overview-first split](#split-diagrams-with-the-overview-first).
- Label edges when the relationship isn't obvious from node names alone.
- Use `subgraph` to group related components. Avoid decorative groups. In dense diagrams, check whether grouping makes the connections harder to follow, as described below.

- Default to `TD` for small flowcharts. For larger flowcharts or those with many subgraphs, **render both `TD` and `LR` and choose the more readable result**.

- Omit obvious flows that add no information.

### Layout: render alternatives and pick - don't guess

For flowcharts with many subgraphs or more than 6 nodes, render the alternatives and compare the PNGs. The same graph can look different in each layout.

Load [`references/layout-tuning.md`](references/layout-tuning.md) to compare grouped and flat layouts, TD and LR, and dagre and ELK. Enable ELK with the init directive instead of frontmatter.

## Reading start point and flow ordering

Show readers **where to start** in a static architecture diagram and **which steps to follow** in a multi-step flow.

Load [`references/flow-ordering.md`](references/flow-ordering.md) when readers could follow the wrong edge first. It explains `classDef start` and how to number multi-step flows.

It also explains when to limit colors and links to the shared legend for added, removed and changed steps in proposed designs, migrations and flowchart comparisons.

Use the visible legend conventions in [diagram lifecycle](references/diagram-lifecycle.md) for every diagram using nonstandard markers.

## C4L1 Context Diagram

Use `flowchart TD` for a high-level view of the system and its external actors.

Load [`references/diagram-c4l1.md`](references/diagram-c4l1.md) for the example, how to draw arrows, how much detail to show for each role and how to label entities that share a role.

Follow its link to [`references/diagram-c4l1-strangler-fig-example.md`](references/diagram-c4l1-strangler-fig-example.md) only when the diagram shows many third-party systems or separates the legacy system from its replacement.

## C4L2 Container Diagram

For a plan or technical design, expand the L1 diagram to show containers. Avoid redrawing it from scratch.

Load [`references/diagram-c4l2.md`](references/diagram-c4l2.md) for the example and how to expand L1. It covers subgraphs for each system, naming, arrows across system boundaries and limits on containers and boxes.

## Sequence Diagram

Show the execution path between code components with `autonumber`.

Use the [overview-first split](#split-diagrams-with-the-overview-first) for sequences with more than four lanes.

Load [`references/diagram-sequence.md`](references/diagram-sequence.md) for examples and rules on showing how the code calls multiple targets, passes filters and calls external systems.

## Entity Relationship Diagram

Show the entities, their keys and the number of records each can have in a relationship (cardinality). Use real table names as described under Naming.

Load [`references/diagram-erd.md`](references/diagram-erd.md) for cardinality symbols and which entity each describes.

It also explains identifying and non-identifying lines, required labels and which attributes to include.
