/* Pure graph filtering, capping, and radial layout helper (U08). Zero dependencies. */

export const DEFAULT_NODE_CAP = 150;

export function normalizeGraph(raw) {
  const nodes = Array.isArray(raw?.nodes) ? raw.nodes : [];
  const edges = Array.isArray(raw?.edges) ? raw.edges : [];
  return { nodes, edges };
}

export function nodeIdOf(n) {
  return typeof n === "string" ? n : n?.id || n?.path || n?.label || "";
}

export function nodeLabelOf(n) {
  const raw = typeof n === "string" ? n : n?.label || n?.title || n?.id || n?.path || "";
  const parts = String(raw).split("/");
  return parts[parts.length - 1].replace(/\.md$/i, "") || raw;
}

export function edgeEndpoints(e) {
  return {
    source: e?.source || e?.from || "",
    target: e?.target || e?.to || "",
    type: e?.type || e?.kind || "link",
  };
}

export function prepareGraphView(raw, { query = "", maxNodes = DEFAULT_NODE_CAP, width = 820, height = 500 } = {}) {
  const { nodes, edges } = normalizeGraph(raw);
  const q = String(query || "").trim().toLowerCase();

  // Compute degree counts so capping keeps the best-connected notes first
  const degree = new Map();
  for (const n of nodes) degree.set(nodeIdOf(n), 0);
  for (const e of edges) {
    const { source, target } = edgeEndpoints(e);
    if (degree.has(source)) degree.set(source, degree.get(source) + 1);
    if (degree.has(target)) degree.set(target, degree.get(target) + 1);
  }

  let filtered = q
    ? nodes.filter((n) => nodeIdOf(n).toLowerCase().includes(q) || nodeLabelOf(n).toLowerCase().includes(q))
    : nodes.slice();

  filtered.sort((a, b) => (degree.get(nodeIdOf(b)) || 0) - (degree.get(nodeIdOf(a)) || 0));

  const totalMatching = filtered.length;
  const capped = filtered.length > maxNodes;
  if (capped) filtered = filtered.slice(0, maxNodes);

  const visibleSet = new Set(filtered.map(nodeIdOf));
  const visibleEdges = edges
    .map(edgeEndpoints)
    .filter((e) => visibleSet.has(e.source) && visibleSet.has(e.target));

  // Deterministic concentric radial layout (hubs near center, leaves on outer rings)
  const cx = width / 2;
  const cy = height / 2;
  const maxR = Math.min(width, height) * 0.42;
  const positioned = filtered.map((n, i) => {
    const id = nodeIdOf(n);
    const deg = degree.get(id) || 0;
    if (filtered.length === 1) {
      return { id, label: nodeLabelOf(n), degree: deg, x: cx, y: cy };
    }
    const ringFrac = Math.sqrt((i + 0.5) / filtered.length);
    const angle = i * 2.399963229728653; // golden angle for even spacing
    const r = ringFrac * maxR;
    return {
      id,
      label: nodeLabelOf(n),
      degree: deg,
      x: Number((cx + Math.cos(angle) * r).toFixed(1)),
      y: Number((cy + Math.sin(angle) * r).toFixed(1)),
    };
  });

  const posById = new Map(positioned.map((p) => [p.id, p]));
  const positionedEdges = visibleEdges.map((e) => ({
    ...e,
    x1: posById.get(e.source).x,
    y1: posById.get(e.source).y,
    x2: posById.get(e.target).x,
    y2: posById.get(e.target).y,
  }));

  return {
    nodes: positioned,
    edges: positionedEdges,
    totalNodes: nodes.length,
    totalEdges: edges.length,
    totalMatching,
    capped,
    maxNodes,
  };
}
