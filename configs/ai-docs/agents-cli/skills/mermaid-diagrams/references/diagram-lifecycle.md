# Diff legend for to-be, migration and flowchart-diff diagrams

When a diagram shows a **target ("to-be"), migration or changed state** - not just what exists today - mark each step as added, removed or changed, so the reader can tell *what's real now* from *what's different*.

This is the one case where extra color earns its keep - the whole point of such a diagram is the gap between before and after.

One legend covers all three cases (node = the step's status, edge = the link's status):

| Marker | Meaning |
|---|---|
| **Green node fill** | added step - does not exist yet |
| **Yellow node fill** | changed step - exists, its behavior differs |
| **Grey node fill, dashed border** | removed step - exists now, goes away |
| **Solid edge** | link that exists after the change |
| **Dashed edge** | link that exists now but goes away |

A link into an added step is a **solid** edge - the green node already says it is not built yet.

Don't dash it: dashed means "exists today, goes away", the opposite message.

- **Show a small visible legend for nonstandard markers.** Use a rendered `subgraph "Legend"` or a compact legend beside the diagram, with one swatch per custom marker used. A `%%` comment is invisible to readers.
  - Readers need to decode custom colors, borders and other markers without opening the Mermaid source. Standard diagram symbols need no legend.

- **Don't invent markers the legend doesn't define.** Show "this should go away" with the removed marker, not a new color.

- `classDef` recipe:
  ~~~text
  classDef added   fill:#d5e8d4,stroke:#82b366
  classDef changed fill:#fff2cc,stroke:#d6b656
  classDef removed fill:#eeeeee,stroke:#999999,stroke-dasharray:5 5
  ~~~
