#!/usr/bin/env python3
"""
Deterministic Context Compactor & Living Documentation Engine
Part of the dev-md-compactor agent skill (https://github.com/pgwiz/ai-skills)

Extracts repository ground truth using git and AST parsers to maintain:
  dev_com_agent.md            (seeded if missing: root universal agent router)
  dev_md_guides/
    ├── agent.md              (seeded & maintained: master summary table & inventory)
    ├── branch.md             (overwritten: current branch, HEAD, uncommitted diffs)
    ├── structure.md          (regenerated: directory topography, imports, manifests)
    ├── changelog.md          (append-only: timestamped operational & AST audit)
    ├── features.md           (seeded if missing: feature matrix & SDD progress)
    ├── memory.md             (seeded if missing: ADRs and immutable invariants)
    ├── gotchas.md            (seeded if missing: categorized error & failure tracking)
    ├── flow.md               (seeded if missing: procedural execution recipes)
    ├── directory.md.sample   (seeded if missing: committed sample service/path catalog)
    ├── directory.md          (seeded if missing: local environment catalog, gitignored)
    ├── credentials.md.sample (seeded if missing: committed sample secrets/keys catalog)
    └── credentials.md        (seeded if missing: local active credentials, gitignored)
"""

import ast
import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

# Directories ignored during structural and import scans
IGNORED_DIRS = {
    ".git",
    ".github",
    ".agent",
    ".agents",
    ".gemini",
    ".copilot",
    ".vscode",
    ".idea",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    "target",
    "coverage",
    ".pytest_cache",
    ".mypy_cache",
    ".whereami",
    "dev_md_guides",
}

WHEREAMI_START = "<!-- WHEREAMI:START -->"
WHEREAMI_END = "<!-- WHEREAMI:END -->"

# Supported cross-agent entry router configs pointing any jumped-to agent to whereami.md
AGENT_ROUTER_SPECS = [
    {
        "id": "agents",
        "path": "AGENTS.md",
        "title": "Universal Agent Instructions (`AGENTS.md`)",
        "always": True,
        "repo_markers": ["AGENTS.md"],
        "home_markers": [],
    },
    {
        "id": "gemini",
        "path": "GEMINI.md",
        "title": "Google Antigravity / Gemini Agent Instructions (`GEMINI.md`)",
        "always": False,
        "repo_markers": ["GEMINI.md", ".gemini"],
        "home_markers": [".gemini"],
    },
    {
        "id": "claude",
        "path": "CLAUDE.md",
        "title": "Claude Code Agent Instructions (`CLAUDE.md`)",
        "always": False,
        "repo_markers": ["CLAUDE.md", ".claude"],
        "home_markers": [".claude"],
    },
    {
        "id": "copilot",
        "path": ".github/copilot-instructions.md",
        "title": "GitHub Copilot Instructions",
        "always": False,
        "repo_markers": [".github/copilot-instructions.md", ".github"],
        "home_markers": [".copilot"],
    },
    {
        "id": "cursor",
        "path": ".cursor/rules/whereami.mdc",
        "title": "Cursor Handoff Rule",
        "always": False,
        "repo_markers": [".cursor", ".cursorrules"],
        "home_markers": [".cursor"],
        "frontmatter": "---\ndescription: Read whereami.md and .whereami/whereami_history.md first for live session handoff and continuity\nalwaysApply: true\n---\n\n",
    },
    {
        "id": "windsurf",
        "path": ".windsurfrules",
        "title": "Windsurf Agent Rules",
        "always": False,
        "repo_markers": [".windsurfrules", ".windsurf"],
        "home_markers": [".codeium/windsurf"],
    },
    {
        "id": "cline",
        "path": ".clinerules",
        "title": "Cline Agent Rules",
        "always": False,
        "repo_markers": [".clinerules", ".cline"],
        "home_markers": [".cline"],
    },
]

MANIFEST_FILES = [
    "pyproject.toml",
    "setup.py",
    "requirements.txt",
    "package.json",
    "go.mod",
    "Cargo.toml",
    "Gemfile",
    "composer.json",
    "pom.xml",
    "build.gradle",
    "CMakeLists.txt",
]

# Secret detection patterns for catching accidental leaks in git-tracked guides
SECRET_PATTERNS = [
    (r"\bsk-[a-zA-Z0-9]{20,}\b", "OpenAI / Anthropic API Key (sk-...)"),
    (r"\bsk-proj-[a-zA-Z0-9_\-]{20,}\b", "OpenAI Project API Key"),
    (r"\bsk-ant-api\d{2}-[a-zA-Z0-9_\-]{20,}\b", "Anthropic API Key"),
    (r"\bgh[pousr]_[a-zA-Z0-9]{36,}\b", "GitHub Personal Access / OAuth Token"),
    (r"\bgithub_pat_[a-zA-Z0-9_]{22,}\b", "GitHub Fine-Grained Personal Access Token"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS Access Key ID"),
    (r"\bxox[baprs]-[0-9a-zA-Z]{10,48}\b", "Slack API Token"),
    (r"\b(?:sk|rk)_live_[0-9a-zA-Z]{24,}\b", "Stripe Live Secret Key"),
    (r"\bAIza[0-9A-Za-z\-_]{30,40}\b", "Google API Key"),
    (r"\b(?:postgres|postgresql|postgresql\+[a-z0-9_]+|mysql|mysql\+[a-z0-9_]+|mariadb|mongodb|mongodb\+srv|redis|rediss|amqp|amqps):\/\/[^:\s]+:[^@\s]+@[^\s]+", "Database connection URI with embedded credentials"),
]

PRIVATE_KEY_BLOCK_REGEX = re.compile(
    r"-----BEGIN (?:[A-Z0-9_\-]+ )*PRIVATE KEY(?: BLOCK)?-----(?:[\s\S]*?-----END (?:[A-Z0-9_\-]+ )*PRIVATE KEY(?: BLOCK)?-----)?",
    re.MULTILINE,
)

GENERIC_SECRET_REGEX = re.compile(
    r"""(?i)(?:api[_-]?key|apikey|secret[_-]?key|private[_-]?key|auth[_-]?token|access[_-]?token|client[_-]?secret|password|passwd)\s*[:=]\s*['"]?([a-zA-Z0-9_\-]{12,})['"]?"""
)

PLACEHOLDER_KEYWORDS = (
    "placeholder",
    "sample",
    "redacted",
    "example",
    "change_me",
    "changeme",
    "your_",
    "your-",
    "enc[",
    "mock",
    "dummy",
    "fake",
    "test_key",
    "test-key",
)

TRIVIAL_PLACEHOLDERS = {
    "xxxx",
    "xxxxxx",
    "123456",
    "12345678",
    "123456789",
    "none",
    "null",
    "dummy",
    "fake",
    "test",
    "test_key",
}


def is_placeholder(val: str, line: str = "") -> bool:
    """Checks whether a matched string is a recognized mock placeholder."""
    val_clean = val.strip("`'\" \t\r\n").lower()
    if not val_clean:
        return True
    if val_clean in TRIVIAL_PLACEHOLDERS:
        return True
    for kw in PLACEHOLDER_KEYWORDS:
        if kw in val_clean:
            return True
    # If the token is enclosed in template brackets/placeholders in line (e.g. <val>, [val], ${val})
    if line:
        val_raw = val.strip("`'\" ")
        if f"<{val_raw}>" in line or f"[{val_raw}]" in line or f"${{{val_raw}}}" in line:
            return True
        bracket_pattern = re.search(r"[<\[][^>\]]*" + re.escape(val_raw) + r"[^>\]]*[>\]]", line)
        if bracket_pattern:
            bracket_content = bracket_pattern.group(0).lower()
            if any(k in bracket_content for k in ("placeholder", "sample", "example", "here", "your", "insert", "replace")):
                return True
    return False


def scan_text_for_secrets(text: str, filename: str = "") -> list[dict[str, str | int]]:
    """
    Scans a string for potential hardcoded credentials, API keys, private keys, and tokens.
    Returns a list of match details (type, line, snippet).
    Ignores recognized mock and placeholder values.
    """
    findings: list[dict[str, str | int]] = []
    lines = text.splitlines()

    for line_idx, line in enumerate(lines, start=1):
        # 1. Regex pattern checks per line
        for pattern, desc in SECRET_PATTERNS:
            matches = re.finditer(pattern, line)
            for m in matches:
                matched_str = m.group(0)
                if not is_placeholder(matched_str, line):
                    masked = matched_str[:6] + "..." + matched_str[-4:] if len(matched_str) > 12 else "[REDACTED]"
                    findings.append({
                        "type": desc,
                        "line": line_idx,
                        "snippet": f"Line {line_idx}: {masked}",
                        "file": filename,
                    })

        # 2. Generic secret assignment check
        gen_matches = GENERIC_SECRET_REGEX.finditer(line)
        for gm in gen_matches:
            secret_val = gm.group(1)
            if not is_placeholder(secret_val, line):
                masked = secret_val[:4] + "..." + secret_val[-4:] if len(secret_val) > 10 else "[REDACTED]"
                findings.append({
                    "type": "Potential unredacted credential / secret assignment",
                    "line": line_idx,
                    "snippet": f"Line {line_idx}: {masked}",
                    "file": filename,
                })

    # Private Key block check (handles full multi-line block and escaped inline representation)
    for pkm in PRIVATE_KEY_BLOCK_REGEX.finditer(text):
        block = pkm.group(0)
        if not is_placeholder(block):
            line_idx = text[:pkm.start()].count("\n") + 1
            findings.append({
                "type": "Private Key block",
                "line": line_idx,
                "snippet": f"Line {line_idx}: Private Key block detected",
                "file": filename,
            })

    return findings


def scan_file_for_secrets(file_path: Path) -> list[dict[str, str | int]]:
    """Scans a file for potential secret leaks."""
    if not file_path.exists() or not file_path.is_file():
        return []
    try:
        content = file_path.read_text(encoding="utf-8", errors="replace")
        return scan_text_for_secrets(content, filename=file_path.name)
    except Exception:
        return []


def is_credentials_file_tracked(root_dir: Path, guides_dir: Path) -> bool:
    """Checks whether dev_md_guides/credentials.md is tracked in Git (index or committed tree)."""
    try:
        try:
            rel_cred = (guides_dir / "credentials.md").relative_to(root_dir).as_posix()
        except ValueError:
            rel_cred = f"{guides_dir.name}/credentials.md"

        res = run_cmd(["git", "ls-files", rel_cred], cwd=root_dir)
        return bool(res and rel_cred in res)
    except Exception:
        return False


def is_file_git_tracked(root_dir: Path, file_path: Path) -> bool:
    """Checks whether a specific file is tracked in Git (index or committed tree)."""
    try:
        try:
            rel_path = file_path.relative_to(root_dir).as_posix()
        except ValueError:
            rel_path = file_path.name
        res = run_cmd(["git", "ls-files", rel_path], cwd=root_dir)
        return bool(res and rel_path in res)
    except Exception:
        return False


def check_credentials_security(root_dir: Path, guides_dir: Path) -> dict:
    """
    Performs comprehensive security inspection for credentials.md and local sensitive overrides:
    1. Checks if credentials.md is tracked in git index or committed tree.
    2. Checks if local.*.md or *.local.md private files are tracked in git.
    3. Checks if credentials.md is staged or unignored in working tree.
    4. Returns alert details and recommended remediation.
    """
    try:
        try:
            rel_cred = (guides_dir / "credentials.md").relative_to(root_dir).as_posix()
        except ValueError:
            rel_cred = f"{guides_dir.name}/credentials.md"
    except Exception:
        rel_cred = "dev_md_guides/credentials.md"

    issues: list[str] = []
    is_tracked = is_credentials_file_tracked(root_dir, guides_dir)
    if is_tracked:
        issues.append(f"CRITICAL: '{rel_cred}' is tracked in git repository!")

    # Check for any tracked local.*.md or *.local.md sensitive files in repository
    try:
        tracked_locals = run_cmd(["git", "ls-files", "*local*.md"], cwd=root_dir).splitlines()
        for tl in tracked_locals:
            tl = tl.strip()
            if tl and "templates/" not in tl and (tl.startswith("local.") or tl.endswith(".local.md") or "/local." in tl or ".local.md" in tl):
                is_tracked = True
                issues.append(f"CRITICAL: Local sensitive override '{tl}' is tracked in git! Run: git rm --cached {tl}")
    except Exception:
        pass

    # Check git status for staged or uncommitted exposure
    status_raw = run_cmd(["git", "status", "--porcelain"], cwd=root_dir)
    is_staged = False
    is_untracked_unignored = False
    for line in status_raw.splitlines():
        if len(line) < 3:
            continue
        code = line[:2]
        path_part = line[2:].strip().replace("\\", "/")
        # Handle rename format 'old -> new'
        target_path = path_part.split("->")[-1].strip().strip('"\'')
        if target_path == rel_cred or (target_path.endswith("/credentials.md") and "templates" not in target_path and not target_path.endswith(".sample")):
            if code[0] in ("M", "A", "R", "C") or (code[0] != " " and code[0] != "?"):
                is_staged = True
                issues.append(f"CRITICAL: '{rel_cred}' is staged for commit (status: {code.strip()})!")
            elif code == "??":
                is_untracked_unignored = True
                issues.append(f"WARNING: '{rel_cred}' is not ignored by .gitignore (status: ??)!")

    return {
        "is_tracked": is_tracked,
        "is_staged": is_staged,
        "is_untracked_unignored": is_untracked_unignored,
        "issues": issues,
        "target": rel_cred,
        "warning": generate_credential_commit_warning(rel_cred) if (is_tracked or is_staged) else "",
    }


def scan_guides_for_secrets(
    guides_dir: Path,
    root_dir: Path | None = None,
    include_gitignored: bool = False,
) -> dict[str, list[dict[str, str | int]]]:
    """
    Scans living guides in dev_md_guides/ for accidental secret leaks.
    By default skips gitignored files (directory.md, credentials.md, and local.*.md),
    UNLESS they are accidentally tracked in Git.
    """
    results: dict[str, list[dict[str, str | int]]] = {}
    if not guides_dir.exists() or not guides_dir.is_dir():
        return results

    ignored_filenames = set() if include_gitignored else {"directory.md", "credentials.md"}
    # If root_dir is provided and credentials.md is tracked in Git, do not ignore it!
    if root_dir and not include_gitignored and is_credentials_file_tracked(root_dir, guides_dir):
        ignored_filenames.discard("credentials.md")

    for item in guides_dir.glob("*.md*"):
        name = item.name
        is_local_override = name.startswith("local.") or name.endswith(".local.md")
        if not include_gitignored:
            if name in ignored_filenames or is_local_override:
                # If root_dir provided and file is accidentally tracked in git, do NOT skip scanning!
                if root_dir and (is_file_git_tracked(root_dir, item) or (name == "credentials.md" and is_credentials_file_tracked(root_dir, guides_dir))):
                    pass
                else:
                    continue
        leaks = scan_file_for_secrets(item)
        if leaks:
            results[item.name] = leaks

    return results


def scan_whereami_for_secrets(root_dir: Path) -> dict[str, list[dict[str, str | int]]]:
    """
    Scans root whereami.md and .whereami/*.md files for accidental secret leaks
    before the user ever chooses to commit them.
    """
    results: dict[str, list[dict[str, str | int]]] = {}
    targets: list[tuple[str, Path]] = []

    whereami_path = root_dir / "whereami.md"
    if whereami_path.exists() and whereami_path.is_file():
        targets.append(("whereami.md", whereami_path))

    whereami_dir = root_dir / ".whereami"
    if whereami_dir.exists() and whereami_dir.is_dir():
        for item in sorted(whereami_dir.glob("*.md")):
            if item.is_file():
                targets.append((f".whereami/{item.name}", item))

    for label, path in targets:
        leaks = scan_file_for_secrets(path)
        if leaks:
            results[label] = leaks

    return results


def check_whereami_security(root_dir: Path) -> dict:
    """
    Checks whether whereami.md or .whereami/ files are tracked or staged in git,
    and verifies whether any secrets were detected before committing.
    """
    issues: list[str] = []
    tracked_or_staged: list[str] = []

    for candidate in ("whereami.md", ".whereami"):
        res = run_cmd(["git", "ls-files", candidate], cwd=root_dir)
        if res:
            tracked_or_staged.extend([line.strip() for line in res.splitlines() if line.strip()])

    status_raw = run_cmd(["git", "status", "--porcelain", "whereami.md", ".whereami"], cwd=root_dir)
    for line in status_raw.splitlines():
        if len(line) < 3:
            continue
        code = line[:2]
        path_part = line[2:].strip().replace("\\", "/")
        if code[0] in ("M", "A", "R", "C"):
            tracked_or_staged.append(path_part)

    tracked_or_staged = sorted(set(tracked_or_staged))
    leaks = scan_whereami_for_secrets(root_dir)
    if leaks and tracked_or_staged:
        issues.append(
            f"CRITICAL: Secret leak detected in tracked/staged whereami files ({', '.join(leaks.keys())})!"
        )
    elif tracked_or_staged:
        issues.append(
            f"NOTICE: whereami handoff files ({', '.join(tracked_or_staged)}) are tracked/staged in Git; ensure user confirmed committing them."
        )

    return {
        "tracked_or_staged": tracked_or_staged,
        "leaks": leaks,
        "issues": issues,
    }


def generate_credential_commit_warning(target: str = "dev_md_guides/credentials.md") -> str:
    """
    Generates an explicit critical security warning required before ever staging or committing credentials.
    """
    return (
        "====================================================================\n"
        "CRITICAL SECURITY WARNING: ATTEMPT TO COMMIT SENSITIVE CREDENTIALS\n"
        "====================================================================\n"
        f"Target: '{target}'\n\n"
        "DANGER & SECURITY RISKS:\n"
        "1. Exposing live credentials on GitHub or remote repositories allows unauthorized\n"
        "   access to databases, cloud infrastructure, AI models, and private systems.\n"
        "2. Git history is permanent. Even if deleted in a later commit, secrets remain in\n"
        "   the commit tree and git packfiles until scrubbed with filter-repo/BFG.\n"
        "3. Automated GitHub secret scanners and malicious scrapers index public commits within seconds.\n\n"
        "REQUIRED AGENT PROTOCOL:\n"
        "- Real credentials belong ONLY in 'dev_md_guides/credentials.md' (MUST be gitignored).\n"
        "- Only 'dev_md_guides/credentials.md.sample' with mock placeholders is committed.\n"
        "- The agent MUST NEVER commit credentials without first issuing this warning and\n"
        "  receiving explicit user confirmation acknowledging the risk.\n"
        "============================================================================="
    )


def run_cmd(cmd: list[str], cwd: Path | None = None) -> str:
    """Execute a shell/git command safely and return stripped stdout."""
    try:
        res = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            check=True,
            encoding="utf-8",
            errors="replace",
        )
        return res.stdout.strip()
    except Exception:
        return ""


def get_git_info(root_dir: Path) -> dict:
    """Extracts git branch, commit lineage, tracking, and uncommitted changes."""
    is_git = run_cmd(["git", "rev-parse", "--is-inside-work-tree"], cwd=root_dir)
    if is_git != "true":
        return {
            "is_git": False,
            "branch": "not-a-git-repo",
            "head_hash": "none",
            "head_msg": "none",
            "upstream": "none",
            "tracking": "no upstream",
            "uncommitted": [],
            "recent_commits": [],
        }

    branch = run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=root_dir) or "HEAD"
    head_hash = run_cmd(["git", "rev-parse", "--short", "HEAD"], cwd=root_dir) or "none"
    head_msg = run_cmd(["git", "log", "-1", "--pretty=%B"], cwd=root_dir) or ""
    head_first_line = head_msg.splitlines()[0] if head_msg else "No commits"

    # Upstream & Tracking
    upstream = run_cmd(["git", "rev-parse", "--abbrev-ref", "@{upstream}"], cwd=root_dir) or "none"
    tracking = "Up to date"
    if upstream != "none":
        counts = run_cmd(["git", "rev-list", "--left-right", "--count", f"HEAD...{upstream}"], cwd=root_dir)
        if counts:
            parts = counts.split()
            if len(parts) == 2:
                ahead, behind = parts[0], parts[1]
                tracking = f"Ahead {ahead} commits, behind {behind} commits relative to {upstream}"

    # Uncommitted working tree state
    status_raw = run_cmd(["git", "status", "--porcelain"], cwd=root_dir)
    uncommitted = [line.rstrip() for line in status_raw.splitlines() if line.strip()]

    # Recent commits (last 10)
    recent_commits = []
    log_raw = run_cmd(["git", "log", "-10", "--pretty=format:%h|%ad|%s", "--date=iso"], cwd=root_dir)
    if log_raw:
        for line in log_raw.splitlines():
            parts = line.split("|", 2)
            if len(parts) == 3:
                recent_commits.append(parts)

    return {
        "is_git": True,
        "branch": branch,
        "head_hash": head_hash,
        "head_msg": head_first_line,
        "upstream": upstream,
        "tracking": tracking,
        "uncommitted": uncommitted,
        "recent_commits": recent_commits,
    }


def extract_ast_symbols(file_path: Path) -> dict:
    """Extracts top-level functions and class method signatures using Python AST."""
    if not file_path.exists() or file_path.suffix != ".py":
        return {"functions": [], "classes": []}

    try:
        content = file_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(content, filename=str(file_path))
    except Exception:
        return {"functions": [], "classes": []}

    functions = []
    classes = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in node.args.args]
            functions.append(f"{node.name}({', '.join(args)}) [line:{node.lineno}]")
        elif isinstance(node, ast.ClassDef):
            methods = []
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    m_args = [a.arg for a in item.args.args if a.arg != "self"]
                    methods.append(f"{item.name}({', '.join(m_args)})")
            classes.append(f"{node.name} (methods: {', '.join(methods) if methods else 'none'}) [line:{node.lineno}]")

    return {"functions": functions, "classes": classes}


def get_modified_code_symbols(root_dir: Path) -> list[dict]:
    """Identifies modified code files and extracts AST / symbol changes."""
    diff_output = run_cmd(["git", "diff", "--name-only", "HEAD"], cwd=root_dir)
    if not diff_output:
        # Also check unstaged or untracked changes
        diff_output = run_cmd(["git", "status", "--porcelain"], cwd=root_dir)
        changed_paths = []
        for line in diff_output.splitlines():
            if len(line) > 3:
                changed_paths.append(line[3:].strip())
    else:
        changed_paths = [f.strip() for f in diff_output.splitlines() if f.strip()]

    results = []
    for rel_path in changed_paths:
        full_path = root_dir / rel_path
        if full_path.exists() and full_path.is_file():
            if full_path.suffix == ".py":
                signatures = extract_ast_symbols(full_path)
                results.append({
                    "file": rel_path,
                    "type": "python",
                    "functions": signatures["functions"],
                    "classes": signatures["classes"],
                })
            elif full_path.suffix in {".js", ".ts", ".jsx", ".tsx", ".go", ".rs", ".java"}:
                results.append({
                    "file": rel_path,
                    "type": full_path.suffix[1:],
                    "functions": [],
                    "classes": [],
                })
    return results


def build_structure_graph(root_dir: Path) -> tuple[dict, dict, list]:
    """Scans directories, maps module hierarchies, and discovers manifest files."""
    dir_summary: dict[str, list[str]] = {}
    imports_map: dict[str, set[str]] = {}
    found_manifests: list[str] = []

    # Identify manifests at root and subfolders
    for manifest in MANIFEST_FILES:
        manifest_path = root_dir / manifest
        if manifest_path.exists():
            found_manifests.append(manifest)

    for root, dirs, files in os.walk(root_dir):
        # Prune ignored directories in place
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]

        rel_dir = os.path.relpath(root, root_dir)
        if rel_dir == ".":
            rel_dir_label = "root"
        else:
            rel_dir_label = rel_dir.replace("\\", "/")

        # Collect code and config files
        meaningful_files = [
            f for f in files
            if not f.startswith(".")
            and not f.endswith((".pyc", ".pyo", ".log", ".tmp"))
        ]
        if meaningful_files:
            dir_summary[rel_dir_label] = sorted(meaningful_files)

        # Parse Python imports
        for f in files:
            if f.endswith(".py"):
                file_path = Path(root) / f
                try:
                    content = file_path.read_text(encoding="utf-8", errors="replace")
                    tree = ast.parse(content, filename=str(file_path))
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Import):
                            for alias in node.names:
                                top_mod = alias.name.split(".")[0]
                                imports_map.setdefault(rel_dir_label, set()).add(top_mod)
                        elif isinstance(node, ast.ImportFrom) and node.module:
                            top_mod = node.module.split(".")[0]
                            imports_map.setdefault(rel_dir_label, set()).add(top_mod)
                except Exception:
                    continue

    return dir_summary, imports_map, found_manifests


def write_branch_md(guides_dir: Path, git_info: dict) -> None:
    """Overwrites dev_md_guides/branch.md with active worktree and divergence status."""
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# Branch State & Worktree Topology",
        "",
        f"- **Active Branch**: `{git_info['branch']}`",
        f"- **HEAD Commit**: `{git_info['head_hash']}` — {git_info['head_msg']}",
        f"- **Tracking Status**: {git_info['tracking']}",
        f"- **Last Updated**: {now_utc}",
        "",
        "## Divergence Analysis",
        "",
        "### Recent Commits (Local)",
    ]

    if git_info["recent_commits"]:
        for commit in git_info["recent_commits"]:
            lines.append(f"- `{commit[0]}` ({commit[1]}): {commit[2]}")
    else:
        lines.append("- *(No commit history found)*")

    lines.extend([
        "",
        "### Uncommitted Working Tree State",
    ])

    if git_info["uncommitted"]:
        for item in git_info["uncommitted"]:
            lines.append(f"- `{item}`")
    else:
        lines.append("- *Working tree clean. No uncommitted modifications.*")

    lines.extend([
        "",
        "## Integration Checklist",
        "",
        "- [ ] Working tree cleanly committed or stashed before branch switch",
        "- [ ] Rebase / sync with upstream verified",
        "- [ ] Code passes test and lint gates",
        "",
    ])

    (guides_dir / "branch.md").write_text("\n".join(lines), encoding="utf-8")


def write_structure_md(
    guides_dir: Path,
    dir_summary: dict,
    imports_map: dict,
    manifests: list[str],
    catalog: dict[str, str] | None = None,
) -> None:
    """Regenerates dev_md_guides/structure.md with directory map and dependency graph."""
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# Codebase Architecture & Directory Dependency Graph",
        f"_Last regenerated: {now_utc} by dev-md-compactor_",
        "",
        "## Project Manifests & Build Tools",
    ]

    if manifests:
        for m in sorted(manifests):
            lines.append(f"- `{m}`")
    else:
        lines.append("- *(No standard build manifests detected at root)*")

    lines.extend([
        "",
        "## Module Directory Topography",
        "",
    ])

    for dir_name, files in sorted(dir_summary.items()):
        lines.append(f"### `{dir_name}/`")
        sample_files = files[:8]
        overflow = f" (+{len(files) - 8} more)" if len(files) > 8 else ""
        lines.append(f"- **Files ({len(files)})**: `{', '.join(sample_files)}`{overflow}")

        deps = sorted(imports_map.get(dir_name, set()))
        if deps:
            lines.append(f"- **Discovered Module Dependencies**: `{', '.join(deps)}`")
        lines.append("")

    lines.extend([
        "## Environment & Directory Catalog Reference",
        "- Central Catalog: `dev_md_guides/directory.md` (sample committed as `dev_md_guides/directory.md.sample`).",
        "- All workspace paths, servers, backend links, frontend links, and external endpoints are centralized in this catalog.",
        "- Invariant: Never hardcode local filesystem paths or network URLs directly across project markdown files.",
        "",
        "## Credentials & Secrets Reference",
        "- Central Secrets Schema: `dev_md_guides/credentials.md` (sample committed as `dev_md_guides/credentials.md.sample`).",
        "- Real secrets and sensitive tokens are kept strictly local in `credentials.md` and MUST NEVER be committed to GitHub.",
        "- Invariant: Never commit credentials to GitHub; if the user ever specifies committing credentials, the agent must first explicitly warn the user about critical security risks.",
        "",
        "## Architectural Invariants & Boundary Rules",
        "- Internal modules should adhere to defined dependency boundaries without cyclic imports.",
        "- Configuration, secrets, and environment overrides must not be hardcoded in application logic.",
        "- Zero Hardcoded Endpoints: Do not hardcode machine directories, server IPs, backend links, or frontend links across markdown docs; resolve and reference them via directory.md (only directory.md.sample is committed to version control).",
        "- Zero Credential Exposure: Never commit credentials.md or real secrets to git/GitHub. Only credentials.md.sample with sanitized placeholders is tracked. If the user explicitly asks to commit credentials, issue a critical security warning and require confirmation before proceeding.",
        "",
    ])

    (guides_dir / "structure.md").write_text("\n".join(lines), encoding="utf-8")


def append_changelog_md(guides_dir: Path, modified_nodes: list[dict], git_info: dict) -> None:
    """Appends an operational compaction record to dev_md_guides/changelog.md."""
    log_path = guides_dir / "changelog.md"
    header = "# Session Operational Changelog\n_Append-only. Newest first. Never edit past entries._\n\n"

    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    entry_lines = [
        f"## [{now_utc}] — Branch `{git_info['branch']}` (HEAD: `{git_info['head_hash']}`)",
        "- **Event**: Automated Context Compaction",
        "- **Operational Scope**: Synchronized repository ground-truth into `dev_md_guides/`",
        "",
        "### AST & Code Modifications",
    ]

    if modified_nodes:
        for node in modified_nodes:
            entry_lines.append(f"- **File**: `{node['file']}` ({node['type']})")
            if node.get("functions"):
                entry_lines.append(f"  - *Functions*: {', '.join(node['functions'])}")
            if node.get("classes"):
                entry_lines.append(f"  - *Classes*: {', '.join(node['classes'])}")
    else:
        entry_lines.append("- *No AST code modifications detected in active diff.*")

    entry_lines.extend(["", "---", ""])
    new_entry = "\n".join(entry_lines)

    if log_path.exists():
        existing = log_path.read_text(encoding="utf-8")
        # Prepend new entry right after header
        if existing.startswith("# Session Operational Changelog"):
            parts = existing.split("\n\n", 1)
            updated = parts[0] + "\n\n" + new_entry + (parts[1] if len(parts) > 1 else "")
        else:
            updated = header + new_entry + existing
    else:
        updated = header + new_entry

    log_path.write_text(updated, encoding="utf-8")


def ensure_directory_gitignored(root_dir: Path, guides_dir: Path) -> None:
    """Ensures local directory.md is added to .gitignore so private paths/servers aren't committed."""
    gitignore_path = root_dir / ".gitignore"

    try:
        try:
            rel_guides = guides_dir.relative_to(root_dir).as_posix()
        except ValueError:
            rel_guides = guides_dir.name

        if rel_guides == ".":
            target_ignore = "directory.md"
            target_allow = "!directory.md.sample"
        else:
            target_ignore = f"{rel_guides}/directory.md"
            target_allow = f"!{rel_guides}/directory.md.sample"

        content = ""
        lines = []
        if gitignore_path.exists():
            content = gitignore_path.read_text(encoding="utf-8", errors="replace")
            lines = [line.strip() for line in content.splitlines()]
        elif not (root_dir / ".git").exists() and not any(root_dir.glob(".git*")):
            # Not in a git repo and no existing .gitignore, skip creating
            return

        needs_ignore = target_ignore not in lines and "directory.md" not in lines and f"/{target_ignore}" not in lines
        needs_allow = target_allow not in lines and f"!/{target_allow[1:]}" not in lines

        additions = []
        if needs_ignore:
            additions.append(target_ignore)
        if needs_allow:
            additions.append(target_allow)

        if additions:
            block = "# dev_md_guides local environment catalog (deploy sample only)\n" + "\n".join(additions) + "\n"
            if content.strip():
                new_content = content.rstrip() + "\n\n" + block
            else:
                new_content = block
            gitignore_path.write_text(new_content, encoding="utf-8")

        # Also ensure credentials.md is gitignored
        ensure_credentials_gitignored(root_dir, guides_dir)
    except Exception:
        pass


def ensure_credentials_gitignored(root_dir: Path, guides_dir: Path) -> None:
    """Ensures local credentials.md is added to .gitignore so private secrets aren't committed."""
    gitignore_path = root_dir / ".gitignore"

    try:
        try:
            rel_guides = guides_dir.relative_to(root_dir).as_posix()
        except ValueError:
            rel_guides = guides_dir.name

        if rel_guides == ".":
            target_ignore = "credentials.md"
            target_allow = "!credentials.md.sample"
        else:
            target_ignore = f"{rel_guides}/credentials.md"
            target_allow = f"!{rel_guides}/credentials.md.sample"

        content = ""
        lines = []
        if gitignore_path.exists():
            content = gitignore_path.read_text(encoding="utf-8", errors="replace")
            lines = [line.strip() for line in content.splitlines()]
        elif not (root_dir / ".git").exists() and not any(root_dir.glob(".git*")):
            # Not in a git repo and no existing .gitignore, skip creating
            return

        needs_ignore = target_ignore not in lines and "credentials.md" not in lines and f"/{target_ignore}" not in lines
        needs_allow = target_allow not in lines and f"!/{target_allow[1:]}" not in lines

        additions = []
        if needs_ignore:
            additions.append(target_ignore)
        if needs_allow:
            additions.append(target_allow)

        if additions:
            block = "# dev_md_guides local credentials (deploy sample only)\n" + "\n".join(additions) + "\n"
            if content.strip():
                new_content = content.rstrip() + "\n\n" + block
            else:
                new_content = block
            gitignore_path.write_text(new_content, encoding="utf-8")

        # Also ensure local overrides are gitignored
        ensure_local_overrides_gitignored(root_dir, guides_dir)
    except Exception:
        pass


def ensure_local_overrides_gitignored(root_dir: Path, guides_dir: Path) -> None:
    """Ensures local.*.md and *.local.md patterns are added to .gitignore so sensitive local overrides aren't committed."""
    gitignore_path = root_dir / ".gitignore"

    try:
        try:
            rel_guides = guides_dir.relative_to(root_dir).as_posix()
        except ValueError:
            rel_guides = guides_dir.name

        patterns = [
            "/local.*.md",
            "/*.local.md",
        ]
        if rel_guides != ".":
            patterns.extend([
                f"{rel_guides}/local.*.md",
                f"{rel_guides}/*.local.md",
            ])

        content = ""
        lines = []
        if gitignore_path.exists():
            content = gitignore_path.read_text(encoding="utf-8", errors="replace")
            lines = [line.strip() for line in content.splitlines()]
        elif not (root_dir / ".git").exists() and not any(root_dir.glob(".git*")):
            return

        needed = [p for p in patterns if p not in lines and f"/{p}" not in lines]
        if needed:
            block = "# Local private guide overrides and sensitive documentation (never commit)\n" + "\n".join(needed) + "\n"
            if content.strip():
                new_content = content.rstrip() + "\n\n" + block
            else:
                new_content = block
            gitignore_path.write_text(new_content, encoding="utf-8")
    except Exception:
        pass


def ensure_whereami_gitignored(root_dir: Path) -> None:
    """Ensures whereami.md and .whereami/ are added to .gitignore by default (commit only after secret check + user confirmation)."""
    gitignore_path = root_dir / ".gitignore"

    try:
        content = ""
        lines = []
        if gitignore_path.exists():
            content = gitignore_path.read_text(encoding="utf-8", errors="replace")
            lines = [line.strip() for line in content.splitlines()]
        elif not (root_dir / ".git").exists() and not any(root_dir.glob(".git*")):
            return

        patterns = ["/whereami.md", "/.whereami/"]
        needed = [
            p for p in patterns
            if p not in lines and p.lstrip("/") not in lines and p.rstrip("/") not in lines
        ]
        if needed:
            block = "# Live cross-agent handoff state & session history (commit only after secret scan + user confirmation)\n" + "\n".join(needed) + "\n"
            if content.strip():
                new_content = content.rstrip() + "\n\n" + block
            else:
                new_content = block
            gitignore_path.write_text(new_content, encoding="utf-8")
    except Exception:
        pass


def load_directory_catalog_grouped(guides_dir: Path) -> dict[str, dict[str, str]]:
    """
    Parses key-value mappings from directory.md (or directory.md.sample fallback)
    grouped by category header.
    """
    target = guides_dir / "directory.md"
    if not target.exists():
        target = guides_dir / "directory.md.sample"
    if not target.exists():
        return {}

    grouped: dict[str, dict[str, str]] = {}
    current_category = "General"
    in_code_block = False

    try:
        content = target.read_text(encoding="utf-8-sig", errors="replace")
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            # Code fence toggle
            if line.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                continue

            # Category headers: e.g. ## 1. Local Workspace & Project Directories
            header_match = re.match(r"^#{2,4}\s+(?:(?:\d+[\.\)]\s*)?)(.*)$", line)
            if header_match:
                cat_title = header_match.group(1).strip()
                current_category = cat_title
                grouped.setdefault(current_category, {})
                continue

            # Table rows: | Key | Value | Notes |
            if line.startswith("|") and line.endswith("|"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                if len(cells) >= 2:
                    # Ignore separator rows like |---|---|
                    if all(set(c) <= {"-", ":", " "} for c in cells):
                        continue
                    # Ignore table header rows
                    if cells[0].lower() in ("key", "name", "service", "service name", "directory", "item", "variable", "endpoint") and \
                       cells[1].lower() in ("value", "url", "path", "endpoint", "endpoint url", "link"):
                        continue
                    key = cells[0].strip("*_`")
                    val = cells[1]
                    if val.startswith("`") and val.endswith("`") and val.count("`") == 2:
                        val = val[1:-1].strip()
                    if key:
                        grouped.setdefault(current_category, {})[key] = val
                continue

            # Bullet points: - **Key**: Value, * `Key`: Value, + Key: Value, 1. **Key**: Value
            bullet_match = re.match(r"^(?:[-*+]|\d+\.)\s+(?:\*\*|__)?`?([^`*_\r\n:]+?)`?(?:\*\*|__)?:\s*(.*)$", line)
            if bullet_match:
                key = bullet_match.group(1).strip()
                val = bullet_match.group(2).strip()
                # If entire value is enclosed in a single pair of backticks, strip them
                if val.startswith("`") and val.endswith("`") and val.count("`") == 2:
                    val = val[1:-1].strip()
                if key:
                    grouped.setdefault(current_category, {})[key] = val
    except Exception:
        pass

    return grouped


def load_directory_catalog(guides_dir: Path) -> dict[str, str]:
    """
    Parses flat key-value mappings from directory.md (or directory.md.sample fallback).
    Allows agents and scripts to resolve logical references without hardcoding.
    """
    grouped = load_directory_catalog_grouped(guides_dir)
    flat: dict[str, str] = {}
    for cat_entries in grouped.values():
        flat.update(cat_entries)
    return flat


def load_credentials_catalog_grouped(guides_dir: Path) -> dict[str, dict[str, str]]:
    """
    Parses key-value mappings from credentials.md (or credentials.md.sample fallback)
    grouped by category header.
    """
    target = guides_dir / "credentials.md"
    if not target.exists():
        target = guides_dir / "credentials.md.sample"
    if not target.exists():
        return {}

    grouped: dict[str, dict[str, str]] = {}
    current_category = "General"
    in_code_block = False

    try:
        content = target.read_text(encoding="utf-8-sig", errors="replace")
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            if line.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                continue

            header_match = re.match(r"^#{2,4}\s+(?:(?:\d+[\.\)]\s*)?)(.*)$", line)
            if header_match:
                cat_title = header_match.group(1).strip()
                current_category = cat_title
                grouped.setdefault(current_category, {})
                continue

            if line.startswith("|") and line.endswith("|"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                if len(cells) >= 2:
                    if all(set(c) <= {"-", ":", " "} for c in cells):
                        continue
                    col0_lower = cells[0].lower()
                    col1_lower = cells[1].lower() if len(cells) > 1 else ""
                    col2_lower = cells[2].lower() if len(cells) > 2 else ""

                    if col0_lower in ("key", "name", "service", "provider", "category", "item", "variable", "token", "credential", "service name") and \
                       (col1_lower in ("value", "url", "path", "endpoint", "link", "key", "name", "token", "secret", "key name") or \
                        col2_lower in ("value", "token", "secret", "link", "endpoint", "notes", "description")):
                        continue

                    if len(cells) >= 3 and any(w in col1_lower for w in ("key", "secret", "name", "token")) and col0_lower not in ("key", "name"):
                        key = cells[1].strip("*_`")
                        val = cells[2]
                    elif len(cells) >= 3 and any(w in col0_lower for w in ("key", "secret", "name", "token", "password")):
                        key = cells[0].strip("*_`")
                        val = cells[1]
                    elif len(cells) >= 3 and col2_lower and not any(w in col2_lower for w in ("description", "note", "comment")):
                        key = cells[1].strip("*_`")
                        val = cells[2]
                    else:
                        key = cells[0].strip("*_`")
                        val = cells[1]

                    if val.startswith("`") and val.endswith("`") and val.count("`") == 2:
                        val = val[1:-1].strip()
                    if key:
                        grouped.setdefault(current_category, {})[key] = val
                continue

            bullet_match = re.match(r"^(?:[-*+]|\d+\.)\s+(?:\*\*|__)?`?([^`*_\r\n:]+?)`?(?:\*\*|__)?:\s*(.*)$", line)
            if bullet_match:
                key = bullet_match.group(1).strip()
                val = bullet_match.group(2).strip()
                if val.startswith("`") and val.endswith("`") and val.count("`") == 2:
                    val = val[1:-1].strip()
                if key:
                    grouped.setdefault(current_category, {})[key] = val
    except Exception:
        pass

    return grouped


def load_credentials_catalog(guides_dir: Path) -> dict[str, str]:
    """
    Parses flat key-value mappings from credentials.md (or credentials.md.sample fallback).
    """
    grouped = load_credentials_catalog_grouped(guides_dir)
    flat: dict[str, str] = {}
    for cat_entries in grouped.values():
        flat.update(cat_entries)
    return flat


GUIDE_CATEGORIES = {
    "agent.md": "Master Index",
    "branch.md": "Worktree State",
    "changelog.md": "Operational Audit",
    "credentials.md": "Secrets (Local)",
    "credentials.md.sample": "Secrets (Sample)",
    "directory.md": "Environment (Local)",
    "directory.md.sample": "Environment (Sample)",
    "features.md": "Feature Matrix",
    "flow.md": "Execution Flows",
    "gotchas.md": "Failure Modes",
    "memory.md": "Decisions & ADRs",
    "playbook.md": "Operational Playbooks",
    "solution.md": "Proven Solutions",
    "structure.md": "Architecture",
    "commands.md": "Dynamic Topic",
    "mcp.md": "Dynamic Topic",
    "local.agent.md": "Local Private Override",
}


def discover_guide_files(guides_dir: Path) -> list[dict]:
    """
    Scans guides_dir for all .md and .md.sample files, computing line counts, categories, and status.
    """
    files_info = []
    if not guides_dir.exists() or not guides_dir.is_dir():
        return files_info

    for item in sorted(guides_dir.iterdir(), key=lambda p: p.name.lower()):
        if not item.is_file():
            continue
        if item.suffix == ".md" or item.name.endswith(".md.sample"):
            name = item.name
            try:
                content = item.read_text(encoding="utf-8", errors="replace")
                line_count = len(content.splitlines())
            except Exception:
                line_count = 0

            category = GUIDE_CATEGORIES.get(name, "Dynamic Topic")
            if name.startswith("local.") or name.endswith(".local.md"):
                category = "Local Private Override"
                status = "Gitignored"
            elif name in ("credentials.md", "directory.md"):
                status = "Gitignored"
            elif name.endswith(".sample"):
                status = "Committed"
            else:
                status = "Active"

            try:
                mtime = datetime.date.fromtimestamp(item.stat().st_mtime).isoformat()
            except Exception:
                mtime = datetime.date.today().isoformat()

            files_info.append({
                "name": name,
                "filename": name,
                "lines": line_count,
                "category": category,
                "status": status,
                "last_modified": mtime,
            })
    return files_info


def update_agent_inventory(guides_dir: Path) -> None:
    """
    Dynamically discovers all guide files in guides_dir and updates
    the Structural Documentation Inventory section in dev_md_guides/agent.md.
    """
    agent_path = guides_dir / "agent.md"
    if not agent_path.exists():
        return

    files_info = discover_guide_files(guides_dir)
    table_lines = [
        "| File | Lines | Category | Status | Last Modified |",
        "|---|---|---|---|---|",
    ]
    for fi in files_info:
        table_lines.append(f"| `{fi['filename']}` | {fi['lines']} | {fi['category']} | {fi['status']} | {fi['last_modified']} |")

    inventory_table = "\n".join(table_lines)
    inventory_block = f"<!-- AUTO-GENERATED BY COMPACTOR: DO NOT EDIT DIRECTLY -->\n{inventory_table}\n<!-- END AUTO-GENERATED INVENTORY -->"

    content = agent_path.read_text(encoding="utf-8", errors="replace")
    start_tag = "<!-- AUTO-GENERATED BY COMPACTOR: DO NOT EDIT DIRECTLY -->"
    end_tag = "<!-- END AUTO-GENERATED INVENTORY -->"

    if start_tag in content and end_tag in content:
        prefix = content.split(start_tag, 1)[0]
        suffix = content.split(end_tag, 1)[1]
        new_content = prefix + inventory_block + suffix
    else:
        section = f"\n\n## 3. Structural Documentation Inventory\n\n{inventory_block}\n"
        new_content = content.rstrip() + section

    final_lines = len(new_content.splitlines())
    # Update agent.md line count in table so it self-consistently reflects itself
    for fi in files_info:
        if fi["filename"] == "agent.md" and fi["lines"] != final_lines:
            fi["lines"] = final_lines
            table_lines = [
                "| File | Lines | Category | Status | Last Modified |",
                "|---|---|---|---|---|",
            ]
            for f in files_info:
                table_lines.append(f"| `{f['filename']}` | {f['lines']} | {f['category']} | {f['status']} | {f['last_modified']} |")
            inventory_table = "\n".join(table_lines)
            inventory_block = f"<!-- AUTO-GENERATED BY COMPACTOR: DO NOT EDIT DIRECTLY -->\n{inventory_table}\n<!-- END AUTO-GENERATED INVENTORY -->"
            if start_tag in content and end_tag in content:
                new_content = prefix + inventory_block + suffix
            else:
                new_content = content.rstrip() + f"\n\n## 3. Structural Documentation Inventory\n\n{inventory_block}\n"
            break

    agent_path.write_text(new_content, encoding="utf-8")


def count_gotchas(guides_dir: Path) -> dict[str, int]:
    """Counts major blockers and minor quirks in gotchas.md."""
    target = guides_dir / "gotchas.md"
    if not target.exists():
        return {"total": 0, "major": 0, "minor": 0}
    try:
        content = target.read_text(encoding="utf-8", errors="replace")
        major = len(re.findall(r"-\s*\*\*Severity\*\*:\s*Major", content, re.IGNORECASE))
        minor = len(re.findall(r"-\s*\*\*Severity\*\*:\s*Minor", content, re.IGNORECASE))
        total_gotcha_headers = len(re.findall(r"^###\s+GOTCHA-", content, re.MULTILINE))

        # If no explicit severity tags, attempt section-based counting
        if major == 0 and minor == 0:
            major_sec = re.search(r"##\s+\d*[\.\)]?\s*Major\b.*?(?=\n##\s|\Z)", content, re.DOTALL | re.IGNORECASE)
            minor_sec = re.search(r"##\s+\d*[\.\)]?\s*Minor\b.*?(?=\n##\s|\Z)", content, re.DOTALL | re.IGNORECASE)
            if major_sec:
                major = len(re.findall(r"^###\s+", major_sec.group(0), re.MULTILINE))
            if minor_sec:
                minor = len(re.findall(r"^###\s+", minor_sec.group(0), re.MULTILINE))

        total = max(total_gotcha_headers, major + minor)
        return {"total": total, "major": major, "minor": minor}
    except Exception:
        return {"total": 0, "major": 0, "minor": 0}


def count_workflows(guides_dir: Path) -> int:
    """Counts documented execution workflows in flow.md."""
    target = guides_dir / "flow.md"
    if not target.exists():
        return 0
    try:
        content = target.read_text(encoding="utf-8", errors="replace")
        flows = len(re.findall(r"^##\s+\d+[\.\)]\s+", content, re.MULTILINE))
        if flows == 0:
            flows = len(re.findall(r"^##\s+(?!\s*#)(?![0-9]+[\.\)])[^\n]+", content, re.MULTILINE))
        return flows
    except Exception:
        return 0


def count_playbooks(guides_dir: Path) -> int:
    """Counts documented operational playbooks in playbook.md."""
    target = guides_dir / "playbook.md"
    if not target.exists():
        return 0
    try:
        content = target.read_text(encoding="utf-8", errors="replace")
        play_headers = len(re.findall(r"^###\s+PLAY-", content, re.MULTILINE))
        all_h3 = len(re.findall(r"^###\s+", content, re.MULTILINE))
        return max(play_headers, all_h3)
    except Exception:
        return 0


def count_solutions(guides_dir: Path) -> dict[str, int]:
    """Counts validated solutions in solution.md."""
    target = guides_dir / "solution.md"
    if not target.exists():
        return {"total": 0, "verified": 0, "iterating": 0, "superseded": 0}
    try:
        content = target.read_text(encoding="utf-8", errors="replace")
        sol_headers = len(re.findall(r"^###\s+SOL-", content, re.MULTILINE))
        all_h3 = len(re.findall(r"^###\s+", content, re.MULTILINE))
        verified = len(re.findall(r"-\s*\*\*Status\*\*:\s*`?Verified`?", content, re.IGNORECASE))
        iterating = len(re.findall(r"-\s*\*\*Status\*\*:\s*`?Iterating`?", content, re.IGNORECASE))
        superseded = len(re.findall(r"-\s*\*\*Status\*\*:\s*`?Superseded`?", content, re.IGNORECASE))
        total = max(sol_headers, all_h3, verified + iterating + superseded)
        return {
            "total": total,
            "verified": verified,
            "iterating": iterating,
            "superseded": superseded,
        }
    except Exception:
        return {"total": 0, "verified": 0, "iterating": 0, "superseded": 0}


def seed_static_templates(guides_dir: Path, templates_dir: Path | None, root_dir: Path | None = None) -> tuple[list[str], list[str]]:
    """Seeds dev_com_agent.md (root) and living guides in dev_md_guides/ from templates if they do not exist.
    Returns (created, skipped) lists of relative file paths."""
    created: list[str] = []
    skipped: list[str] = []

    # Infer root_dir if not explicitly passed
    if root_dir is None:
        root_dir = guides_dir.parent if guides_dir.parent != guides_dir else guides_dir

    # 0. Seed dev_com_agent.md at root
    if root_dir:
        root_agent_path = root_dir / "dev_com_agent.md"
        if not root_agent_path.exists():
            template_root_agent = templates_dir / "dev_com_agent.md" if templates_dir else None
            if template_root_agent and template_root_agent.exists():
                root_agent_path.write_text(template_root_agent.read_text(encoding="utf-8"), encoding="utf-8")
            else:
                root_agent_path.write_text(
                    "# Universal Agent Entry Point & Context Router (`dev_com_agent.md`)\n\n"
                    "> **Single Source of Agent Entry & Context Routing**\n"
                    "> Follow progressive disclosure: check `whereami.md` (if present), then read `dev_md_guides/agent.md`.\n\n"
                    "## 1. Master Context Router\n"
                    "0. **Step 0: Check Live Handoff & Past Trail (If Present)**: [`whereami.md`](whereami.md) and [`.whereami/whereami_history.md`](.whereami/whereami_history.md)\n"
                    "1. **Step 1: Read Master Index**: [`dev_md_guides/agent.md`](dev_md_guides/agent.md)\n"
                    "2. **Step 2: Read Targeted Guides**: `branch.md`, `features.md`, `structure.md`, `memory.md`, `gotchas.md`, `flow.md`, `playbook.md`, `solution.md`\n\n"
                    "## 2. Inviolable Core Ground Rules\n"
                    "1. **Zero Hardcoded Endpoints**: Reference `dev_md_guides/directory.md`.\n"
                    "2. **Zero Credential Exposure**: Real secrets in `dev_md_guides/credentials.md` (gitignored). Never commit secrets.\n"
                    "3. **Local Sensitive Overrides Protocol (`local.<filename>.md`)**: Machine-specific and private notes are strictly gitignored.\n"
                    "4. **Proactive Context Compaction Triggers**: Automatically compact at task completion boundaries.\n"
                    "5. **Strict Grounding & Anti-Hallucination Protocol**: Report ONLY verified code on disk; state 'NOT FOUND' instead of guessing; cite file paths and symbol names.\n"
                    "6. **Live Handoff & Secret Safety (`whereami.md` / `.whereami/`)**: No raw diffs or command dumps; gitignored by default and secret-scanned before any user-confirmed commit.\n",
                    encoding="utf-8",
                )
            created.append("dev_com_agent.md")
        else:
            skipped.append("dev_com_agent.md")

    # Track seeded vs existing guides inside guides_dir
    guide_targets = [
        "agent.md", "gotchas.md", "flow.md", "playbook.md", "solution.md",
        "features.md", "memory.md", "directory.md.sample", "directory.md",
        "credentials.md.sample", "credentials.md",
    ]
    pre_existing = {name for name in guide_targets if (guides_dir / name).exists()}

    # 1. Seed dev_md_guides/agent.md
    agent_path = guides_dir / "agent.md"
    if not agent_path.exists():
        template_agent = templates_dir / "agent.md" if templates_dir else None
        if template_agent and template_agent.exists():
            agent_path.write_text(template_agent.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            agent_path.write_text(
                "# Master Agent Index & Living Guides Inventory (`dev_md_guides/agent.md`)\n\n"
                "> **Master Summary & Progressive Disclosure Index**\n"
                "> Consult this table to determine which targeted guide file to load for your active task.\n\n"
                "## 1. Executive Summary Table\n\n"
                "| Guide File | Category | Executive Summary | Target Line Budget |\n"
                "|---|---|---|---|\n"
                "| [`../whereami.md`](../whereami.md) | Live Handoff GPS | Current position, exact next steps, directory map, and detailed active session (unbounded; no raw diffs/commands). | Unbounded |\n"
                "| [`../.whereami/whereami_history.md`](../.whereami/whereami_history.md) | Session History | Past completed sessions rotated from `whereami.md` with files changed and gotcha/ADR links. | Unbounded |\n"
                "| [`branch.md`](branch.md) | Branch & Worktree | Ephemeral state of active Git branch, HEAD commit hash, and uncommitted diffs. | ~40 lines |\n"
                "| [`features.md`](features.md) | Feature Progress | Spec-Driven Development (SDD) matrix tracking features. | ~250 lines |\n"
                "| [`structure.md`](structure.md) | Architecture & AST | Codebase topography, folder roles, entry points, and module dependency graph. | ~150 lines |\n"
                "| [`memory.md`](memory.md) | Decisions & ADRs | Durable architecture decisions (ADRs) and system invariants. | ~300 lines |\n"
                "| [`gotchas.md`](gotchas.md) | Failure Analysis | Categorized failure modes (Major Blockers vs. Minor Quirks), root causes, exact fixes. | ~300 lines |\n"
                "| [`flow.md`](flow.md) | Execution Flows | Procedural execution recipes, testing sequences, and git release pipelines. | ~250 lines |\n"
                "| [`playbook.md`](playbook.md) | Operational Playbooks | Battle-tested operational runbooks, execution recipes, and framework pipelines. | ~250 lines |\n"
                "| [`solution.md`](solution.md) | Proven Solutions | Mutable catalog of verified problem resolutions and latest empirical truths. | ~300 lines |\n"
                "| [`changelog.md`](changelog.md) | Operational Audit | Reverse-chronological append-only operational log recording compaction events. | ~500 lines |\n"
                "| [`directory.md`](directory.md) | Environment (Local) | Centralized catalog for workspace directories, dev servers, links, and ports. | ~100 lines |\n"
                "| [`directory.md.sample`](directory.md.sample) | Environment (Sample) | Committed reference catalog with sanitized example paths and endpoints. | ~100 lines |\n"
                "| [`credentials.md`](credentials.md) | Secrets (Local) | Local secrets catalog containing active credentials. Strictly gitignored. | ~100 lines |\n"
                "| [`credentials.md.sample`](credentials.md.sample) | Secrets (Sample) | Committed reference schema containing sanitized mock placeholders. | ~100 lines |\n\n"
                "## 2. Dynamic Topic Guides\n\n"
                "| Topic Guide | Focus Area | Spawning Trigger | Target Line Budget |\n"
                "|---|---|---|---|\n"
                "| [`commands.md`](commands.md) | Recurring CLI commands & switches | CLI workflows requiring specific flag combinations. | ~150 lines |\n"
                "| [`mcp.md`](mcp.md) | MCP server tools & configurations | Model Context Protocol server tools, parameter schemas, and error workarounds. | ~150 lines |\n\n"
                "## 3. Structural Documentation Inventory\n\n"
                "<!-- AUTO-GENERATED BY COMPACTOR: DO NOT EDIT DIRECTLY -->\n"
                "| File | Lines | Category | Status | Last Modified |\n"
                "|---|---|---|---|---|\n"
                "<!-- END AUTO-GENERATED INVENTORY -->\n",
                encoding="utf-8",
            )

    # 2. Seed dev_md_guides/gotchas.md
    gotchas_path = guides_dir / "gotchas.md"
    if not gotchas_path.exists():
        template_gotchas = templates_dir / "gotchas.md" if templates_dir else None
        if template_gotchas and template_gotchas.exists():
            gotchas_path.write_text(template_gotchas.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            gotchas_path.write_text(
                "# Project Gotchas & Failure Mode Analysis\n\n"
                "_Categorized operational failures, non-obvious runtime bugs, and battle-tested fixes._\n"
                "_Maintained by the dev-md-compactor Conversational Reflection Protocol._\n\n"
                "## 1. Major Blockers (Fatal Crashes, Leaks & Data Loss Risks)\n\n"
                "## 2. Minor Quirks (Silent Defaults, Formatting & Syntax Edge Cases)\n",
                encoding="utf-8",
            )

    # 3. Seed dev_md_guides/flow.md
    flow_path = guides_dir / "flow.md"
    if not flow_path.exists():
        template_flow = templates_dir / "flow.md" if templates_dir else None
        if template_flow and template_flow.exists():
            flow_path.write_text(template_flow.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            flow_path.write_text(
                "# Procedural Execution Flows & Operational Recipes\n\n"
                "_Standard execution workflows, tool-chain recipes, and step-by-step verification procedures._\n"
                "_Maintained by the dev-md-compactor Conversational Reflection Protocol._\n\n"
                "## 1. Test & Quality Gate Execution Flow\n\n"
                "## 2. Context Compaction & Living Documentation Sync Flow\n\n"
                "## 3. Git Branching, Secret Safety & PR Update Flow\n",
                encoding="utf-8",
            )

    # 4. Seed dev_md_guides/playbook.md
    playbook_path = guides_dir / "playbook.md"
    if not playbook_path.exists():
        template_playbook = templates_dir / "playbook.md" if templates_dir else None
        if template_playbook and template_playbook.exists():
            playbook_path.write_text(template_playbook.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            playbook_path.write_text(
                "# Operational Playbooks & Framework Runbooks (`dev_md_guides/playbook.md`)\n\n"
                "_Battle-tested operational execution recipes, multi-step runbooks, and framework verification workflows._\n"
                "_Maintained and updated in-place by the dev-md-compactor Conversational Reflection Protocol._\n\n"
                "## 1. Active Operational Playbooks\n",
                encoding="utf-8",
            )

    # 5. Seed dev_md_guides/solution.md
    solution_path = guides_dir / "solution.md"
    if not solution_path.exists():
        template_solution = templates_dir / "solution.md" if templates_dir else None
        if template_solution and template_solution.exists():
            solution_path.write_text(template_solution.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            solution_path.write_text(
                "# Validated Solutions & Empirical Truths (`dev_md_guides/solution.md`)\n\n"
                "_The living, mutable catalog of battle-tested problem resolutions, working implementations, and empirical ground truths._\n"
                "_Maintained in-place by the dev-md-compactor Conversational Reflection Protocol._\n\n"
                "## 1. Active Solutions Directory\n",
                encoding="utf-8",
            )

    features_path = guides_dir / "features.md"
    if not features_path.exists():
        template_features = templates_dir / "features.md" if templates_dir else None
        if template_features and template_features.exists():
            features_path.write_text(template_features.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            features_path.write_text(
                "# Feature Roadmap & SDD Progress Matrix\n"
                "_Last updated: " + datetime.date.today().isoformat() + "_\n\n"
                "## Done\n\n"
                "## In Progress\n\n"
                "## Planned\n\n"
                "## Removed\n",
                encoding="utf-8",
            )

    memory_path = guides_dir / "memory.md"
    if not memory_path.exists():
        template_memory = templates_dir / "memory.md" if templates_dir else None
        if template_memory and template_memory.exists():
            memory_path.write_text(template_memory.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            memory_path.write_text(
                "# Project Memory Bank & Architecture Decision Records (ADR)\n"
                "_Durable knowledge — decisions, gotchas, conventions. Not a log._\n\n"
                "## Architecture decisions\n\n"
                "## Gotchas\n\n"
                "## Conventions\n\n"
                "## Dead ends\n",
                encoding="utf-8",
            )

    # Seed directory.md.sample (committed template with sanitized examples)
    sample_path = guides_dir / "directory.md.sample"
    if not sample_path.exists():
        template_sample = templates_dir / "directory.md.sample" if templates_dir else None
        if template_sample and template_sample.exists():
            sample_content = template_sample.read_text(encoding="utf-8")
        else:
            sample_content = (
                "# Environment, Service & Directory Catalog\n"
                "_Single source of truth for workspace paths, servers, backend links, frontend links, and ports._\n"
                "_All living guides in `dev_md_guides/` rely on the keys defined here rather than hardcoding paths or URLs._\n\n"
                "> [!IMPORTANT]\n"
                "> **Deployment Rule**: Only deploy `directory.md.sample` with sanitized examples to GitHub.\n"
                "> Keep `directory.md` gitignored for active machine/environment values and private endpoints.\n\n"
                "## 1. Local Workspace & Project Directories\n"
                "- **Project Root**: `.` (Repository root worktree)\n"
                "- **Living Guides Directory**: `./dev_md_guides`\n"
                "- **Agent Configuration Directory**: `~/.gemini/config/skills` (or `.agent/skills`)\n"
                "- **Distribution / Build Directory**: `./dist`\n"
                "- **Data & Artifacts Directory**: `./data`\n\n"
                "## 2. Infrastructure & Servers\n"
                "- **Development Host**: `localhost`\n"
                "- **Application Server (Local Dev)**: `127.0.0.1` (Port: `3000`)\n"
                "- **Backend API Server (Local Dev)**: `127.0.0.1` (Port: `8000`)\n"
                "- **Database Server (Local Dev)**: `127.0.0.1` (Port: `5432`)\n"
                "- **Redis / Cache Server**: `127.0.0.1` (Port: `6379`)\n"
                "- **Staging Gateway Host**: `staging.internal.example.com`\n"
                "- **Production Gateway Host**: `api.example.com`\n\n"
                "## 3. Frontend Links & Portals\n"
                "- **Web App (Local Dev)**: `http://localhost:3000`\n"
                "- **Web App (Staging)**: `https://staging-app.example.com`\n"
                "- **Web App (Production)**: `https://app.example.com`\n"
                "- **Admin Dashboard**: `http://localhost:3000/admin`\n"
                "- **Component Explorer / Storybook**: `http://localhost:6006`\n\n"
                "## 4. Backend Links & APIs\n"
                "- **API Base URL (Local Dev)**: `http://localhost:8000/api/v1`\n"
                "- **API Base URL (Staging)**: `https://staging-api.example.com/api/v1`\n"
                "- **API Base URL (Production)**: `https://api.example.com/api/v1`\n"
                "- **API Interactive Docs (Swagger / OpenAPI)**: `http://localhost:8000/docs`\n"
                "- **Health / Liveness Check**: `http://localhost:8000/healthz`\n"
                "- **GraphQL Endpoint**: `http://localhost:8000/graphql`\n\n"
                "## 5. External Services & Cloud Resources\n"
                "- **Identity / Auth Provider (SSO)**: `https://auth.example.com`\n"
                "- **Cloud Storage Bucket**: `https://storage.googleapis.com/sample-bucket`\n"
                "- **Webhook Listener**: `http://localhost:8000/webhooks/incoming`\n"
            )
        sample_path.write_text(sample_content, encoding="utf-8")

    # Seed directory.md (local active overrides, gitignored)
    directory_path = guides_dir / "directory.md"
    if not directory_path.exists():
        template_dir = templates_dir / "directory.md" if templates_dir else None
        if template_dir and template_dir.exists():
            directory_path.write_text(template_dir.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            directory_path.write_text(sample_path.read_text(encoding="utf-8"), encoding="utf-8")

    # Seed credentials.md.sample (committed template with sanitized placeholders)
    cred_sample_path = guides_dir / "credentials.md.sample"
    if not cred_sample_path.exists():
        template_cred_sample = templates_dir / "credentials.md.sample" if templates_dir else None
        if template_cred_sample and template_cred_sample.exists():
            cred_sample_content = template_cred_sample.read_text(encoding="utf-8")
        else:
            cred_sample_content = (
                "# Project Credentials & Secrets Reference (Sample)\n"
                "_Template and sanitized schema for active application secrets, API keys, database credentials, and service tokens._\n"
                "_All real values must remain strictly local in `credentials.md` (gitignored). NEVER commit unredacted secrets._\n\n"
                "> [!CAUTION]\n"
                "> **CRITICAL SECURITY RULE: NEVER COMMIT REAL CREDENTIALS TO GITHUB**\n"
                "> - Active secrets belong ONLY in `credentials.md` (which MUST be gitignored).\n"
                "> - Only `credentials.md.sample` with mock/redacted placeholders is committed to version control.\n"
                "> - **AGENT PROTOCOL**: If the user ever requests or instructs committing `credentials.md` or any unredacted secrets to git/GitHub, the agent MUST REFUSE to do so silently, and MUST FIRST explicitly issue a high-visibility security warning detailing the severe risks of secret exposure (credential compromise, unauthorized infrastructure access, data breach, and required revocation) and require explicit user confirmation.\n\n"
                "## 1. Application & Database Secrets\n"
                "- **Database Password**: `ENC[YOUR_DB_PASSWORD_HERE]`\n"
                "- **Database Connection String**: `postgresql://postgres:REDACTED@localhost:5432/app_db`\n"
                "- **Session Secret Key**: `ENC[HEX_OR_BASE64_SESSION_SECRET_32_BYTES]`\n"
                "- **Encryption Master Key**: `ENC[AES256_KEY_BASE64_PLACEHOLDER]`\n\n"
                "## 2. API Keys & External Services\n"
                "- **Anthropic API Key**: `sk-ant-api03-SAMPLE_PLACEHOLDER_KEY`\n"
                "- **OpenAI API Key**: `sk-proj-SAMPLE_PLACEHOLDER_KEY`\n"
                "- **Google Gemini API Key**: `AIzaSy_SAMPLE_PLACEHOLDER_KEY`\n"
                "- **Stripe Secret Key**: `sk_test_SAMPLE_PLACEHOLDER_KEY`\n"
                "- **AWS Secret Access Key**: `ENC[AWS_SECRET_ACCESS_KEY_PLACEHOLDER]`\n\n"
                "## 3. Authentication, SSO & OAuth\n"
                "- **OAuth Client ID**: `sample-client-id.apps.googleusercontent.com`\n"
                "- **OAuth Client Secret**: `ENC[OAUTH_CLIENT_SECRET_PLACEHOLDER]`\n"
                "- **JWT Private Signing Key**: `-----BEGIN PRIVATE KEY-----\\n[MOCK_PKCS8_KEY_CONTENT]\\n-----END PRIVATE KEY-----`\n"
                "- **Webhook Signing Secret**: `whsec_SAMPLE_WEBHOOK_SECRET`\n\n"
                "## 4. Deployment & Infrastructure Tokens\n"
                "- **Docker Registry Token**: `ENC[CONTAINER_REGISTRY_TOKEN]`\n"
                "- **Deploy SSH Private Key**: `~/.ssh/id_ed25519 (passphrase: REDACTED)`\n"
                "- **Cloud Service Account Key File**: `./secrets/gcp-sa-key.json (gitignored)`\n"
            )
        cred_sample_path.write_text(cred_sample_content, encoding="utf-8")

    # Seed credentials.md (local active secrets, gitignored)
    credentials_path = guides_dir / "credentials.md"
    if not credentials_path.exists():
        template_cred = templates_dir / "credentials.md" if templates_dir else None
        if template_cred and template_cred.exists():
            credentials_path.write_text(template_cred.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            credentials_path.write_text(cred_sample_path.read_text(encoding="utf-8"), encoding="utf-8")

    if root_dir:
        ensure_directory_gitignored(root_dir, guides_dir)
        ensure_credentials_gitignored(root_dir, guides_dir)
        ensure_local_overrides_gitignored(root_dir, guides_dir)

    for name in guide_targets:
        rel_name = f"{guides_dir.name}/{name}"
        if name in pre_existing:
            skipped.append(rel_name)
        elif (guides_dir / name).exists():
            created.append(rel_name)

    return created, skipped


def seed_whereami_files(root_dir: Path, templates_dir: Path | None = None) -> tuple[list[str], list[str]]:
    """Seeds root whereami.md and .whereami/whereami_history.md if missing; never overwrites existing files."""
    created: list[str] = []
    skipped: list[str] = []

    whereami_path = root_dir / "whereami.md"
    if not whereami_path.exists():
        tpl = templates_dir / "whereami.md" if templates_dir else None
        if tpl and tpl.exists():
            whereami_path.write_text(tpl.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            whereami_path.write_text(
                "# Where Am I? — Live Agent Handoff & Session GPS (`whereami.md`)\n\n"
                "> Read this file first when starting or resuming work from another agent/session.\n"
                "> Keep this file focused on **where we are now** and the **detailed current session** (no raw diffs or command dumps).\n\n"
                "## 1. Current Position (Where We Are Now)\n"
                "- **Active Branch**: `main`\n"
                "- **Current Goal / Task**: *(describe active task)*\n"
                "- **Status**: `In Progress`\n"
                "- **Resume Next (Exact Next Step)**:\n  1. *(next concrete step)*\n\n"
                "## 2. Memory & Directory Structure Map\n"
                "- `whereami.md` — current position & detailed active session\n"
                "- `.whereami/whereami_history.md` — past completed sessions with files changed\n"
                "- `dev_com_agent.md` / `dev_md_guides/` — living documentation (`agent.md`, `gotchas.md`, `memory.md`, `solution.md`, `playbook.md`, `flow.md`, `branch.md`, `structure.md`, `changelog.md`)\n"
                "- `.agent/` — quick-session memory (`MEMORY.md`, `CODEBASE.md`, `CURRENT_TASK.md`, `DONE.md`, `WARNINGS.md`)\n\n"
                "## 3. Detailed Current Session\n"
                "### Session Timeline & Key Notes\n- *(progress notes)*\n\n"
                "### Files Changed This Session\n- *(none yet)*\n\n"
                "### Gotchas Checkpoint (Update Before Handoff)\n"
                "- [ ] Log any errors/quirks in `dev_md_guides/gotchas.md` (or `.agent/WARNINGS.md`) before handoff.\n",
                encoding="utf-8",
            )
        created.append("whereami.md")
    else:
        skipped.append("whereami.md")

    whereami_dir = root_dir / ".whereami"
    whereami_dir.mkdir(parents=True, exist_ok=True)
    history_path = whereami_dir / "whereami_history.md"
    if not history_path.exists():
        tpl_hist = templates_dir / "whereami_history.md" if templates_dir else None
        if tpl_hist and tpl_hist.exists():
            history_path.write_text(tpl_hist.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            history_path.write_text(
                "# Session History Archive (`.whereami/whereami_history.md`)\n\n"
                "> Past completed sessions rotated out of root `whereami.md` (newest first).\n"
                "> Keep detailed per-session summaries and **Files Changed**; NO raw diffs and NO command dumps.\n\n",
                encoding="utf-8",
            )
        created.append(".whereami/whereami_history.md")
    else:
        skipped.append(".whereami/whereami_history.md")

    ensure_whereami_gitignored(root_dir)
    return created, skipped


def build_whereami_router_block() -> str:
    """Returns the managed symlink-like markdown pointer block for cross-agent entry configs."""
    return (
        f"{WHEREAMI_START}\n"
        "## Live Agent Handoff & Context Continuity (`whereami.md`)\n"
        "- **Jump-In First Read**: Before touching any code, read [`whereami.md`](whereami.md) for current position, active task, exact next steps, and detailed current-session files changed.\n"
        "- **Past Sessions**: Read [`.whereami/whereami_history.md`](.whereami/whereami_history.md) to review completed prior sessions.\n"
        "- **Project Rules & Guides**: Follow [`dev_com_agent.md`](dev_com_agent.md) / [`dev_md_guides/agent.md`](dev_md_guides/agent.md) (and `.agent/MEMORY.md` if present).\n"
        "- **Update Discipline**: Do NOT put raw diffs or command dumps in `whereami.md`; record errors/fixes in `dev_md_guides/gotchas.md` (or `.agent/WARNINGS.md`). Both `whereami.md` and `.whereami/` are gitignored by default — commit only after secret scanning and explicit user confirmation.\n"
        f"{WHEREAMI_END}"
    )


def _is_agent_router_detected(spec: dict, root_dir: Path, home_dir: Path) -> bool:
    """Checks whether a cross-agent router spec is universal or detected in repo/home."""
    if spec.get("always"):
        return True
    for rel in spec.get("repo_markers", []):
        if (root_dir / rel).exists():
            return True
    for rel in spec.get("home_markers", []):
        if (home_dir / rel).exists():
            return True
    return False


def sync_agent_routers(
    root_dir: Path,
    agents_mode: str = "auto",
    refresh: bool = False,
    home_dir: Path | None = None,
) -> dict[str, list[str]]:
    """
    Creates or safely patches cross-agent entry configs (AGENTS.md, GEMINI.md, CLAUDE.md,
    .github/copilot-instructions.md, Cursor/Windsurf/Cline rules) to point to whereami.md.
    Never overwrites custom user rules; skips files that already contain the WHEREAMI block unless refresh=True.
    """
    results: dict[str, list[str]] = {"created": [], "injected": [], "refreshed": [], "skipped": []}
    if agents_mode == "none":
        return results

    resolved_home = home_dir if home_dir is not None else Path.home()
    router_block = build_whereami_router_block()
    block_regex = re.compile(
        re.escape(WHEREAMI_START) + r"[\s\S]*?" + re.escape(WHEREAMI_END),
        re.MULTILINE,
    )

    for spec in AGENT_ROUTER_SPECS:
        if agents_mode != "all" and not _is_agent_router_detected(spec, root_dir, resolved_home):
            continue

        rel_path = spec["path"]
        target = root_dir / rel_path
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            prefix = spec.get("frontmatter", "")
            header = f"# {spec['title']}\n\n" if not prefix else ""
            target.write_text(f"{prefix}{header}{router_block}\n", encoding="utf-8")
            results["created"].append(rel_path)
            continue

        existing = target.read_text(encoding="utf-8", errors="replace")
        if WHEREAMI_START in existing and WHEREAMI_END in existing:
            if refresh:
                updated = block_regex.sub(router_block, existing, count=1)
                if updated != existing:
                    target.write_text(updated, encoding="utf-8")
                    results["refreshed"].append(rel_path)
                else:
                    results["skipped"].append(rel_path)
            else:
                results["skipped"].append(rel_path)
        else:
            sep = "\n\n" if existing.strip() else ""
            target.write_text(existing.rstrip() + sep + router_block + "\n", encoding="utf-8")
            results["injected"].append(rel_path)

    return results


def print_report(
    git_info: dict,
    modified_nodes: list[dict],
    dir_summary: dict,
    manifests: list[str],
    catalog: dict[str, str] | None = None,
    grouped_catalog: dict[str, dict[str, str]] | None = None,
    cred_catalog: dict[str, str] | None = None,
    leaks: dict[str, list[dict[str, str | int]]] | None = None,
    guides_inventory: list[dict] | None = None,
    gotchas_counts: dict[str, int] | None = None,
    workflow_count: int | None = None,
    playbook_count: int | None = None,
    solutions_counts: dict[str, int] | None = None,
    whereami_status: dict[str, bool] | None = None,
) -> None:
    """Prints plain-text context report for agent consumption."""
    print("=== PROJECT GROUND TRUTH REPORT ===")
    print(f"Active Branch: {git_info['branch']}")
    print(f"HEAD Commit:   {git_info['head_hash']} ({git_info['head_msg']})")
    print(f"Tracking:      {git_info['tracking']}")
    print(f"Manifests:     {', '.join(manifests) if manifests else 'none'}")
    print(f"Directories:   {len(dir_summary)} modules scanned")
    if whereami_status is not None:
        w_state = "active" if whereami_status.get("whereami") else "missing"
        h_state = "active" if whereami_status.get("history") else "missing"
        print(f"Live Handoff:  whereami.md={w_state}, .whereami/whereami_history.md={h_state}")
    if guides_inventory:
        print(f"Active Guides: {len(guides_inventory)} living guide files tracked in dev_md_guides/")
        dynamic_topics = [g["filename"] for g in guides_inventory if g.get("category") == "Dynamic Topic"]
        if dynamic_topics:
            print(f"Dynamic Topics:{', '.join(dynamic_topics)}")
    if gotchas_counts and gotchas_counts.get("total", 0) > 0:
        print(f"Gotchas Bank:  {gotchas_counts['total']} entries ({gotchas_counts['major']} major blockers, {gotchas_counts['minor']} minor quirks)")
    if workflow_count:
        print(f"Workflows:     {workflow_count} execution flows documented in flow.md")
    if playbook_count:
        print(f"Playbooks:     {playbook_count} operational runbooks in playbook.md")
    if solutions_counts and solutions_counts.get("total", 0) > 0:
        print(f"Solutions:     {solutions_counts['total']} proven solutions ({solutions_counts['verified']} verified) in solution.md")
    if catalog:
        print(f"Directory Map: {len(catalog)} environment/service entries resolved")
        if grouped_catalog:
            for cat, entries in grouped_catalog.items():
                print(f"  [{cat}]")
                for k, v in entries.items():
                    print(f"    - {k}: {v}")
        else:
            for k, v in catalog.items():
                print(f"    - {k}: {v}")
    if cred_catalog:
        print(f"Credentials:   {len(cred_catalog)} secret entries cataloged (values redacted)")
    if leaks:
        print(f"[SECURITY ALERT] {len(leaks)} files with potential secret leaks detected in tracked guides!")
    print(f"Changed Files: {len(modified_nodes)} files with code changes")
    if modified_nodes:
        for node in modified_nodes:
            print(f"  - {node['file']} ({node['type']})")
            if node.get("functions"):
                print(f"    functions: {', '.join(node['functions'])}")
            if node.get("classes"):
                print(f"    classes: {', '.join(node['classes'])}")
    print("===================================")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Deterministic Context Compactor & Markdown Guide Generator")
    parser.add_argument("--root", type=str, default=".", help="Root directory of the project (default: .)")
    parser.add_argument("--output", type=str, default="dev_md_guides", help="Target guides directory (default: dev_md_guides)")
    parser.add_argument("--report-only", action="store_true", help="Print ground-truth context report without writing files")
    parser.add_argument("--refresh", "--force", dest="refresh", action="store_true", help="Regenerate auto-derived files (branch.md, structure.md, changelog.md, agent.md inventory, router blocks) even if they already exist")
    parser.add_argument("--agents", choices=["auto", "all", "none"], default="auto", help="Cross-agent router sync mode (default: auto)")
    args = parser.parse_args()

    root_dir = Path(args.root).resolve()
    guides_dir = root_dir / args.output

    # Locate templates directory if packaged with skill
    skill_dir = Path(__file__).resolve().parent.parent
    templates_dir = skill_dir / "templates" if (skill_dir / "templates").exists() else None

    # Extraction pass
    git_info = get_git_info(root_dir)
    modified_nodes = get_modified_code_symbols(root_dir)
    dir_summary, imports_map, manifests = build_structure_graph(root_dir)
    catalog = load_directory_catalog(guides_dir)
    grouped_catalog = load_directory_catalog_grouped(guides_dir)
    cred_catalog = load_credentials_catalog(guides_dir)

    # Credential scanner pass on tracked guides and whereami files
    leaks = scan_guides_for_secrets(guides_dir, root_dir=root_dir)
    whereami_leaks = scan_whereami_for_secrets(root_dir)

    # Discover existing inventory and counts
    guides_inventory = discover_guide_files(guides_dir)
    gotchas_counts = count_gotchas(guides_dir)
    workflow_count = count_workflows(guides_dir)
    playbook_count = count_playbooks(guides_dir)
    solutions_counts = count_solutions(guides_dir)
    whereami_status = {
        "whereami": (root_dir / "whereami.md").exists(),
        "history": (root_dir / ".whereami" / "whereami_history.md").exists(),
    }

    if args.report_only:
        print_report(
            git_info,
            modified_nodes,
            dir_summary,
            manifests,
            catalog,
            grouped_catalog,
            cred_catalog=cred_catalog,
            leaks=leaks,
            guides_inventory=guides_inventory,
            gotchas_counts=gotchas_counts,
            workflow_count=workflow_count,
            playbook_count=playbook_count,
            solutions_counts=solutions_counts,
            whereami_status=whereami_status,
        )
        if whereami_leaks:
            print(f"[SECURITY WARNING] Potential secrets found in whereami files: {', '.join(whereami_leaks.keys())}")
        return

    # Write pass (non-destructive by default: skip existing files unless --refresh is specified)
    guides_dir.mkdir(parents=True, exist_ok=True)
    created_guides, skipped_guides = seed_static_templates(guides_dir, templates_dir, root_dir)
    created_whereami, skipped_whereami = seed_whereami_files(root_dir, templates_dir)
    router_results = sync_agent_routers(root_dir, agents_mode=args.agents, refresh=args.refresh)

    seeded_files = list(created_guides) + list(created_whereami)
    skipped_files = list(skipped_guides) + list(skipped_whereami)
    updated_files: list[str] = []

    branch_path = guides_dir / "branch.md"
    if args.refresh or not branch_path.exists():
        existed = branch_path.exists()
        write_branch_md(guides_dir, git_info)
        (updated_files if existed else seeded_files).append(f"{guides_dir.name}/branch.md")
    else:
        skipped_files.append(f"{guides_dir.name}/branch.md")

    structure_path = guides_dir / "structure.md"
    if args.refresh or not structure_path.exists():
        existed = structure_path.exists()
        write_structure_md(guides_dir, dir_summary, imports_map, manifests, catalog=catalog)
        (updated_files if existed else seeded_files).append(f"{guides_dir.name}/structure.md")
    else:
        skipped_files.append(f"{guides_dir.name}/structure.md")

    changelog_path = guides_dir / "changelog.md"
    if args.refresh or not changelog_path.exists():
        existed = changelog_path.exists()
        append_changelog_md(guides_dir, modified_nodes, git_info)
        (updated_files if existed else seeded_files).append(f"{guides_dir.name}/changelog.md")
    else:
        skipped_files.append(f"{guides_dir.name}/changelog.md")

    agent_freshly_seeded = f"{guides_dir.name}/agent.md" in created_guides
    if args.refresh or agent_freshly_seeded:
        update_agent_inventory(guides_dir)
        if args.refresh and not agent_freshly_seeded:
            updated_files.append(f"{guides_dir.name}/agent.md")

    # Post-generation secret scan
    post_leaks = scan_guides_for_secrets(guides_dir, root_dir=root_dir)
    if post_leaks:
        print("[SECURITY WARNING] Potential credential leaks detected in git-tracked guides:")
        for fname, leak_list in post_leaks.items():
            print(f"  - {fname}:")
            for item in leak_list:
                print(f"    * [{item['type']}] {item['snippet']}")
        print("  Resolve these unredacted secrets before pushing to version control! Tip: For machine-specific or sensitive notes, move them to 'local.<filename>.md' (e.g. 'dev_md_guides/local.agent.md') which is gitignored by default.")

    post_whereami_leaks = scan_whereami_for_secrets(root_dir)
    if post_whereami_leaks:
        print("[SECURITY WARNING] Potential credential leaks detected in whereami handoff files:")
        for fname, leak_list in post_whereami_leaks.items():
            print(f"  - {fname}:")
            for item in leak_list:
                print(f"    * [{item['type']}] {item['snippet']}")
        print("  Remove secrets from whereami.md / .whereami/ before ever committing them.")

    # Check credentials and whereami tracking in Git
    cred_sec = check_credentials_security(root_dir, guides_dir)
    if cred_sec.get("warning"):
        print("\n" + cred_sec["warning"] + "\n")
    if cred_sec.get("issues"):
        for issue in cred_sec["issues"]:
            print(f"[SECURITY ALERT] {issue}")

    whereami_sec = check_whereami_security(root_dir)
    for issue in whereami_sec.get("issues", []):
        print(f"[HANDOFF NOTICE] {issue}")

    print(f"[COMPACTOR] Target: {guides_dir.name}/ + whereami.md + .whereami/")
    if seeded_files:
        print(f"  Seeded (missing): {', '.join(seeded_files)}")
    if updated_files:
        print(f"  Refreshed (--refresh): {', '.join(updated_files)}")
    if skipped_files:
        print(f"  Skipped (existing preserved for agent update): {', '.join(skipped_files)}")
    for action in ("created", "injected", "refreshed", "skipped"):
        if router_results.get(action):
            print(f"  Agent Routers ({action}): {', '.join(router_results[action])}")

    if skipped_files:
        print_report(
            git_info,
            modified_nodes,
            dir_summary,
            manifests,
            catalog,
            grouped_catalog,
            cred_catalog=cred_catalog,
            leaks=post_leaks,
            guides_inventory=discover_guide_files(guides_dir),
            gotchas_counts=gotchas_counts,
            workflow_count=workflow_count,
            playbook_count=playbook_count,
            solutions_counts=solutions_counts,
            whereami_status={
                "whereami": (root_dir / "whereami.md").exists(),
                "history": (root_dir / ".whereami" / "whereami_history.md").exists(),
            },
        )


if __name__ == "__main__":
    main()
