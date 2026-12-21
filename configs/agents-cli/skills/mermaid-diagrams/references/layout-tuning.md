# Layout tuning - render both and pick

For flowcharts with subgraphs or more than about 6 nodes, compare rendered PNGs across the three layout choices below.

## Subgraphs help or hurt - it depends on what you want

A `subgraph` keeps its nodes inside a box. Edges that cross the boundary may need to travel around the box, lengthening their paths.

Decide whether the grouping helps readers understand this diagram.

- **Keep subgraphs when grouping matters.** Longer arrows are worthwhile when readers need to see which systems share a domain or will migrate together.

- **Drop subgraphs when connections matter most.** Boundaries add bends to edges between groups. Removing them lets ELK minimize crossings across the entire graph.

- **Keep annotation boxes** such as `subgraph "Legend"` or "Open decisions" even when removing other groups. They have no connections to the main graph, so they leave arrow paths unchanged.

[Why] Grouping changes the paths arrows take even when the nodes and connections stay the same.

On a dense graph, render flat and grouped layouts and compare their PNGs.

## TD vs LR - render both and pick

Render both `TD` and `LR` for flowcharts with subgraphs or more than 6 nodes. Compare the resulting PNGs.

```bash
# <scratchpad> = the scratchpad directory your system prompt names.
cp diagram.mmd <scratchpad>/td.mmd
sed 's/^flowchart TD/flowchart LR/' <scratchpad>/td.mmd > <scratchpad>/lr.mmd
mmdc -i <scratchpad>/td.mmd -o <scratchpad>/td.png -w 1600 -H 1200
mmdc -i <scratchpad>/lr.mmd -o <scratchpad>/lr.png -w 1600 -H 1200
# View both with the Read tool (Claude is multimodal).
```

Check each image for the following features.

- **Subgraph titles** must remain visible. Change direction if headers overlap.
- **Edge crossings** slow reading. Prefer fewer crossings. Readers can follow a diagram with zero crossings about twice as fast.
- **Aspect ratio** affects scrolling in tall, narrow images. Sidebars squeeze very wide images.
- **Follow the request.** Try `LR` for requests that pass through a service to another system and `TD` for a series of decisions.
- **Keep loops short.** Choose the direction that keeps arrows for cache reads, retries and other loops close to the steps they connect.

Start with the direction below, then verify it visually.

| Shape of the system | Try first |
|---|---|
| Small ≤ 6 nodes, no subgraphs | `TD` |
| Sequential decision flow (yes/no branches) | `TD` |
| Layered request pipeline (UI → BFF → upstream), C4L2 with subgraphs | `LR` |
| One source connects to many nodes at the same level | `LR` |

## Dagre vs ELK - also render both for dense diagrams

For flowcharts with more than about 10 nodes and many edges between groups, ELK often improves on dagre. Render both and compare visually as for TD and LR.

To enable ELK, add this init directive at the start of the diagram source.

~~~text
%%{init: {"flowchart": {"defaultRenderer": "elk"}}}%%
flowchart LR
  ...
~~~

**Use the init directive above.** Older renderers silently ignore the YAML frontmatter setting `config: layout: elk`.

- **Init directive** `defaultRenderer: elk` selects the built-in Mermaid ELK renderer. It works across Mermaid 10.x and 11.x regardless of which version `mmdc` ships.

- **Frontmatter** `config: layout: elk` uses the Mermaid **11** layout API and requires `@mermaid-js/layout-elk`. Mermaid 10.x ignores it, falls back to dagre and exits 0 without an error.

- **Check arrow shapes.** ELK draws right angles and dagre draws curves. If you see curves after requesting ELK, check that you used `defaultRenderer` instead of `layout`.

Compare these features in the rendered PNGs.

- **Edge crossings.** ELK usually draws fewer crossings in diagrams with many subgraphs because it routes arrows at right angles.
- **Subgraph size.** Dagre often stretches subgraphs into long rows. ELK usually keeps them closer together.
- **Connections between groups.** ELK's right angles make it easier to follow arrows across several subgraphs.
- **Aspect ratio.** ELK usually balances width and height. Dagre tends to produce very wide or tall diagrams.

Check how the renderer performs where you plan to use the diagram.

- GitHub's bundled Mermaid may lag in ELK support. Treat ELK as optional. If GitHub renders a diagram worse than local `mmdc`, remove the init directive to restore dagre.

- ELK can slow bulk renders of diagrams with more than 50 nodes. The difference is usually small for individual `mmdc` runs.
