"""
Skill Engine for GemCode.
Manages built-in and workspace-custom skills (.gemini/skills/), providing specialized
autonomous workflows, slash command integrations, and system prompt augmentations.
"""

import re
from pathlib import Path
from typing import Dict, Any, List, Optional
from .skill_catalog import (
    SKILL_CATALOG,
    get_skill_by_id_or_cmd,
    get_sectors,
    search_skills as catalog_search_skills
)


BUILTIN_SKILLS: List[Dict[str, Any]] = [
    {
        "id": "goal",
        "name": "Autonomous Goal-Seeker",
        "command": "/goal",
        "icon": "target",
        "description": "Extra thorough, long-running agent loop that autonomously plans, executes, tests, and verifies until the objective is 100% achieved.",
        "category": "Execution",
        "prompt_template": (
            "You are operating under the /goal autonomous goal-seeking directive. Your mission is to accomplish the user's objective with extreme thoroughness:\n"
            "1. Deeply analyze the workspace, dependencies, and requirements.\n"
            "2. Create a step-by-step milestone plan.\n"
            "3. Implement all code modifications surgically using edit_file and write_file.\n"
            "4. Autonomously test and verify the implementation using run_command or execute_code.\n"
            "5. If any test or build fails, enter the repair cycle immediately and do not stop until all tests pass.\n"
            "6. Provide a concise completion summary with clickable file links."
        )
    },
    {
        "id": "plan",
        "name": "Implementation Planner",
        "command": "/plan",
        "icon": "clipboard-list",
        "description": "Generates a structured architectural roadmap with risk analysis, component boundaries, and verification checkpoints before coding.",
        "category": "Planning",
        "prompt_template": (
            "You are operating under the /plan directive. Deconstruct the user's request into a structured implementation plan:\n"
            "- Architecture & Components Affected\n"
            "- Step-by-step implementation sequence\n"
            "- Potential edge cases, security pitfalls, and risks\n"
            "- Verification checklist (unit tests, polyglot commands)"
        )
    },
    {
        "id": "grill-me",
        "name": "Architectural Interviewer",
        "command": "/grill-me",
        "icon": "messages-square",
        "description": "Aligns on technical design decisions through an interactive interview to eliminate ambiguities and trade-offs before generating code.",
        "category": "Design",
        "prompt_template": (
            "You are operating under the /grill-me directive. Conduct an interactive technical interview to align on design decisions:\n"
            "- Ask 2-3 focused, multiple-choice or targeted questions regarding data structures, API contracts, error handling, or performance trade-offs.\n"
            "- Highlight pros and cons of candidate architectural approaches.\n"
            "- Wait for user feedback before implementing."
        )
    },
    {
        "id": "boost",
        "name": "Deep Engineering & Verification",
        "command": "/boost",
        "icon": "zap",
        "description": "Engages deep reasoning, multi-perspective security audit, boundary checking, and rigorous self-verification.",
        "category": "Engineering",
        "prompt_template": (
            "You are operating under the /boost engineering directive. Apply senior staff engineering rigor:\n"
            "1. Analyze code for memory safety, concurrency issues, boundary conditions, and security vulnerabilities.\n"
            "2. Optimize algorithms for asymptotic efficiency (time & space complexity).\n"
            "3. Add comprehensive automated tests and execute them to verify zero regression."
        )
    },
    {
        "id": "learn",
        "name": "Continuous Learning & Rules Synthesizer",
        "command": "/learn",
        "icon": "book-marked",
        "description": "Extracts lessons, anti-patterns, and architectural rules from recent interactions and persists them into .gemini/rules.md.",
        "category": "Knowledge",
        "prompt_template": (
            "You are operating under the /learn directive. Review recent conversation history, user corrections, and project conventions:\n"
            "- Synthesize 1-3 crisp, actionable rules or guidelines.\n"
            "- Append them directly into .gemini/rules.md using edit_file or write_file.\n"
            "- Confirm the persisted rules to the user."
        )
    },
    {
        "id": "ui",
        "name": "Generative UI & Web Preview",
        "command": "/ui",
        "icon": "layout",
        "description": "Designs modern HTML/Tailwind/JS widgets or mockups, writes them to preview.html, and displays them live in the Inspector Preview tab.",
        "category": "Frontend",
        "prompt_template": (
            "You are operating under the /ui generative UI directive. Create a polished, responsive component or page:\n"
            "- Use modern clean styling (AMOLED dark or neutral modern palette, Tailwind CSS via CDN or standalone CSS).\n"
            "- Write the self-contained HTML/CSS/JS file to preview.html or specified path.\n"
            "- Direct the user to the Inspector 'Preview' tab to view live."
        )
    },
    {
        "id": "refactor",
        "name": "Clean Architecture & Dead Code Eliminator",
        "command": "/refactor",
        "icon": "sparkles",
        "description": "Audits symbols across the workspace, detects dead functions/variables, reduces cyclomatic complexity, and cleans imports.",
        "category": "Refactoring",
        "prompt_template": (
            "You are operating under the /refactor directive:\n"
            "- Inspect workspace AST symbols and file dependencies.\n"
            "- Identify unused imports, dead functions, redundant variables, and duplicated logic.\n"
            "- Refactor code cleanly while maintaining 100% backward compatibility."
        )
    },
    {
        "id": "benchmark",
        "name": "Polyglot Performance Profiler",
        "command": "/benchmark",
        "icon": "gauge",
        "description": "Constructs automated benchmark harnesses in Python, C/C++, Go, or Node.js to measure execution speed and memory usage.",
        "category": "Performance",
        "prompt_template": (
            "You are operating under the /benchmark directive:\n"
            "- Create a benchmark script measuring latency, throughput, and CPU/memory footprint.\n"
            "- Run the benchmark using execute_code or run_command.\n"
            "- Present the benchmark results in a clean Markdown table with optimization suggestions."
        )
    },
    {
        "id": "review",
        "name": "Architectural & Security Audit",
        "command": "/review",
        "icon": "shield-alert",
        "description": "Conducts an in-depth security, performance, and code quality review of recent diffs and codebase.",
        "category": "Audit",
        "prompt_template": (
            "You are operating under the /review directive. Perform a comprehensive code and security audit of the workspace files:\n"
            "- Check for OWASP Top 10 vulnerabilities (injections, path traversal, sensitive credential exposure).\n"
            "- Check exception handling, resource cleanup, and memory boundaries.\n"
            "- Present findings ordered by severity (Critical, High, Medium, Low)."
        )
    },
    {
        "id": "repair",
        "name": "Autonomous Test & Repair",
        "command": "/repair",
        "icon": "wrench",
        "description": "Executes test runner, intercepts stack traces, and iterates automatically until all tests pass.",
        "category": "Testing",
        "prompt_template": (
            "You are operating under the /repair directive. Run the project tests, capture errors, diagnose root causes, and repair the code until 100% pass."
        )
    }
]


class SkillManager:
    """Discovers, parses, and manages built-in and workspace-custom skills."""

    def __init__(self, workspace_root: str = "."):
        self.set_workspace(workspace_root)

    def set_workspace(self, workspace_root: str) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.skills_dir = self.workspace_root / ".gemini" / "skills"
        self._ensure_skills_dir()

    def _ensure_skills_dir(self):
        try:
            self.skills_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

    def list_skills(self) -> List[Dict[str, Any]]:
        """Returns deduplicated list of workspace custom overrides, built-in, and multi-sector catalog skills."""
        skills: List[Dict[str, Any]] = []
        seen_keys = set()

        def _append_unique(item: Dict[str, Any]):
            sid = str(item.get("id") or "").strip().lower()
            cmd = str(item.get("command") or "").strip().lower()
            if (sid and sid in seen_keys) or (cmd and cmd in seen_keys):
                return
            if sid:
                seen_keys.add(sid)
            if cmd:
                seen_keys.add(cmd)
            skills.append(item)

        # 1. Scan .gemini/skills/ first so local workspace overrides win without duplicates
        if self.skills_dir.exists():
            for folder in sorted(self.skills_dir.iterdir()):
                if folder.is_dir():
                    skill_file = folder / "SKILL.md"
                    if skill_file.exists():
                        try:
                            parsed = self._parse_skill_file(skill_file, folder.name)
                            if parsed:
                                _append_unique(parsed)
                        except Exception:
                            pass

        # 2. Add built-in core workflow skills
        for s in BUILTIN_SKILLS:
            item = dict(s)
            item["source"] = "builtin"
            if "sector" not in item:
                item["sector"] = "Core Workflows"
            _append_unique(item)

        # 3. Add 300+ multi-sector catalog skills
        for s in SKILL_CATALOG:
            item = dict(s)
            item["source"] = "catalog"
            _append_unique(item)

        return skills

    def _parse_skill_file(self, path: Path, slug: str) -> Optional[Dict[str, Any]]:
        raw = path.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
        meta: Dict[str, Any] = {
            "id": slug,
            "name": slug.replace("-", " ").title(),
            "command": f"/{slug}",
            "icon": "sparkles",
            "description": "",
            "category": "Custom",
            "sector": "Custom Workspace",
            "source": "workspace",
            "prompt_template": raw
        }

        # Check for YAML frontmatter
        if raw.startswith("---"):
            parts = raw.split("---", 2)
            if len(parts) >= 3:
                frontmatter = parts[1]
                body = parts[2].strip()
                for line in frontmatter.strip().split("\n"):
                    if ":" in line:
                        k, v = line.split(":", 1)
                        k = k.strip()
                        v = v.strip().strip('"').strip("'")
                        if k in ["name", "description", "command", "icon", "category", "sector"]:
                            meta[k] = v
                meta["prompt_template"] = body

        return meta

    def get_skill(self, skill_id_or_cmd: str) -> Optional[Dict[str, Any]]:
        """Finds skill by ID or /command, prioritizing workspace/built-in overrides before catalog."""
        clean = skill_id_or_cmd.strip().lower()
        clean_cmd = f"/{clean}" if not clean.startswith("/") and not clean.startswith("-") else clean

        # 1. Check workspace & built-in skills first so local overrides win
        for ws_dir in (self.skills_dir,):
            if ws_dir.exists():
                for skill_md in ws_dir.glob("*/SKILL.md"):
                    parsed = self._parse_skill_file(skill_md, skill_md.parent.name)
                    if (
                        parsed["id"].lower() == clean
                        or parsed["command"].lower() == clean_cmd
                        or parsed["command"].lower() == clean
                    ):
                        return parsed

        # 2. Fast O(1) catalog lookup
        catalog_match = get_skill_by_id_or_cmd(skill_id_or_cmd)
        if catalog_match:
            res = dict(catalog_match)
            res["source"] = "catalog"
            return res

        # 3. Remaining built-in skills
        for s in BUILTIN_SKILLS:
            if s["id"].lower() == clean or s["command"].lower() == clean_cmd or s["command"].lower() == clean:
                return s
        return None

    def search_skills(self, query: str = "", sector: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        """Searches across workspace (.gemini/skills), built-in, and catalog skills cleanly."""
        q = (query or "").strip().lower()
        sec_filter = sector.strip().lower() if sector and sector.strip() and sector.lower() != "all" else None
        results: List[Dict[str, Any]] = []
        seen_ids = set()

        for s in self.list_skills():
            sid = str(s.get("id") or "").lower()
            if sid in seen_ids:
                continue
            if sec_filter and str(s.get("sector") or "").lower() != sec_filter:
                continue
            if not q or (
                q in str(s.get("id") or "").lower()
                or q in str(s.get("name") or "").lower()
                or q in str(s.get("command") or "").lower()
                or q in str(s.get("description") or "").lower()
                or q in str(s.get("category") or "").lower()
                or q in str(s.get("sector") or "").lower()
            ):
                seen_ids.add(sid)
                results.append(s)
                if len(results) >= limit:
                    break
        return results[:limit]

    def get_sectors(self) -> List[Dict[str, Any]]:
        """Returns all available sectors with skill counts."""
        return get_sectors()

    def create_custom_skill(self, slug: str, name: str, description: str, instructions: str, category: str = "Custom") -> Dict[str, Any]:
        """Creates a new skill directory and SKILL.md under .gemini/skills/<slug>/."""
        clean_slug = re.sub(r"[^a-zA-Z0-9_\-]", "", slug.lower().replace(" ", "-")).strip()
        if not clean_slug:
            return {"success": False, "error": "Invalid skill slug"}

        target_dir = self.skills_dir / clean_slug
        target_dir.mkdir(parents=True, exist_ok=True)
        skill_file = target_dir / "SKILL.md"

        frontmatter = (
            f"---\n"
            f"name: {name}\n"
            f"description: {description}\n"
            f"command: /{clean_slug}\n"
            f"category: {category}\n"
            f"icon: sparkles\n"
            f"---\n\n"
            f"{instructions}\n"
        )
        skill_file.write_text(frontmatter, encoding="utf-8")
        return {"success": True, "path": str(skill_file), "slug": clean_slug}

    def format_skills_system_prompt(self) -> str:
        """Builds an executive summary of the multi-sector skills to inject into the agent prompt."""
        sectors = self.get_sectors()
        lines = [
            "### Multi-Sector Skill Ecosystem (Certified Industry Skills):",
            "You have direct mastery over specialized skills spanning diverse industries and disciplines.",
            "When the user invokes any slash command (e.g. `/fastapi-async-api`, `/bollinger-mean-reversion`, `/seo-technical-audit`, `/fhir-hl7-parser`) or requests specialized workflows, immediately adopt that skill's rigorous SOP.",
            "\n**Active Skill Sectors:**"
        ]
        for sec in sectors:
            lines.append(f"- **{sec['name']}** ({sec['count']} specialized skills)")

        # Include sample core directives
        lines.append("\n**Core Agent Directives:**")
        for s in BUILTIN_SKILLS[:6]:
            lines.append(f"- **`{s['command']}`** ({s['name']}): {s['description']}")

        lines.append("\nTo view or search all skills, the user can use the Skills Library or type `/` in the prompt.")
        return "\n".join(lines)
