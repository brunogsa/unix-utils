# Diagram titles - examples

Pattern: `Diagram N - Stage X (Mechanism): What gets carried + How`.

## Bad - just a label

```
Diagram 2 - Phase 2 (Browse): cache hit on tab/filter/page change
```

This label omits the data and how it flows.

## Good - mechanism + payload + flow

```
Diagram 2 - Phase 2 (Navigation: cache + passthrough): Cache hit (CNPJ → Agreement IDs + SKUs) on tab change, filter via BFF (passthrough)
```

The title answers four questions before readers open the diagram.

- **Phase** identifies the stage of the flow.
- **Mechanism** describes caching and passthrough.
- **Payload** names Agreement IDs and SKUs and identifies CNPJ as the source.
- **Flow direction** shows the BFF passing the data through.

## When to apply

The pattern fits any title that precedes a diagram:

- `<details><summary>` text wrapping a fenced mermaid block.
- A heading (`###`) immediately above a fenced mermaid block.
- A figure caption when diagrams are referenced cross-section.

Readers see the title before deciding whether to open the diagram. Give them enough information to make that decision.
