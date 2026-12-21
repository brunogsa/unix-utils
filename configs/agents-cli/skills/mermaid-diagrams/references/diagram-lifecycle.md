# Diff legend for to-be, migration and flowchart-diff diagrams

For a **target ("to-be"), migration or changed state**, mark each step as added, removed or changed. Readers need to distinguish existing behavior from proposed changes.

Reserve extra colors for this comparison between current and future behavior.

Use the same legend in all three cases. Nodes show what happens to each step. Edges show what happens to each connection.

| Marker | Meaning |
|---|---|
| **Green node fill** | The change adds a new step. |
| **Yellow node fill** | The change alters how an existing step works. |
| **Grey node fill, dashed border** | The change removes an existing step. |
| **Solid edge** | The connection exists after the change. |
| **Dashed edge** | The change removes an existing connection. |

Draw a **solid** edge into an added step. The green node already shows the step is new.

A dashed edge would tell readers that the change removes an existing connection.

- **Show a small visible legend for nonstandard markers.** Render `subgraph "Legend"` or place a compact legend beside the diagram. Show each custom marker once. Readers cannot see `%%` comments.
  - Readers need to decode custom colors, borders and other markers without opening the Mermaid source. Standard diagram symbols need no legend.

- **Use only markers the legend defines.** Use the removed marker for "this should go away". Avoid inventing a new color.

- Define the styles with `classDef`.
  ~~~text
  classDef added   fill:#d5e8d4,stroke:#82b366
  classDef changed fill:#fff2cc,stroke:#d6b656
  classDef removed fill:#eeeeee,stroke:#999999,stroke-dasharray:5 5
  ~~~
