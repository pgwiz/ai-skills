# Where Am I? — Live Agent Handoff & Session GPS (`whereami.md`)

> **Jump-In Entry Point for Any Agent**
> Read this file first when starting or resuming work from another agent/session.
> Keep this file focused on **where we are now** and the **detailed current session** (it can grow as detailed as needed, even 999+ lines).
> **Rules:** No raw code diffs and no terminal command dumps here — log commands/workflows in `dev_md_guides/flow.md` or `playbook.md`, and log errors/fixes in `dev_md_guides/gotchas.md` (or `.agent/WARNINGS.md`).

---

## 1. Current Position (Where We Are Now)

- **Active Branch**: `main`
- **HEAD Commit**: *(update with current short hash & message)*
- **Current Goal / Task**: *(concise description of the active task)*
- **Status**: `In Progress` <!-- In Progress | Ready for Handoff | Blocked -->
- **Resume Next (Exact Next Step)**:
  1. *(Exact file/function or concrete step the next agent should take first)*
- **Active Blockers / Open Decisions**:
  - *(None — or list blocker and link to `dev_md_guides/gotchas.md`)*

---

## 2. Memory & Directory Structure Map

```text
./
├── whereami.md                         # YOU ARE HERE: live GPS, current session details, next steps
├── .whereami/
│   └── whereami_history.md             # Past completed sessions + files changed (read to catch up)
├── AGENTS.md / GEMINI.md / CLAUDE.md   # Thin cross-agent entry routers pointing here
├── dev_com_agent.md                    # Static ground rules & progressive disclosure router
├── dev_md_guides/                      # Living documentation (if dev-md-compactor is active)
│   ├── agent.md                        # Master index & inventory
│   ├── gotchas.md                      # Failures, root causes, and exact fixes
│   ├── memory.md                       # Architecture decisions (ADRs) & invariants
│   ├── solution.md                     # Proven solutions & empirical truths
│   ├── playbook.md                     # Operational runbooks
│   ├── flow.md                         # Verified multi-step workflows
│   ├── branch.md                       # Current git branch & worktree summary
│   ├── structure.md                    # Module topography & dependency graph
│   └── changelog.md                    # Append-only operational audit log
└── .agent/                             # Quick-session memory (if agent-memory is active)
    ├── MEMORY.md                       # Project patterns & stack decisions
    ├── CODEBASE.md                     # Routes, models, file map
    ├── CURRENT_TASK.md                 # Active scope & file allowlist
    ├── DONE.md                         # Completed tasks log
    └── WARNINGS.md                     # Project-specific gotchas
```

---

## 3. Detailed Current Session

- **Session Started**: `YYYY-MM-DD HH:MM UTC`
- **Primary Objective**: *(What this session is accomplishing)*

### Session Timeline & Key Notes
- *(Add detailed progress notes, architectural choices, and findings here — no raw diffs, no command dumps)*

### Files Changed This Session
- *(e.g., `path/to/file.ext#symbol` — summary of change)*

### Gotchas Checkpoint (Update Before Handoff)
- [ ] Were any errors, quirks, or blockers hit? If yes, document them in `dev_md_guides/gotchas.md` (or `.agent/WARNINGS.md`) and link them here:
  - *(None yet — or link to `GOTCHA-XXX`)*

---

## 4. Handoff & Security Protocol

- **Rotating Sessions**: When this session finishes or a new unrelated task starts, prepend a completed summary (with **Files Changed**, **Outcome**, and **Gotcha/ADR Links**, no raw diffs/commands) into [`.whereami/whereami_history.md`](.whereami/whereami_history.md) and reset Section 3 for the new session.
- **Git Safety**: `whereami.md` and `.whereami/` are gitignored by default so WIP handoffs are never accidentally committed. Never commit secrets; only commit `whereami.md` / `.whereami/` after passing the secret-leak scan and receiving explicit user confirmation.
