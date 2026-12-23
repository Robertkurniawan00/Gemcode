"""
Spec-Driven Development Manager (.specs/ Engine).
Manages structured feature specifications in three phases:
  1. requirements.md (User Stories & Acceptance Criteria)
  2. design.md       (Architecture, Mermaid Diagrams, Data Flows)
  3. tasks.md        (Granular Executable Checklist Items)
"""

import os
import re
from pathlib import Path
from typing import Dict, Any, List, Optional


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fp:
        fp.write(text)
    os.replace(tmp, path)


def _slugify(name: str) -> str:
    raw = (name or "").strip()
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw.lower()).strip("-")
    if slug:
        return slug
    if raw:
        import hashlib
        return f"spec-{hashlib.sha1(raw.encode('utf-8')).hexdigest()[:8]}"
    return "feature"


def parse_tasks_markdown(tasks_md: str) -> List[Dict[str, Any]]:
    """Parses markdown task checklist items (`- [ ] ...` or `- [x] ...`)."""
    items: List[Dict[str, Any]] = []
    for idx, line in enumerate(tasks_md.splitlines()):
        m = re.match(r"^\s*[-*]\s+\[([ xX])\]\s+(.+)$", line)
        if m:
            items.append({
                "line_index": idx,
                "completed": m.group(1).lower() == "x",
                "text": m.group(2).strip(),
            })
    return items


class SpecManager:
    def __init__(self, workspace_root: str = "."):
        self.workspace_root = Path(workspace_root).resolve()

    @property
    def specs_dir(self) -> Path:
        standard = self.workspace_root / ".specs"
        legacy = self.workspace_root / ".kiro" / "specs"
        if standard.exists():
            return standard
        if legacy.exists():
            return legacy
        return standard

    def set_workspace(self, workspace_root: str):
        self.workspace_root = Path(workspace_root).resolve()

    def list_specs(self) -> List[Dict[str, Any]]:
        if not self.specs_dir.exists():
            return []
        specs = []
        for entry in sorted(self.specs_dir.iterdir()):
            if entry.is_dir():
                tasks_file = entry / "tasks.md"
                tasks = parse_tasks_markdown(tasks_file.read_text(encoding="utf-8", errors="replace")) if tasks_file.exists() else []
                done = sum(1 for t in tasks if t["completed"])
                specs.append({
                    "slug": entry.name,
                    "has_requirements": (entry / "requirements.md").exists(),
                    "has_design": (entry / "design.md").exists(),
                    "has_tasks": tasks_file.exists(),
                    "tasks_total": len(tasks),
                    "tasks_done": done,
                })
        return specs

    def get_spec(self, slug: str) -> Dict[str, Any]:
        safe_slug = _slugify(slug)
        spec_path = self.specs_dir / safe_slug
        if not spec_path.exists():
            return {"success": False, "error": f"Spec '{safe_slug}' not found."}

        def _read(fname: str) -> str:
            fp = spec_path / fname
            return fp.read_text(encoding="utf-8", errors="replace") if fp.exists() else ""

        tasks_md = _read("tasks.md")
        return {
            "success": True,
            "slug": safe_slug,
            "requirements": _read("requirements.md"),
            "design": _read("design.md"),
            "tasks": tasks_md,
            "parsed_tasks": parse_tasks_markdown(tasks_md),
        }

    def save_spec_file(self, slug: str, stage: str, content: str) -> Dict[str, Any]:
        if stage not in {"requirements", "design", "tasks"}:
            return {"success": False, "error": "Stage must be requirements, design, or tasks."}
        safe_slug = _slugify(slug)
        spec_path = self.specs_dir / safe_slug
        spec_path.mkdir(parents=True, exist_ok=True)
        fp = spec_path / f"{stage}.md"
        _write_text_atomic(fp, content)
        res: Dict[str, Any] = {
            "success": True,
            "slug": safe_slug,
            "stage": stage,
            "path": str(fp.relative_to(self.workspace_root)).replace("\\", "/"),
        }
        if stage == "tasks":
            res["parsed_tasks"] = parse_tasks_markdown(content)
        return res

    def toggle_task(self, slug: str, line_index: int, completed: Optional[bool] = None) -> Dict[str, Any]:
        safe_slug = _slugify(slug)
        fp = self.specs_dir / safe_slug / "tasks.md"
        if not fp.exists():
            return {"success": False, "error": "tasks.md not found."}
        lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
        if line_index < 0 or line_index >= len(lines):
            return {"success": False, "error": "Task line index out of range."}
        m = re.match(r"^(\s*[-*]\s+\[)([ xX])(\]\s+.+)$", lines[line_index])
        if not m:
            return {"success": False, "error": "Target line is not a checklist item."}
        new_state = (m.group(2).lower() != "x") if completed is None else bool(completed)
        lines[line_index] = f"{m.group(1)}{'x' if new_state else ' '}{m.group(3)}"
        updated = "\n".join(lines) + "\n"
        _write_text_atomic(fp, updated)
        return {
            "success": True,
            "slug": safe_slug,
            "tasks": updated,
            "parsed_tasks": parse_tasks_markdown(updated),
        }

    def get_pending_tasks(self, slug: str) -> List[Dict[str, Any]]:
        """Returns unchecked tasks from `.specs/<slug>/tasks.md` in checklist order."""
        data = self.get_spec(slug)
        if not data.get("success"):
            return []
        return [t for t in data.get("parsed_tasks", []) if not t.get("completed")]

    def build_task_prompt(self, slug: str, task_text: str) -> str:
        """Builds a concise, spec-grounded execution prompt for a single checklist task."""
        spec_data = self.get_spec(slug)
        reqs = spec_data.get("requirements", "")[:1500] if spec_data.get("success") else ""
        design = spec_data.get("design", "")[:1500] if spec_data.get("success") else ""
        return (
            f"Execute Spec Task from `.specs/{slug}/tasks.md`:\n"
            f"**Task:** {task_text}\n\n"
            f"### Context: Requirements\n{reqs}\n\n"
            f"### Context: Technical Design\n{design}\n\n"
            "Implement this specific task thoroughly, verify tests/syntax, and report completion."
        )

    def generate_spec_with_provider(self, title: str, description: str, provider: Any = None, repo_map: str = "") -> Dict[str, Any]:
        """
        Generates requirements.md, design.md, and tasks.md for a new feature spec.
        Falls back to clean structured templates if provider is offline/unconfigured.
        """
        safe_slug = _slugify(title)
        spec_path = self.specs_dir / safe_slug
        spec_path.mkdir(parents=True, exist_ok=True)

        req_md = ""
        design_md = ""
        tasks_md = ""

        if provider is not None:
            prompt = (
                f"Generate a complete Spec-Driven Development package for feature '{title}'.\n"
                f"Description:\n{description}\n\n"
                f"Workspace Codebase Map:\n{repo_map[:1800]}\n\n"
                "Respond STRICTLY with three markdown sections delimited by exact tags:\n"
                "<REQUIREMENTS>\n"
                "(Write requirements.md with User Stories and EARS acceptance criteria: WHEN/IF/THE SYSTEM SHALL...)\n"
                "</REQUIREMENTS>\n"
                "<DESIGN>\n"
                "(Write design.md with architecture, components, file changes, and a mermaid flowchart diagram)\n"
                "</DESIGN>\n"
                "<TASKS>\n"
                "(Write tasks.md with numbered markdown checkboxes `- [ ] 1.1 ...`, `- [ ] 1.2 ...` ordered by implementation step)\n"
                "</TASKS>"
            )
            try:
                res = provider.generate_turn(
                    contents=[{"role": "user", "parts": [{"text": prompt}]}],
                    tools=[],
                    system_instruction=(
                        "You are a Principal Systems Architect creating rigorous Spec-Driven software specifications. "
                        "If the feature title or description is in Indonesian, write requirements, user stories, architecture explanations, and tasks in natural, professional Bahasa Indonesia while preserving technical terms, file paths, and code snippets."
                    )
                )
                raw = res.get("text", "")
                m_req = re.search(r"<REQUIREMENTS>([\s\S]*?)</REQUIREMENTS>", raw)
                m_des = re.search(r"<DESIGN>([\s\S]*?)</DESIGN>", raw)
                m_tsk = re.search(r"<TASKS>([\s\S]*?)</TASKS>", raw)
                if m_req:
                    req_md = m_req.group(1).strip()
                if m_des:
                    design_md = m_des.group(1).strip()
                if m_tsk:
                    tasks_md = m_tsk.group(1).strip()
            except Exception:
                pass

        if not req_md:
            req_md = (
                f"# Requirements: {title}\n\n"
                f"## Overview\n{description}\n\n"
                "## Functional Requirements (EARS Format)\n"
                f"1. **Requirement 1.1**: WHEN the user initiates `{title}`, THE SYSTEM SHALL execute the core workflow reliably.\n"
                "2. **Requirement 1.2**: IF invalid input is supplied, THE SYSTEM SHALL return an actionable validation error without crashing.\n"
                "3. **Requirement 1.3**: THE SYSTEM SHALL verify all changes against automated tests.\n"
            )
        if not design_md:
            design_md = (
                f"# Technical Design: {title}\n\n"
                "## Architecture Flow\n"
                "```mermaid\nflowchart TD\n"
                f"    A[Input / Trigger] --> B[{title} Core Logic]\n"
                "    B --> C[Validation & Persistence]\n"
                "    C --> D[UI / API Response]\n"
                "```\n\n"
                "## Components & File Plan\n"
                "- Core module implementation\n"
                "- API & UI integration\n"
                "- Automated verification tests\n"
            )
        if not tasks_md:
            tasks_md = (
                f"# Implementation Tasks: {title}\n\n"
                f"- [ ] 1.1 Explore workspace files and scaffold core logic for {title}\n"
                "- [ ] 1.2 Implement main functionality and error handling\n"
                "- [ ] 1.3 Wire integration endpoints and UI controls\n"
                "- [ ] 1.4 Write and run verification tests until 100% passing\n"
            )

        _write_text_atomic(spec_path / "requirements.md", req_md + "\n")
        _write_text_atomic(spec_path / "design.md", design_md + "\n")
        _write_text_atomic(spec_path / "tasks.md", tasks_md + "\n")

        return self.get_spec(safe_slug)
