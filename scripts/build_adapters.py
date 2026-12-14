#!/usr/bin/env python3
"""Generates the per-agent adapters from the neutral sources.

Sources (edited by hand):   skills/, roles/, standards/, scripts/, VERSION
Output (never edited):      adapters/claude/agentic/   Claude Code plugin
                            adapters/codex/            files installed into a project for Codex

Usage:
    build_adapters.py            regenerate adapters/
    build_adapters.py --check    fail if adapters/ is not what the sources generate
"""

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = "agentic"
TOKEN_RE = re.compile(r"\{\{([A-Z_]+)(?::([a-z0-9-]+))?\}\}")
ROLE_TOOLS = {"read-only", "read-only+browser"}
ROLE_MODELS = {"strong": "opus", "standard": "sonnet"}
# Scripts shipped with the adapters (build and check tooling stays in this repository).
SHIPPED_SCRIPTS = [
    "ci.sh", "ci-review.sh", "review-inputs.sh", "deliver.sh", "coderabbit.sh",
    "lock.sh", "quiet.sh", "guard.sh", "trace.sh", "run-agent.sh", "gh-app-token.sh",
]
PLAYWRIGHT_MCP = "@playwright/mcp@0.0.86"


class BuildError(Exception):
    pass


def parse(path: Path):
    """Splits a Markdown file into (frontmatter dict, body). Values are single-line strings."""
    text = path.read_text()
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not match:
        raise BuildError(f"{path}: missing frontmatter")
    meta = {}
    for line in match.group(1).splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise BuildError(f"{path}: bad frontmatter line {line!r}")
        meta[key.strip()] = value.strip()
    return meta, match.group(2)


def render(text: str, tokens: dict, where: str) -> str:
    def sub(match):
        name, arg = match.group(1), match.group(2)
        if name == "INVOKE":
            if not arg or not (ROOT / "skills" / arg / "SKILL.md").exists():
                raise BuildError(f"{where}: {{{{INVOKE:{arg}}}}} names no skill")
            return tokens["INVOKE"](arg)
        if name not in tokens or arg:
            raise BuildError(f"{where}: unknown token {match.group(0)}")
        return tokens[name]

    return TOKEN_RE.sub(sub, text)


def write_references(name: str, target: Path, invoke):
    """Files of skills/<name>/references/, read only when the skill says so. Agents substitute path
    variables in SKILL.md, not in the files it points to: INVOKE is the only token allowed there."""
    for md in sorted((ROOT / "skills" / name / "references").glob("*.md")):
        (target / "references").mkdir(exist_ok=True)
        text = render(md.read_text(), {"INVOKE": invoke}, f"skills/{name}/references/{md.name}")
        (target / "references" / md.name).write_text(text)


def frontmatter(meta: dict) -> str:
    return "---\n" + "".join(f"{k}: {v}\n" for k, v in meta.items()) + "---\n"


def load_sources():
    skills, roles = [], []
    for skill_md in sorted((ROOT / "skills").glob("*/SKILL.md")):
        meta, body = parse(skill_md)
        name = skill_md.parent.name
        if meta.get("name") != name or not meta.get("description"):
            raise BuildError(f"{skill_md}: name must be {name!r} and description must be set")
        skills.append((name, meta, body))
    for role_md in sorted((ROOT / "roles").glob("*.md")):
        meta, body = parse(role_md)
        if meta.get("name") != role_md.stem or not meta.get("description"):
            raise BuildError(f"{role_md}: name must be {role_md.stem!r} and description must be set")
        if meta.get("tools") not in ROLE_TOOLS or meta.get("model") not in ROLE_MODELS:
            raise BuildError(f"{role_md}: tools must be one of {ROLE_TOOLS}, model one of {set(ROLE_MODELS)}")
        roles.append((role_md.stem, meta, body))
    version = (ROOT / "VERSION").read_text().strip()
    return skills, roles, version


def copy_shared(dest: Path, version: str):
    shutil.copytree(ROOT / "standards", dest / "standards")
    (dest / "scripts").mkdir(parents=True)
    for script in SHIPPED_SCRIPTS:
        shutil.copy2(ROOT / "scripts" / script, dest / "scripts" / script)


def build_claude(out: Path, skills, roles, version):
    plugin = out / "claude" / PLUGIN
    tokens = {
        "STANDARDS_DIR": "${CLAUDE_PLUGIN_ROOT}/standards",
        "SCRIPTS_DIR": "${CLAUDE_PLUGIN_ROOT}/scripts",
        "SKILL_DIR": "${CLAUDE_SKILL_DIR}",
        "AGENT": "claude",
        "INVOKE": lambda s: f"`/{PLUGIN}:{s}`",
    }
    (plugin / ".claude-plugin").mkdir(parents=True)
    manifest = {
        "name": PLUGIN,
        "version": version,
        "description": "Agentic engineering standards: autonomous spec, implement, review, CI and CodeRabbit loops, with guardrails, budgets and traces.",
        "author": {"name": "mreda7"},
        "repository": "https://github.com/mreda7/agentic-engineering-standards",
        "license": "UNLICENSED",
    }
    (plugin / ".claude-plugin" / "plugin.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for name, meta, body in skills:
        target = plugin / "skills" / name
        target.mkdir(parents=True)
        (target / "SKILL.md").write_text(frontmatter(meta) + render(body, tokens, f"skills/{name}"))
        write_references(name, target, tokens["INVOKE"])
    (plugin / "agents").mkdir()
    for name, meta, body in roles:
        agent_meta = {"name": name, "description": meta["description"]}
        if meta["tools"] == "read-only":
            agent_meta["tools"] = "Read, Grep, Glob"
        else:
            # Plugin subagents cannot declare MCP servers: the plugin's .mcp.json provides the
            # browser, and write tools are denied instead of allow-listing MCP tool names.
            agent_meta["disallowedTools"] = "Write, Edit, MultiEdit, NotebookEdit, Bash"
        agent_meta["model"] = ROLE_MODELS[meta["model"]]
        (plugin / "agents" / f"{name}.md").write_text(
            frontmatter(agent_meta) + render(body, tokens, f"roles/{name}")
        )
    (plugin / "hooks").mkdir()
    hooks = {
        "description": "Agentic guardrails (standards/guardrails.md)",
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "Bash|Read|Edit|MultiEdit|Write",
                    "hooks": [
                        {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/scripts/guard.sh", "args": []}
                    ],
                }
            ]
        },
    }
    (plugin / "hooks" / "hooks.json").write_text(json.dumps(hooks, indent=2) + "\n")
    mcp = {
        "mcpServers": {
            "linear": {"type": "http", "url": "https://mcp.linear.app/mcp"},
            "playwright": {
                "type": "stdio",
                "command": "npx",
                "args": ["-y", PLAYWRIGHT_MCP, "--headless", "--isolated"],
            },
        }
    }
    (plugin / ".mcp.json").write_text(json.dumps(mcp, indent=2) + "\n")
    (plugin / "README.md").write_text(
        "# agentic\n\nClaude Code plugin generated from "
        "[agentic-engineering-standards](https://github.com/mreda7/agentic-engineering-standards): "
        "skills `spec`, `implement`, `implement-story`, `review`, `ci`, `ci-review`, `coderabbit`, `discovery` and `plan-prd`, "
        "read-only reviewer subagents, a guard hook that blocks force pushes, merges into the default "
        "branch and secret reads, and the scripts for budgets and run traces. Do not edit this folder: "
        "change the sources in the repository and regenerate it. Setup and usage: the repository's README.\n"
    )
    copy_shared(plugin, version)


def toml_string(value: str) -> str:
    return json.dumps(value)  # a JSON string is a valid TOML basic string


def build_codex(out: Path, skills, roles, version):
    base = out / "codex"
    agents_dir = base / ".agents"
    for name, meta, body in skills:
        tokens = {
            "STANDARDS_DIR": ".agents/standards",
            "SCRIPTS_DIR": ".agents/scripts",
            "SKILL_DIR": f".agents/skills/{name}",
            "AGENT": "codex",
            "INVOKE": lambda s: f"`${s}`",
        }
        target = agents_dir / "skills" / name
        target.mkdir(parents=True)
        # Codex documents only name and description in SKILL.md frontmatter.
        codex_meta = {"name": meta["name"], "description": meta["description"]}
        (target / "SKILL.md").write_text(frontmatter(codex_meta) + render(body, tokens, f"skills/{name}"))
        write_references(name, target, tokens["INVOKE"])
    copy_shared(agents_dir, version)
    (agents_dir / "VERSION").write_text(version + "\n")
    role_tokens = {
        "STANDARDS_DIR": ".agents/standards",
        "SCRIPTS_DIR": ".agents/scripts",
        "SKILL_DIR": ".agents/skills",
        "AGENT": "codex",
        "INVOKE": lambda s: f"`${s}`",
    }
    (base / ".codex" / "agents").mkdir(parents=True)
    for name, meta, body in roles:
        instructions = render(body, role_tokens, f"roles/{name}").strip()
        if meta["tools"] != "read-only":
            instructions += "\n\nUse the browser MCP server if the session provides one; never edit files."
        toml = (
            f"name = {toml_string(name)}\n"
            f"description = {toml_string(meta['description'])}\n"
            f"developer_instructions = {toml_string(instructions)}\n"
        )
        (base / ".codex" / "agents" / f"{name}.toml").write_text(toml)
    hooks = {
        "hooks": {
            "PreToolUse": [
                {"hooks": [{"type": "command", "command": ".agents/scripts/guard.sh"}]}
            ]
        }
    }
    (base / ".codex" / "hooks.json").write_text(json.dumps(hooks, indent=2) + "\n")
    (base / ".codex" / "rules").mkdir()
    forbidden = [
        (["git", "push", "--force"], "Force push rewrites published history."),
        (["git", "push", "-f"], "Force push rewrites published history."),
        (["git", "push", "--force-with-lease"], "Force push rewrites published history."),
        (["git", "push", "--mirror"], "Mirror push can delete remote branches."),
        (["git", "filter-branch"], "Rewriting history is forbidden."),
        (["gh", "repo", "delete"], "Deleting a repository is a human action."),
    ]
    rules = "# Generated from scripts/build_adapters.py (standards/guardrails.md).\n"
    for pattern, why in forbidden:
        rules += (
            f"prefix_rule(pattern = {json.dumps(pattern)}, decision = \"forbidden\", "
            f"justification = {json.dumps(why)})\n"
        )
    (base / ".codex" / "rules" / "agentic.rules").write_text(rules)


def build(out: Path):
    skills, roles, version = load_sources()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    build_claude(out, skills, roles, version)
    build_codex(out, skills, roles, version)
    leftovers = [str(p) for p in out.rglob("*.md") if TOKEN_RE.search(p.read_text())]
    if leftovers:
        raise BuildError(f"unresolved tokens in {leftovers}")


def tree(path: Path) -> dict:
    return {
        str(p.relative_to(path)): (p.read_bytes(), p.stat().st_mode & 0o111)
        for p in sorted(path.rglob("*"))
        if p.is_file()
    }


def main():
    try:
        if "--check" in sys.argv[1:]:
            with tempfile.TemporaryDirectory() as tmp:
                fresh = Path(tmp) / "adapters"
                build(fresh)
                current = ROOT / "adapters"
                if not current.exists() or tree(fresh) != tree(current):
                    print("adapters/ is out of date: run scripts/build_adapters.py and commit the result")
                    return 1
            print("adapters/ is up to date")
            return 0
        build(ROOT / "adapters")
        print("adapters/ regenerated")
        return 0
    except BuildError as error:
        print(f"build_adapters: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
