---
name: compact-docs
description: Compact the current session's work into dev_md_guides/ (branch.md, features.md, structure.md, memory.md, changelog.md, directory.md.sample) using the dev-md-compactor skill.
---

# /compact-docs

1. Load and execute `.agent/skills/dev-md-compactor/SKILL.md` (or the globally installed `dev-md-compactor` skill).
2. Run the deterministic compactor script (skips existing files by default so agent updates are preserved; pass `--refresh` only if explicit script regeneration is desired):
   ```bash
   python .agent/skills/dev-md-compactor/scripts/run_compactor.py
   ```
3. If `dev_md_guides/`, `whereami.md`, or `.whereami/` do not exist yet at project root, they are automatically seeded (including `whereami.md`, `.whereami/whereami_history.md`, universal `AGENTS.md` + detected agent routers, and `directory.md.sample`).
4. Read `whereami.md`, `.whereami/whereami_history.md`, and `dev_md_guides/agent.md` before applying qualitative LLM updates.
5. Apply per-file update rules:
   - `whereami.md`: Update current position, exact next step, files changed, and gotchas checkpoint (NO raw diffs, NO command dumps). Rotate completed sessions to `.whereami/whereami_history.md`.
   - `structure.md` / `branch.md` / `changelog.md`: Update qualitatively from the ground-truth report.
   - `features.md`: Surgically update status (Done / In Progress / Planned / Removed).
   - `memory.md` / `gotchas.md` / `solution.md` / `playbook.md` / `flow.md`: Capture ADRs, failures/fixes, empirical solutions, and runbooks.
   - `directory.md`: Ensure paths, servers, backend links, and frontend links are cataloged; deploy only `directory.md.sample` to GitHub. Keep `whereami.md` and `.whereami/` gitignored unless user confirms after secret scan.
6. Report a concise 3–5 line summary of the update to chat. Do not output raw file dumps.

Trigger this workflow proactively at task completion boundaries, before git branch merges, or when approaching token limits.
