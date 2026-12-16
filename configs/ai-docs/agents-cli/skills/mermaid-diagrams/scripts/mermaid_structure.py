import json
import shutil
import subprocess


# Mermaid exposes its parsed diagram database inside a browser.
MERMAID_DATABASE_BRIDGE = """
const { readFileSync, realpathSync } = require("node:fs");
const { createRequire } = require("node:module");
const path = require("node:path");

async function readDatabase(page, diagrams) {
  return page.evaluate(async (inputs) => {
    const mermaid = globalThis.mermaid;
    mermaid.initialize({ startOnLoad: false, securityLevel: "strict" });
    const results = [];
    for (const { source, kind } of inputs) {
      try {
        const { db } = await mermaid.mermaidAPI.getDiagramFromText(source);
        if (kind === "sequence") {
          results.push({
            actors: Array.from(db.getActors(), ([id, actor]) => [
              id, actor.description ?? actor.name ?? id,
            ]),
            messages: db.getMessages().map(({ from, to, message, type }) => ({
              from, to, message: message ?? null, type,
            })),
            note_type: db.LINETYPE.NOTE,
          });
        } else {
          results.push({
            vertices: Array.from(db.getVertices(), ([id, vertex]) => [
              id, vertex.text ?? id,
            ]),
            groups: db.getSubGraphs().map(({ id, title }) => [id, title]),
            links: db.getEdges().map(({ start, end, text }) => ({
              start, end, text: text ?? null,
            })),
          });
        }
      } catch (error) {
        results.push({ error: String(error.message ?? error) });
      }
    }
    return results;
  }, diagrams);
}

async function readDiagrams() {
  const diagrams = JSON.parse(readFileSync(0, "utf8"));
  const requireFromCli = createRequire(realpathSync(process.argv[1]));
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
    return await readDatabase(page, diagrams);
  } finally {
    await browser.close();
  }
}

readDiagrams().then(
  (result) => process.stdout.write(JSON.stringify(result)),
  (error) => {
    console.error(error.message);
    process.exitCode = 2;
  },
);
"""


def parse_diagrams(diagrams):
    mmdc = shutil.which("mmdc")
    node = shutil.which("node")
    if not mmdc or not node:
        raise ValueError("checking Mermaid complexity requires node and mmdc on PATH")

    result = subprocess.run(
        [node, "--eval", MERMAID_DATABASE_BRIDGE, mmdc],
        input=json.dumps(diagrams),
        text=True,
        capture_output=True,
        timeout=35,
        check=False,
    )
    if result.returncode != 0:
        details = result.stderr.strip() or f"exited {result.returncode}"
        raise ValueError(f"cannot start the Mermaid parser: {details}")
    databases = json.loads(result.stdout)
    return [
        diagram_structure(diagram["kind"], database)
        for diagram, database in zip(diagrams, databases, strict=True)
    ]


def diagram_structure(kind, database):
    if "error" in database:
        return database
    if kind == "sequence":
        return sequence_structure(database)
    return flowchart_structure(database)


def flowchart_structure(database):
    links = database["links"]
    endpoints = {link[end] for link in links for end in ("start", "end")}
    groups = dict(database["groups"])
    nodes = [(node, label) for node, label in database["vertices"] if node not in groups]
    nodes.extend((node, label) for node, label in groups.items() if node in endpoints)
    edges = [(f"{link['start']} → {link['end']}", link["text"]) for link in links]
    return {"nodes": nodes, "edges": edges, "notes": []}


def sequence_structure(database):
    edges = []
    notes = []
    for message in database["messages"]:
        sender = message.get("from")
        receiver = message.get("to")
        if message.get("type") == database["note_type"]:
            title = f"{sender}, {receiver}" if receiver and sender != receiver else sender
            notes.append((title, message["message"]))
        elif sender and receiver:
            edges.append((f"{sender} → {receiver}", message["message"]))
    return {"nodes": database["actors"], "edges": edges, "notes": notes}
