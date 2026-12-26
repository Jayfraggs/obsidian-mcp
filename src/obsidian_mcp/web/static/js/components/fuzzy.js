/* Small in-house fuzzy matcher for the command palette (U06). Zero dependencies. */

export function fuzzyMatch(query, text) {
  const q = String(query || "").trim().toLowerCase();
  const t = String(text || "");
  if (!q) return { score: 1, indices: [] };

  const lower = t.toLowerCase();
  const indices = [];
  let qi = 0;
  let score = 0;
  let prevIdx = -2;

  for (let ti = 0; ti < lower.length && qi < q.length; ti++) {
    if (lower[ti] === q[qi]) {
      indices.push(ti);
      let bonus = 1;
      if (ti === prevIdx + 1) bonus += 4; // consecutive run
      if (ti === 0 || /[\s\-_/.]/.test(lower[ti - 1])) bonus += 6; // word boundary
      score += bonus;
      prevIdx = ti;
      qi++;
    }
  }
  if (qi < q.length) return null;

  // Prefer exact substring and shorter targets
  const subIdx = lower.indexOf(q);
  if (subIdx !== -1) score += 20 - Math.min(subIdx, 15);
  score -= Math.min(t.length, 60) * 0.05;
  return { score, indices };
}

export function highlightMatches(text, indices, escapeFn) {
  const str = String(text || "");
  const esc = escapeFn || ((s) => s);
  if (!indices || !indices.length) return esc(str);
  const set = new Set(indices);
  let out = "";
  let inMark = false;
  for (let i = 0; i < str.length; i++) {
    const hit = set.has(i);
    if (hit && !inMark) {
      out += "<mark>";
      inMark = true;
    } else if (!hit && inMark) {
      out += "</mark>";
      inMark = false;
    }
    out += esc(str[i]);
  }
  if (inMark) out += "</mark>";
  return out;
}

export function rankItems(query, items, limit = 8, textOf = (it) => `${it.label || ""} ${it.sub || ""}`) {
  const q = String(query || "").trim();
  if (!q) return items.slice(0, limit).map((item) => ({ item, score: 1, indices: [] }));

  const scored = [];
  for (let i = 0; i < items.length; i++) {
    const item = items[i];
    const m = fuzzyMatch(q, item.label || textOf(item));
    const fallback = !m && item.sub ? fuzzyMatch(q, `${item.label || ""} ${item.sub}`) : null;
    const hit = m || fallback;
    if (hit) {
      scored.push({
        item,
        score: m ? m.score : hit.score * 0.7,
        indices: m ? m.indices : [],
        order: i,
      });
    }
  }
  scored.sort((a, b) => b.score - a.score || a.order - b.order);
  return scored.slice(0, limit);
}
