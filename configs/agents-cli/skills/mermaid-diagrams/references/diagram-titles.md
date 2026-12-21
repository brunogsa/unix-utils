# Diagram titles - examples

Use the pattern `Diagram N - Stage X (Mechanism): What gets carried + How`.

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

Use the pattern wherever a title appears before a diagram.

- The `<details><summary>` text above a collapsible Mermaid code block.
- A heading (`###`) immediately above a Mermaid code block.
- A caption for a diagram that another section refers to.

Readers see the title before deciding whether to open the diagram. Give them enough information to make that decision.
