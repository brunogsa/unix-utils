# Diff legend for to-be, migration and flowchart-diff diagrams

For a **target ("to-be"), migration or changed state**, mark each step as added, removed or changed. Readers need to distinguish existing behavior from proposed changes.

Reserve extra colors for this comparison between current and future behavior.

Use the same legend in all three cases. Nodes show step status and edges show link status.

| Marker | Meaning |
|---|---|
| **Green node fill** | added step - does not exist yet |
| **Yellow node fill** | changed step - exists, its behavior differs |
| **Grey node fill, dashed border** | removed step - exists now, goes away |
| **Solid edge** | link that exists after the change |
| **Dashed edge** | link that exists now but goes away |

Draw a **solid** edge into an added step. The green node already shows the step is new.

A dashed edge would mean "exists today, goes away", the opposite message.

- **Show a small visible legend for nonstandard markers.** Use a rendered `subgraph "Legend"` or compact adjacent legend, with one swatch per custom marker. `%%` comments are invisible to readers.
  - Readers need to decode custom colors, borders and other markers without opening the Mermaid source. Standard diagram symbols need no legend.

- **Don't invent markers the legend doesn't define.** Show "this should go away" with the removed marker, not a new color.

- `classDef` recipe:
  ~~~text
  classDef added   fill:#d5e8d4,stroke:#82b366
  classDef changed fill:#fff2cc,stroke:#d6b656
  classDef removed fill:#eeeeee,stroke:#999999,stroke-dasharray:5 5
  ~~~
