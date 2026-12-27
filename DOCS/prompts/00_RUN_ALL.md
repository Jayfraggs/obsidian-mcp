# 00 — Orchestrator prompt

You are implementing the improvement backlog for `obsidian-mcp` using the numbered prompts in this
pack (01 → 13). Read `00_CONTEXT.md` first and obey its agent contract.

Procedure, for each prompt N in order:
1. Read `NN_*.md` fully. Run its Step 0 (verification) and write down any discrepancy.
2. If a verified fact contradicts the prompt in a way that changes the design: STOP, report, wait.
3. Create the branch named in the prompt (stack on the dependency branch if it isn't merged).
4. Implement, test, document, then run the Finish protocol.
5. Print a status block: branch, commit count, tests (before→after), ruff findings (before→after),
   behaviour changes, open questions, confidence (high/medium/low) with reasons.
6. STOP and wait for "continue" before starting the next prompt. Never batch prompts.

Never merge. Never push to `main`. If the baseline suite is red at any point, stop.
