---
name: dev-md-compactor
description: Compacts the ongoing coding session, conversational state, AST code modifications, and git changes into a persistent dev_md_guides/ folder of living Markdown docs (dev_com_agent.md, agent.md, branch.md, features.md, structure.md, memory.md, gotchas.md, flow.md, playbook.md, solution.md, changelog.md, directory.md.sample, credentials.md.sample). Use whenever the user asks to "compact memory", "save session state", "update dev guides", "compact context", "save our progress", "sync memory", "update docs", or when concluding a substantial engineering task or approaching context token limits.
---

# Dev MD Compactor

Turns an interactive coding session into durable, structured repository memory instead of ephemeral chat buffer or raw diff dumps. Produces and maintains deterministic files in a `dev_md_guides/` folder at the project root:

- **`whereami.md`** — live cross-agent handoff GPS at project root showing where we are now, memory directory map, exact next steps, and detailed current-session progress/files changed (unbounded; no raw diffs/commands; gitignored by default)
- **`.whereami/whereami_history.md`** — archive of completed sessions rotated out of `whereami.md` with per-session summaries, files changed, and gotcha/ADR links (gitignored by default)
- **Cross-Agent Entry Routers** (`AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, Cursor/Windsurf/Cline rules) — thin symlink-like managed blocks (`<!-- WHEREAMI:START -->...<!-- WHEREAMI:END -->`) pointing any jumped-to agent directly to `whereami.md`
- **`dev_com_agent.md`** — universal root entry point and context router directing agents to `whereami.md`, `agent.md`, and establishing inviolable ground rules (at project root)
- **`dev_md_guides/agent.md`** — executive master summary table, progressive disclosure router, and structural inventory of all living guides
- **`dev_md_guides/branch.md`** — active branch worktree, upstream tracking, divergence, and uncommitted diffs (overwritten each run)
- **`dev_md_guides/features.md`** — specification-driven development (SDD) status matrix (surgically patched)
- **`dev_md_guides/structure.md`** — repository topology, module roles, entry points, and dependency graph (regenerated from tree & AST)
- **`dev_md_guides/memory.md`** — durable architectural invariants, ADRs, trade-offs, and design conventions (append-only with explicit supersession)
- **`dev_md_guides/gotchas.md`** — categorized operational failures, non-obvious runtime bugs, root causes, exact fixes, and fix mechanics (Major Blockers vs. Minor Quirks)
- **`dev_md_guides/flow.md`** — procedural execution workflows, testing sequences, context compaction protocols, and git release pipelines
- **`dev_md_guides/playbook.md`** — standard operational playbooks, framework setup recipes, and execution runbooks (with prerequisites and rollback protocols)
- **`dev_md_guides/solution.md`** — living catalog of proven solutions, empirical ground truths, parameter evolution ledgers (Baseline -> Added parameters X + Y -> Latest Proven Truth), and what failed
- **`dev_md_guides/changelog.md`** — chronological, append-only audit trail of operational runs, modified AST symbols, and test/build outcomes (append-only)
- **`dev_md_guides/directory.md` & `directory.md.sample`** — environment catalog for project directories, servers, backend links, frontend links, and ports. All other markdown guides rely on this catalog instead of hardcoding paths or URLs. Only `directory.md.sample` is committed to GitHub with sanitized current examples; `directory.md` stays gitignored for active machine/environment values.
- **`dev_md_guides/credentials.md` & `credentials.md.sample`** — credentials and secrets reference. Real secrets remain strictly local in gitignored `credentials.md`; only sanitized `credentials.md.sample` with mock placeholders is committed to GitHub. Never commit credentials to GitHub; if the user ever specifies doing so, the agent MUST first explicitly warn the user about critical security risks.
- **`dev_md_guides/local.agent.md` & `local.*.md`** — local private overrides and sensitive team notes (strictly gitignored, never committed). Allows developer-specific context and credentials overrides without polluting git-tracked guides.
- **Dynamic Topic Guides** (e.g. `commands.md`, `mcp.md`) — spawned dynamically when recurring tool invocations, commands, or MCP services accumulate 3+ occurrences with specific quirks.

## Core Architectural Rules

1. **Progressive Context Disclosure**:
   - New agents entering the repository read [`dev_com_agent.md`](../dev_com_agent.md) at root, then inspect [`dev_md_guides/agent.md`](agent.md) to locate relevant guides. Never dump all markdown files into prompt context at once.
2. **Strictly bifurcate current-state files from historical files:**
   - *Current-state files* (`branch.md`, `structure.md`, `features.md`, `agent.md`) can be safely regenerated or patched from repository truth. If they drift, rebuild them directly from the codebase.
   - *Historical files* (`changelog.md`) must NEVER be rewritten, reordered, or summarized away. Only append new dated entries.
   - *Durable decision memory* (`memory.md`) is protected against lossy summarization. It captures the "why", invariants, and rejected alternatives. Pruning is permitted only when an earlier decision is explicitly superseded.
   - *Error, Flow, & Truth separation*: Failure modes belong in `gotchas.md`; procedural sequences belong in `flow.md`; reusable framework runbooks belong in `playbook.md`; and mutable empirical resolutions (what actually worked, tracking refinements with added parameters X + Y vs. what failed) belong in `solution.md`.
3. **Zero Hardcoded Directories & Endpoints:**
   - Never hardcode local filesystem paths, internal server IPs, backend API URLs, or frontend URLs across any markdown files. All markdown guides and agent prompts must rely on `directory.md`. Only `directory.md.sample` is deployed/committed to GitHub with current example values.
4. **Zero Credential Exposure & User Warning Protocol:**
   - Real credentials, private keys, database passwords, and API tokens must NEVER be committed to GitHub or exposed in git-tracked living guides. Active secrets reside exclusively in `credentials.md` (which MUST be gitignored). Only sanitized `credentials.md.sample` is committed.
   - If the user ever specifies or requests committing `credentials.md` or any unredacted secrets to git/GitHub, the agent MUST NEVER execute this action without first explicitly warning the user about the critical security risks (credential theft, permanent git history pollution, unauthorized cloud access, data compromise) and requiring explicit user confirmation.
5. **Sensitive Local Overrides (`local.<filename>.md` / `local.agent.md`):**
   - Private team secrets, confidential developer notes, or sensitive machine-specific configurations belong in `local.<filename>.md` (e.g., `local.agent.md`), which is automatically gitignored.
   - Agents should check for local override files to enrich context while ensuring no private data is staged or committed.
6. **Strict Grounding & Anti-Hallucination Audit Protocol:**
   - When auditing, exploring, or reporting on an existing codebase, report ONLY what ACTUALLY exists in source code on disk today.
   - Never assume or infer routes, services, models, or tables from framework conventions or standard patterns.
   - If an implementation, route, or configuration cannot be located on disk, explicitly state **`"NOT FOUND"`**—never guess or invent boilerplate.
   - For every claim or architectural finding, cite the exact relative file path and function/symbol/route name (`path/to/file.ext#symbol_or_route`).
   - Audit and discovery tasks must be performed in read-only mode (zero file modifications, zero staged changes).

---

## When to Trigger

1. **User Explicit Request**: The user says "compact", "save progress", "update docs", "sync memory", "write changelog", or invokes `/compact-docs`.
2. **Context Saturation Boundary**: When approaching context token limits (~60–80% utilization) or prior to a manual or automated context compaction event.
3. **Task Completion Boundary**: Proactively at the conclusion of any non-trivial coding task (multiple files touched, feature delivered, bug root-caused, refactoring finished). Treat documentation compaction like committing code: never leave a completed task uncompacted.

Do **NOT** trigger for trivial one-off edits (e.g., fixing a typo, renaming a single variable) unless explicitly asked.

---

## Execution Protocol

### Phase 0: Ground-Truth Gathering

Execute the deterministic extraction engine against the project root:

```bash
# Cross-platform Python extraction (seeds missing files, skips existing files for agent updates)
python dev-md-compactor/scripts/run_compactor.py

# Explicitly refresh auto-derived files (branch.md, structure.md, changelog.md, agent.md inventory, router blocks)
python dev-md-compactor/scripts/run_compactor.py --refresh --agents all

# Alternatively, in shell environments:
bash dev-md-compactor/scripts/gather_context.sh .
```

This inspects:
- Git status, branch name, HEAD hash, tracking upstream, and recent commit log.
- Uncommitted hunks and modified files.
- Python AST function and class signatures for changed files.
- Directory topography and inter-module import dependencies.
- Project manifest files (`pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, etc.).
- Active directory catalog (`directory.md` / `directory.md.sample`).
- Credential leak detection across git-tracked living guides and `whereami.md` / `.whereami/`.

By default, `run_compactor.py` **skips existing files** (never cleaning or overwriting existing `dev_md_guides/*`, `whereami.md`, or `.whereami/whereami_history.md`) and outputs the ground-truth report so the agent updates them qualitatively. If `dev_md_guides/`, `whereami.md`, or `.whereami/` do not exist yet at the project root:
- The script automatically seeds missing files from `dev-md-compactor/templates/` and syncs universal/detected cross-agent routers (`--agents auto|all|none`).
- If running manually, copy missing templates from `templates/` to `dev_md_guides/` (and `whereami.md` / `.whereami/whereami_history.md`).

If `dev_md_guides/` already exists:
- Read `agent.md` first, then inspect targeted guide files before making changes. Never blind-overwrite.
- Note line counts. If any file approaches its size threshold (see `references/update-rules.md`), archive or tighten per specifications.

---

### Phase 1: Reconstruct Session Delta & Conversational Reflection

Review recent conversation turns, executed commands, tool failures, and the gathered extraction report to assemble an operational ledger:

1. **Code Mutations**: Files added, modified, deleted, and specific functions/classes touched (captured from AST diff).
2. **Feature States**: What feature or sub-task was moved forward, completed, or unblocked (routes to `features.md`).
3. **Architectural Decisions (ADRs)**: Framework migrations, dependency additions, protocol changes, and trade-offs (routes to `memory.md`).
4. **Conversational Reflection Protocol**:
   - **What Worked**: Identify verified tool chains, commands, and procedural flows that succeeded; capture them in `flow.md`.
   - **Operational Playbooks (`playbook.md`)**: When a repeatable framework runbook, build recipe, or deployment procedure is verified end-to-end, document it in `playbook.md` with category, prerequisites, step-by-step execution, and rollback protocols.
   - **Proven Solutions & Empirical Truths (`solution.md`)**: When a non-trivial problem is resolved through iterative refinements (e.g. baseline approach failed or was incomplete, but adding parameters X + Y made it work), document the empirical resolution in `solution.md`. Track the evolution ledger (`Baseline -> Refinements X+Y -> Latest Proven Truth`), negative evidence (what did NOT work), mechanics, and verification evidence. Update existing entries when a newer proven truth is discovered.
   - **What Failed & Why (`gotchas.md`)**: Review errors, command non-zero exits, and API quirks. Document each failure mode in `gotchas.md` with full resolution anatomy:
     * *Trigger / Symptom*: Stack trace, error message, or unintended behavior.
     * *Root Cause*: Exactly why the underlying library, tool, or runtime failed.
     * *Exact Fix*: Code change or parameter correction applied.
     * *Mechanics*: Why this fix resolved the issue and why it won't recur.
   - **Sensitive Local Overrides**: If private team context, confidential notes, or sensitive machine-specific overrides arise, store them in `local.agent.md` or `local.<filename>.md` (gitignored).
   - **Heuristic Dynamic Topic Spawning**:
     * When a specific CLI tool, command chain, or MCP server recurs **3+ times** with non-trivial quirks, spawn a dedicated topic guide (e.g. `commands.md` or `mcp.md`).
     * When a section in `flow.md`, `playbook.md`, or `gotchas.md` exceeds **~30 lines**, extract it into a dynamic topic guide and link it in `agent.md`.
5. **Master Index Sync**: Update `dev_md_guides/agent.md` summary rows to reflect newly added or updated knowledge.

---

### Phase 2: Apply Per-File Update Rules

Follow `references/update-rules.md` and `references/file-formats.md` strictly:

| File | Operation | Size Cap | Target Content |
|---|---|---|---|
| `whereami.md` | **Update in-place + Rotate** | Unbounded | Current position, directory map, exact next steps, detailed active session (files changed, gotchas checkpoint; NO raw diffs/commands). Gitignored by default. |
| `.whereami/whereami_history.md` | **Prepend on session rotation** | Unbounded | Completed past sessions moved from `whereami.md` with files changed and gotcha/ADR links (NO raw diffs/commands). Gitignored by default. |
| `dev_com_agent.md` | **Seed + Router Sync** | ~50 lines | Universal root router directing agents to `whereami.md`, `agent.md`, and core invariants. |
| `dev_md_guides/agent.md` | **Surgical / Auto-Sync** | ~180 lines | Master summary table, dynamic topic index, and auto-generated file inventory. |
| `dev_md_guides/structure.md` | **Regenerate fully** | ~150 lines | Folder purpose, key entry points, architectural boundaries, and discovered dependency links. |
| `dev_md_guides/features.md` | **Surgical Patch** | ~250 lines | Keep status current (Done / In Progress / Planned / Removed). Never delete an unmentioned feature row. |
| `dev_md_guides/branch.md` | **Overwrite fully** | ~40 lines | Active branch, current milestone, status (in progress / blocked / ready), uncommitted diffs, and blockers. |
| `dev_md_guides/memory.md` | **Append + Prune** | ~300 lines | ADR entries (context, decision, consequences, rejected alternatives) and immutable system invariants. Prune only if superseded. |
| `dev_md_guides/gotchas.md` | **Append + Categorize**| ~300 lines | Major Blockers vs. Minor Quirks, root cause analysis, exact fixes, and fix mechanics. |
| `dev_md_guides/flow.md` | **Append + Maintain** | ~250 lines | Procedural execution recipes, pipeline workflows, test sequences, and verification checklists. |
| `dev_md_guides/playbook.md` | **Append + Maintain** | ~300 lines | Standard operational playbooks, framework setup recipes, prerequisites, execution commands, and rollback protocols. |
| `dev_md_guides/solution.md` | **Mutable Evolution Ledger** | ~300 lines | Validated problem resolutions, empirical ground truths, parameter refinements (Baseline -> X+Y), and what failed. |
| `dev_md_guides/changelog.md` | **Append-only** | ~500 lines | Prepend new timestamped session audit with AST modifications and command results. Archive older entries when limit exceeded. |
| `dev_md_guides/directory.md.sample` (and `directory.md`) | **Seed + Local Maintain** | ~100 lines | Workspace paths, servers, backend/frontend links, ports. Only `directory.md.sample` is committed to GitHub. |
| `dev_md_guides/credentials.md.sample` (and `credentials.md`) | **Seed + Local Maintain** | ~100 lines | Sanitized credentials schema. Only `credentials.md.sample` is committed to GitHub. Real secrets stay local in `credentials.md`. |
| `dev_md_guides/local.agent.md` (and `local.*.md`) | **Seed + Local Maintain** | ~100 lines | Local private overrides and sensitive team notes. Strictly gitignored, never committed. |
| Dynamic Topics (`commands.md`, `mcp.md`) | **Create when triggered** | ~150 lines | In-depth operational reference for recurring commands or MCP integrations. |

---

### Phase 3: Cross-Link and Verify

- Ensure `dev_com_agent.md` links correctly to `dev_md_guides/agent.md`.
- Ensure every living guide is represented with an executive summary in `dev_md_guides/agent.md`.
- Ensure every active feature in `features.md` maps to a physical directory or module documented in `structure.md`.
- Ensure decision entries in `changelog.md` reference corresponding ADR entries in `memory.md` rather than duplicating long rationale.
- Ensure failure resolutions in `changelog.md` point to entries in `gotchas.md` and verified resolutions in `solution.md`.
- Ensure markdown guides reference services and directories via `directory.md` instead of hardcoding raw paths, IPs, or ports.
- Ensure `whereami.md` has updated Current Position, Resume Next, Files Changed, and completed Gotchas Checkpoint (with zero raw diffs, zero command dumps, and zero secrets).
- Verify that `dev_md_guides/directory.md`, `dev_md_guides/credentials.md`, `whereami.md`, `.whereami/`, and any `local.*.md` files are ignored in `.gitignore`, and only `*.sample` files are tracked (unless the user explicitly confirms committing `whereami.md` after a clean secret scan).
- Run the credential leak scanner to verify zero unredacted secrets exist in tracked files.
- Validate that all markdown headers adhere to `references/file-formats.md`.
- Ensure line count limits are respected.

---

### Phase 4: Report and Rehydrate

1. **Terse Chat Report**: Provide a concise 3–5 line summary of what was written and updated. Do not dump the full file contents into the chat.
2. **Context Rehydration**:
   - In subsequent sessions or after a context reset, start at [`dev_com_agent.md`](../dev_com_agent.md), read [`dev_md_guides/agent.md`](agent.md), then read targeted guides (`branch.md`, `gotchas.md`, `solution.md`, `playbook.md`, `flow.md`, `features.md`) to rehydrate state and resume execution.
   - For architectural tasks, consult `dev_md_guides/memory.md` to guarantee alignment with immutable project invariants.
   - When resolving local paths, backend APIs, or frontend dev servers, consult `dev_md_guides/directory.md`.
   - For secret requirements and auth configurations, reference `dev_md_guides/credentials.md.sample` for schema and local `dev_md_guides/credentials.md` for active values.

---

## Skill Assets

- `scripts/run_compactor.py`: Deterministic Python extraction engine with secret leak scanner, dynamic guide discovery, and gitignore guard.
- `scripts/gather_context.sh`: Shell extraction script with credential tracking audit and agent index reporting.
- `references/update-rules.md`: Complete update semantics, size boundaries, credential security rules, and archiving procedures per file.
- `references/file-formats.md`: Required markdown section structures for all guide files (including `dev_com_agent.md`, `agent.md`, `gotchas.md`, `flow.md`, `playbook.md`, `solution.md`, `local.agent.md`, `commands.md`, `mcp.md`).
- `templates/*.md`: Starting skeletons for `dev_com_agent.md`, `agent.md`, `branch.md`, `features.md`, `structure.md`, `memory.md`, `gotchas.md`, `flow.md`, `playbook.md`, `solution.md`, `local.agent.md`, `commands.md`, `mcp.md`, `changelog.md`, `directory.md.sample`, `directory.md`, `credentials.md.sample`, `credentials.md`.

