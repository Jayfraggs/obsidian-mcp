import assert from "node:assert/strict";
import test from "node:test";
import { fuzzyMatch, highlightMatches, rankItems } from "../../../src/obsidian_mcp/web/static/js/components/fuzzy.js";

test("fuzzyMatch handles empty, exact, subsequence, and word boundaries", () => {
  assert.deepEqual(fuzzyMatch("", "Overview"), { score: 1, indices: [] });
  assert.equal(fuzzyMatch("xyz", "Overview"), null);
  const exact = fuzzyMatch("perm", "Permissions");
  assert.ok(exact && exact.score > 10);
  const subseq = fuzzyMatch("rl", "Review Links");
  assert.ok(subseq && subseq.indices.length === 2);
  assert.deepEqual(subseq.indices, [0, 7]);
});

test("highlightMatches wraps matched characters safely", () => {
  const esc = (s) => s.replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  assert.equal(highlightMatches("Notes", [0, 2], esc), "<mark>N</mark>o<mark>t</mark>es");
  assert.equal(highlightMatches("<a>", [1], esc), "&lt;<mark>a</mark>&gt;");
});

test("rankItems orders exact prefix ahead of loose subsequence and enforces limit", () => {
  const items = [
    { label: "Review Links", sub: "#/review-links" },
    { label: "Rules", sub: "#/rules" },
    { label: "Settings", sub: "#/settings" },
    { label: "Search", sub: "#/search" },
  ];
  const ranked = rankItems("se", items, 2);
  assert.equal(ranked.length, 2);
  assert.equal(ranked[0].item.label, "Search");
  assert.equal(ranked[1].item.label, "Settings");
});
