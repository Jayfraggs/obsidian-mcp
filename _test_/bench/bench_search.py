"""Benchmark legacy fuzzy scan vs SQLite FTS5 SearchIndex on synthetic vaults.

Run manually with:
    python _test_/bench/bench_search.py
"""

from __future__ import annotations

import statistics
import tempfile
import time
from pathlib import Path

from obsidian_mcp.adapters.filesystem import FilesystemAdapter
from obsidian_mcp.vault.search_index import SearchIndex


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round((pct / 100.0) * (len(ordered) - 1))))
    return ordered[idx]


def bench(note_count: int, queries: list[str]) -> None:
    with tempfile.TemporaryDirectory() as d:
        vault = Path(d)
        for i in range(note_count):
            topic = "quantum" if i % 50 == 0 else "architecture"
            (vault / f"note_{i:05d}.md").write_text(
                f"---\ntitle: Note {i} {topic}\ntags: [{topic}, bench]\n---\n"
                f"# Heading {i}\nBody text mentioning {topic} design pattern #{i}.\n",
                encoding="utf-8",
            )
        (vault / "needle_note.md").write_text(
            "---\ntitle: Unique Observatory Guide\ntags: [astronomy]\n---\n"
            "Detailed telescope calibration steps for the southern dome.\n",
            encoding="utf-8",
        )

        adapter = FilesystemAdapter(vault)
        fuzzy_ms: list[float] = []
        for q in queries:
            t0 = time.perf_counter()
            adapter.search_notes(q, limit=10)
            fuzzy_ms.append((time.perf_counter() - t0) * 1000)

        idx = SearchIndex(vault, db_path=vault.parent / f"bench_{note_count}.sqlite3")
        t_build = time.perf_counter()
        idx.build()
        build_ms = (time.perf_counter() - t_build) * 1000

        fts_ms: list[float] = []
        for q in queries:
            t0 = time.perf_counter()
            idx.search(q, limit=10)
            fts_ms.append((time.perf_counter() - t0) * 1000)
        idx.close()

        print(f"n={note_count}: build={build_ms:.1f}ms | "
              f"fuzzy p50={statistics.median(fuzzy_ms):.1f}ms p95={_percentile(fuzzy_ms, 95):.1f}ms | "
              f"fts p50={statistics.median(fts_ms):.2f}ms p95={_percentile(fts_ms, 95):.2f}ms")


if __name__ == "__main__":
    qs = ["Observatory", "quantum", "calibration", "telescope dome", "architecture"] * 3
    for count in (1000, 5000):
        bench(count, qs)
