"""Tests for persistent SQLite FTS5 SearchIndex and VaultService integration (Prompt 06)."""

from __future__ import annotations

from pathlib import Path

import pytest

from obsidian_mcp.adapters.filesystem import FilesystemAdapter
from obsidian_mcp.vault import service as service_mod
from obsidian_mcp.vault.atomic_io import TEMP_PREFIX, TEMP_SUFFIX
from obsidian_mcp.vault.search_index import SearchIndex, sanitize_fts_query
from obsidian_mcp.vault.service import VaultService


def test_sanitize_fts_query_handles_special_syntax_and_phrases() -> None:
    assert sanitize_fts_query("") == ""
    assert sanitize_fts_query('   "hello world"  ') == '"hello world"'
    assert sanitize_fts_query('unbalanced "quote here') == '"unbalanced" "quote" "here"'
    assert sanitize_fts_query("proj*") == '"proj"*'
    assert sanitize_fts_query("title:foo -bar ^baz (x)") == '"title" "foo" "bar" "baz" "x"'


def test_search_index_build_incremental_and_exclusions(tmp_path: Path) -> None:
    (tmp_path / "Alpha.md").write_text("---\ntitle: Alpha Guide\ntags: [core]\n---\n# Intro\nQuantum coffee.\n")
    (tmp_path / "Body.md").write_text("Mentions alpha once in passing.\n")
    (tmp_path / ".obsidian").mkdir()
    (tmp_path / ".obsidian" / "secret.md").write_text("Quantum secret\n")
    (tmp_path / ".trash").mkdir()
    (tmp_path / ".trash" / "deleted.md").write_text("Quantum trashed\n")
    (tmp_path / f"{TEMP_PREFIX}123{TEMP_SUFFIX}").write_text("Quantum temp\n")

    db = tmp_path.parent / f"{tmp_path.name}.fts.sqlite3"
    idx = SearchIndex(tmp_path, db_path=db)
    try:
        idx.build()
        status = idx.status()
        assert status["ready"] is True
        assert status["note_count"] == 2

        # Title boost ranks Alpha.md ahead of Body.md
        hits = idx.search("alpha", limit=5)
        assert [h.path for h in hits] == ["Alpha.md", "Body.md"]
        assert all(0 < h.score <= 100 for h in hits)

        # Excluded folders & temp files never appear
        qhits = idx.search("quantum", limit=10)
        assert [h.path for h in qhits] == ["Alpha.md"]

        # Phrase, prefix, and special character queries
        assert [h.path for h in idx.search('"quantum coffee"')] == ["Alpha.md"]
        assert [h.path for h in idx.search("quant*")] == ["Alpha.md"]
        assert idx.search('"unclosed : - ^') == []

        # Unicode note and content
        uni = tmp_path / "Café Notes.md"
        uni.write_text("Discussing naïve résumé parsing.\n", encoding="utf-8")
        idx.update_file(uni)
        assert [h.path for h in idx.search("cafe")] == ["Café Notes.md"]

        # Modify & remove
        uni.write_text("Now about astrophysics.\n", encoding="utf-8")
        idx.update_file(uni)
        assert [h.path for h in idx.search("astrophysics")] == ["Café Notes.md"]
        assert idx.search("naïve") == []

        idx.remove_file("Café Notes.md")
        assert idx.search("astrophysics") == []

        # Zero-hit fallback matches fuzzy title/path without reading bodies
        fallback = idx.search("AlphGude", limit=5)
        assert fallback and fallback[0].path == "Alpha.md"
    finally:
        idx.close()
        db.unlink(missing_ok=True)


def test_corrupt_db_rebuilds_cleanly(tmp_path: Path) -> None:
    (tmp_path / "Note.md").write_text("Rebuildable content\n", encoding="utf-8")
    db = tmp_path.parent / f"{tmp_path.name}-corrupt.sqlite3"
    db.write_bytes(b"NOT A VALID SQLITE DATABASE" * 20)

    idx = SearchIndex(tmp_path, db_path=db)
    try:
        idx.build()
        assert [h.path for h in idx.search("rebuildable")] == ["Note.md"]
    finally:
        idx.close()
        db.unlink(missing_ok=True)


def test_vault_service_falls_back_when_fts5_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_mod, "fts5_available", lambda: False)
    svc = VaultService(tmp_path)
    svc.create_note("Guide.md", "Fallback fuzzy content\n")
    svc.start()
    try:
        assert svc.search_index_status()["backend"] == "fuzzy"
        res = svc.search_notes("Fallback")
        assert res and res[0]["path"] == "Guide.md"
    finally:
        svc.stop()


def test_fts_parity_with_fuzzy_for_exact_title(tmp_path: Path) -> None:
    (tmp_path / "Deep Work.md").write_text("---\ntitle: Deep Work\n---\nFocus habits.\n")
    (tmp_path / "Other.md").write_text("Mentioning deep work briefly.\n")

    adapter = FilesystemAdapter(tmp_path)
    fuzzy_top = adapter.search_notes("Deep Work", limit=5)[0].path

    svc = VaultService(tmp_path)
    svc.start()
    try:
        fts_top = svc.search_notes("Deep Work", limit=5)[0]["path"]
        assert fts_top == fuzzy_top == "Deep Work.md"
        assert svc.search_index_status()["backend"] == "fts"
        assert svc.search_index_status()["note_count"] == 2
    finally:
        svc.stop()
