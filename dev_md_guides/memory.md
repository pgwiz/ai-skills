# Project Memory Bank & Architecture Decision Records (ADR)
_Durable knowledge — decisions, gotchas, conventions. Not a log._

## Architecture decisions

### ADR-0001: Separation of dev-md-compactor from agent-memory
- **Date**: 2026-09-09
- **Status**: ACCEPTED
- **Context**: Autonomous software engineering agents need both general session bootstrap/conventions and specialized AST-driven context compaction. Combining them into one monolithic skill inflates per-turn token spend.
- **Decision**: Keep `agent-memory` as the developer identity/session convention skill, and establish `dev-md-compactor` as a dedicated, specialized living documentation & AST context compaction skill.
- **Consequences**: Clear separation of concerns; low persistent token overhead; progressive disclosure enabled.
- **Rejected Alternatives**: Merging into a single monolithic skill (rejected due to token overhead and role confusion).

### ADR-0002: Dual Python Engine and Shell Context Extractor
- **Date**: 2026-09-09
- **Status**: ACCEPTED
- **Context**: Agent runtimes run across diverse operating systems (Windows PowerShell, macOS zsh, Linux bash). Shell-only scripts break in native Windows environments lacking bash in PATH.
- **Decision**: Implement `run_compactor.py` using Python 3.10+ standard library (`ast`, `subprocess`, `pathlib`) as the primary cross-platform engine, while retaining `gather_context.sh` for bash parity.
- **Consequences**: Zero external dependencies; 100% cross-platform parity on Windows, Linux, and macOS.

### ADR-0003: Centralized Environment & Directory Catalog (directory.md / directory.md.sample)
- **Date**: 2026-09-14
- **Status**: ACCEPTED
- **Context**: Hardcoding local filesystem paths, server IP addresses, backend API endpoints, and frontend URLs across markdown files causes cross-developer portability issues, documentation drift, and severe risk of leaking internal infrastructure or private paths when pushed to GitHub.
- **Decision**: Introduce `directory.md` in `dev_md_guides/` as the single source of truth for all environment paths, servers, backend links, frontend links, and ports. All other markdown guides must reference keys from `directory.md` instead of hardcoding paths. To protect private network configurations, `directory.md` is gitignored by default and only `directory.md.sample` (with sanitized example schemas) is committed and deployed to GitHub.
- **Consequences**: Zero hardcoded environment paths in documentation; seamless git safety; deterministic onboarding across local, staging, and production environments.
- **Rejected Alternatives**: Committing actual `directory.md` directly (rejected due to privacy and local machine path leaks); environment variable interpolation in markdown (rejected due to markdown renderer incompatibility).

### ADR-0004: Isolated Credentials Management & Mandatory Agent Warning Protocol
- **Date**: 2026-09-14
- **Status**: ACCEPTED
- **Context**: Project development requires secret credentials (API keys, database passwords, OAuth secrets, JWT signing keys). Accidental leaks of secrets into git repositories result in severe security breaches, compromised cloud environments, and indelible git history contamination.
- **Decision**: Store active project credentials strictly in `dev_md_guides/credentials.md`, which MUST be ignored by `.gitignore` at all times. Only commit a sanitized template `credentials.md.sample` containing mock/redacted placeholders. Furthermore, enforce an inviolable agent protocol: if any user ever requests or instructs committing credentials or `credentials.md` to git/GitHub, the agent must NEVER do so silently, and MUST first issue an explicit, high-visibility security warning detailing the severe risks of secret exposure and require explicit user confirmation. In addition, `run_compactor.py` executes automated secret leak scans on all git-tracked guides.
- **Consequences**: Zero accidental credential leakage into git; proactive detection of unredacted keys; strict human-in-the-loop gate before any intentional secret commit.
- **Rejected Alternatives**: Embedding secrets in `.env` without centralized markdown schema (lacks agent schema awareness); allowing automatic committing of credentials on user prompt without warnings (rejected due to extreme security risk).

### ADR-0005: Cross-Agent Live Handoff (`whereami.md` + `.whereami/`) & Non-Destructive Compactor Default
- **Date**: 2026-12-06
- **Status**: ACCEPTED
- **Context**: Jumping between different AI coding agents (Antigravity, Claude Code, Copilot, Codex, Cursor, Windsurf, Cline) caused session continuity loss because each runtime reads its own instruction file (`GEMINI.md`, `CLAUDE.md`, `AGENTS.md`, etc.) and automated `run_compactor.py` runs overwrote existing agent-curated guides (`branch.md`, `structure.md`, `changelog.md`).
- **Decision**: Establish root `whereami.md` (unbounded live GPS, directory map, exact next steps, and active session files changed — no raw diffs or command dumps) paired with `.whereami/whereami_history.md` for rotated completed sessions. Connect any agent runtime via thin managed `<!-- WHEREAMI:START -->...<!-- WHEREAMI:END -->` router blocks without overwriting custom rules. Ignore `whereami.md` and `.whereami/` in `.gitignore` by default (secret-scanned; commit only on explicit user confirmation). Update `run_compactor.py` to skip existing files by default so agents update guides qualitatively, reserving script regeneration for `--refresh`.
- **Consequences**: Seamless cross-agent session resume; zero accidental WIP handoff commits; zero script clobbering of qualitative agent edits.
- **Rejected Alternatives**: OS symlinks (fragile on Windows without Developer Mode); truncating active session details inside `whereami.md` instead of rotating to `.whereami/whereami_history.md`.

## Gotchas
- On Windows PowerShell, output encoding for git commands must use UTF-8 with error replacement to prevent character encoding crashes with non-ASCII commit logs.
- In secret leak scanning, never check multi-line context windows for common English words like "example" or "sample" to determine placeholder status. Real secrets placed near example headers will silently bypass detection; mock validation must inspect the secret token value and immediate delimiter syntax directly.

## Conventions
- Every skill in this repository must provide a valid `SKILL.md` compliant with the Agent Skills open standard (agentskills.io).
- `dev_md_guides/changelog.md` is strictly append-only; never rewrite or delete past entries.
- Never hardcode machine directories, server hostnames, backend links, or frontend links across markdown docs — always resolve and document via `directory.md`.
- Zero Credential Exposure: Never commit `dev_md_guides/credentials.md` or live secrets to GitHub. Always verify `.gitignore` ignores `credentials.md` and whitelists `!credentials.md.sample`.
- Mandatory Warning on Credential Commits: If asked to commit secrets, warn the user explicitly about security risks and require confirmation before proceeding.
- Credential Security Guard: Actively verify via `git ls-files` that `credentials.md` is never tracked in git history or index, even when the active working tree appears clean.
- Strict Anti-Hallucination Audit Protocol: When auditing codebases, report only what actually exists on disk today. Never assume framework defaults. If code is missing, explicitly report "NOT FOUND" instead of guessing. For every claim, cite the exact file path and function/route name. Perform audits in read-only mode.


## Dead ends
- Monolithic memory-bank reads on every prompt turn: abandoned due to severe context window consumption (>5,000 tokens per turn).
