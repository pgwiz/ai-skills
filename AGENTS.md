# Universal Agent Instructions (`AGENTS.md`)

<!-- WHEREAMI:START -->
## Live Agent Handoff & Context Continuity (`whereami.md`)
- **Jump-In First Read**: Before touching any code, read [`whereami.md`](whereami.md) for current position, active task, exact next steps, and detailed current-session files changed.
- **Past Sessions**: Read [`.whereami/whereami_history.md`](.whereami/whereami_history.md) to review completed prior sessions.
- **Project Rules & Guides**: Follow [`dev_com_agent.md`](dev_com_agent.md) / [`dev_md_guides/agent.md`](dev_md_guides/agent.md) (and `.agent/MEMORY.md` if present).
- **Update Discipline**: Do NOT put raw diffs or command dumps in `whereami.md`; record errors/fixes in `dev_md_guides/gotchas.md` (or `.agent/WARNINGS.md`). Both `whereami.md` and `.whereami/` are gitignored by default — commit only after secret scanning and explicit user confirmation.
<!-- WHEREAMI:END -->
