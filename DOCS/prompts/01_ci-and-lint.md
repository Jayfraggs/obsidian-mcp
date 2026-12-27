# 01 — CI and lint cleanup
Branch `chore/ci-lint` · Depends on: — · Risk: low

## Goal
Every push/PR runs tests and lint automatically; the ruff backlog is cleared without churn.

## Verified facts (re-verify)
- Only workflow: `.github/workflows/publish.yml` (manual `workflow_dispatch` → TestPyPI).
- Ruff baseline 147 findings: 99 E501, 12 F401, 10 I001, 5 B006, 4 UP037, 3 E402, 3 E701, 3 F811.
- Tests pass (243) on Linux/Py3.12 in a fresh venv. Pip install into the system Python failed once
  (PyJWT debian conflict) — always use a venv.

## Step 0 (read-only)
Run the suite and `ruff check src` on a clean venv; record counts. Confirm Python 3.11 compatibility
by running the suite on 3.11 if available.

## Work items
1. `.github/workflows/ci.yml`: trigger on push to `main` and all PRs. Matrix: ubuntu + windows,
   Python 3.11 and 3.12 (3.13 as non-blocking `continue-on-error`). Steps: checkout, setup-python
   with pip cache, `pip install -e ".[dev]"`, `ruff check src`, `python -m pytest -q`.
   Tk-dependent tests must not require a display on CI — check `_test_/test_setup_wizard.py`.
2. Commit 1 — safe autofixes only: `ruff check --fix` for F401, I001, UP037. Review the diff.
3. Commit 2 — manual fixes: B006 (mutable defaults — these can be real bugs, fix semantically),
   E402, E701, and **F811 by hand** (redefinition can hide a dead or shadowed function; understand
   each before deleting).
4. E501: do not reflow 99 lines. Choose one and justify in the PR: raise `line-length` to a value
   that clears most, or `per-file-ignores` for the worst files. Never use `--unsafe-fixes` blindly.
5. Optional, non-blocking: a `mypy` CI job reporting the error count. Do not fix mypy errors here.
6. Do not modify `publish.yml` beyond (optionally) noting in the PR that it could `needs:` the CI job.

## Constraints
No behaviour changes. No `ruff format`. If any test needs editing, stop and explain.

## Acceptance
- CI green on a PR from this branch on both OSes (or documented, justified Windows exclusions).
- `ruff check src` → 0 findings (or only deliberately configured ignores, listed in the PR).
- Test count unchanged (243) and green; diff contains no logic changes outside B006/F811 fixes.
- `DOCS/development.md` documents running lint/tests locally and what CI runs.

Follow the Finish protocol in `00_CONTEXT.md`.
