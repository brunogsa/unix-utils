// Requires-npm: @mermaid-js/mermaid-cli - Mermaid grammar.

const { readFileSync, realpathSync } = require("node:fs");
const { createRequire } = require("node:module");
const path = require("node:path");

async function readDiagrams(mmdc, diagrams) {
  const requireFromCli = createRequire(realpathSync(mmdc));
  const puppeteer = requireFromCli("puppeteer");
  const mermaidDirectory = path.dirname(requireFromCli.resolve("mermaid"));
  const browser = await puppeteer.launch({
    headless: true,
    timeout: 10000,
    protocolTimeout: 15000,
  });
  try {
    const page = await browser.newPage();
    await page.setRequestInterception(true);
    page.on("request", (request) => request.abort());
    await page.addScriptTag({ path: path.join(mermaidDirectory, "mermaid.min.js") });

    return await page.evaluate(async (inputs) => {
      const mermaid = globalThis.mermaid;
      mermaid.initialize({ startOnLoad: false, securityLevel: "strict" });

      function flowchart(database) {
        const links = database.getEdges();
        const endpoints = new Set();
        for (const { start, end } of links) {
          endpoints.add(start);
          endpoints.add(end);
        }
        const groups = new Map();
        for (const { id, title } of database.getSubGraphs()) {
          groups.set(id, title);
        }
        const nodes = [];
        for (const [id, vertex] of database.getVertices()) {
          if (!groups.has(id)) nodes.push([id, vertex.text ?? id]);
        }
        for (const [id, title] of groups) {
          if (endpoints.has(id)) nodes.push([id, title]);
        }
        const edges = links.map(({ start, end, text }) => [`${start} → ${end}`, text]);
        return { nodes, edges, notes: [] };
      }

      function sequence(database) {
        const nodes = [];
        for (const [id, actor] of database.getActors()) {
          nodes.push([id, actor.description ?? actor.name ?? id]);
        }
        const edges = [];
        const notes = [];
        for (const { from, to, message, type } of database.getMessages()) {
          if (type === database.LINETYPE.NOTE) {
            const title = to && from !== to ? `${from}, ${to}` : from;
            notes.push([title, message]);
          } else if (from && to) {
            edges.push([`${from} → ${to}`, message]);
          }
        }
        return { nodes, edges, notes };
      }

      const results = [];
      for (const { source, kind } of inputs) {
        try {
          const { db } = await mermaid.mermaidAPI.getDiagramFromText(source);
          results.push(kind === "sequence" ? sequence(db) : flowchart(db));
        } catch (error) {
          results.push({ error: String(error.message ?? error) });
        }
      }
      return results;
    }, diagrams);
  } finally {
    await browser.close();
  }
}

const diagrams = JSON.parse(readFileSync(0, "utf8"));
readDiagrams(process.argv[2], diagrams).then(
  (result) => process.stdout.write(JSON.stringify(result)),
  (error) => {
    console.error(error.message);
    process.exitCode = 2;
  },
);
