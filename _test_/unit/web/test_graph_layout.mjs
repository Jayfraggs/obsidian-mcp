import assert from "node:assert/strict";
import test from "node:test";
import { DEFAULT_NODE_CAP, prepareGraphView } from "../../../src/obsidian_mcp/web/static/js/views/graph-layout.js";

test("prepareGraphView caps large 2k-note graphs and keeps highest-degree nodes", () => {
  const nodes = Array.from({ length: 2000 }, (_, i) => ({ id: `notes/n${i}.md` }));
  const edges = [];
  // Make node 42 a super-hub connected to 20 neighbors
  for (let i = 0; i < 20; i++) {
    edges.push({ source: "notes/n42.md", target: `notes/n${i}.md` });
  }
  const t0 = performance.now();
  const view = prepareGraphView({ nodes, edges }, { maxNodes: DEFAULT_NODE_CAP });
  const ms = performance.now() - t0;

  assert.equal(view.capped, true);
  assert.equal(view.totalNodes, 2000);
  assert.equal(view.nodes.length, DEFAULT_NODE_CAP);
  assert.equal(view.nodes[0].id, "notes/n42.md");
  assert.ok(ms < 200, `2k-note layout took ${ms.toFixed(1)}ms`);
});

test("prepareGraphView filters nodes by query and preserves matching edges only", () => {
  const raw = {
    nodes: [{ id: "alpha.md" }, { id: "beta.md" }, { id: "gamma.md" }],
    edges: [
      { source: "alpha.md", target: "beta.md" },
      { source: "beta.md", target: "gamma.md" },
    ],
  };
  const view = prepareGraphView(raw, { query: "al" });
  assert.equal(view.capped, false);
  assert.deepEqual(view.nodes.map((n) => n.id), ["alpha.md"]);
  assert.equal(view.edges.length, 0);
});
