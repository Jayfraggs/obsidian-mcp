# 13 — Dependency cleanup, changelog, release prep
Branch `chore/deps-release` · Depends on: all others merged · Risk: low

## Verified facts (re-verify)
- `pyproject.toml` lists both `fastmcp>=0.1.0` and `mcp>=1.22,<2`; a comment says 2.x removed
  `mcp.server.fastmcp`. Which import the code uses is **unconfirmed**.
- A second `src/obsidian_mcp/pyproject.toml` exists. Which one is canonical, and why the nested one
  exists, is **unconfirmed**. The root one sets `readme = "src/obsidian_mcp/README.md"`.
- Version is `0.3.1`. No `CHANGELOG.md`. `fastapi`/`uvicorn` are hard dependencies.

## Work items
1. `grep` all imports: if the standalone `fastmcp` package is not imported anywhere, remove it; if it
   is, say where and keep it. Show the evidence.
2. Resolve the duplicate `pyproject.toml`: determine what builds from which, whether the wheel
   contains the nested file, and either delete the stale one or document why it exists.
3. Evaluate (don't automatically do) moving `fastapi`/`uvicorn` to a `[web]` extra: list what
   breaks in `install.sh`, `install.ps1`, launcher, and wizard. Recommend, with a risk statement.
4. Regenerate `uv.lock` (`uv lock`) and confirm a clean install from the lock passes tests on CI.
5. Create `CHANGELOG.md` (Keep a Changelog format) by collating each merged PR's CHANGELOG entry;
   flag behaviour changes (notably: link-aware rename default, soft-delete default) under
   "Changed".
6. Propose the next version number and the bump rationale (SemVer; pre-1.0). **Do not bump or tag**
   without approval.
7. Smoke test: build the wheel, install it in a clean venv, run `obsidian-mcp --help` and the
   existing self-check command in `__main__.py` on Linux and Windows CI.

## Acceptance
Lockfile and pyproject consistent; CI green; changelog complete; release proposal in the PR body.

Follow the Finish protocol in `00_CONTEXT.md`.
