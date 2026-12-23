"""
Workspace Management & Native Folder Dialog Helper.
Provides native OS folder selection, workspace switching, and project scaffolding.
"""

import html
import json
import os
import re
import sys
import subprocess
from pathlib import Path
from typing import Optional, List


def open_native_folder_dialog(initial_dir: str = "", title: str = "Open workspace") -> Optional[str]:
    """
    Opens the native Windows IFileDialog / Common Folder Picker dialog in a separate process.
    Forces topmost window activation and cleanly extracts selected path.
    """
    init_path = ""
    if initial_dir:
        try:
            cand = Path(initial_dir).resolve()
            if cand.exists():
                init_path = str(cand)
            elif cand.parent.exists():
                init_path = str(cand.parent)
        except Exception:
            pass

    # Pass dialog parameters via environment variables to avoid code/command injection
    picker_env = os.environ.copy()
    picker_env["GEMCODE_PICKER_TITLE"] = str(title or "Open workspace")
    picker_env["GEMCODE_PICKER_INIT"] = str(init_path or "")

    # Subprocess one-liner using PyQt6 with topmost hint
    py_code = '''
import os
import sys
from PyQt6.QtWidgets import QApplication, QFileDialog, QWidget
from PyQt6.QtCore import Qt

app = QApplication(sys.argv)
w = QWidget()
w.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint)
w.showMinimized()
w.activateWindow()
w.raise_()
folder = QFileDialog.getExistingDirectory(
    w,
    os.environ.get("GEMCODE_PICKER_TITLE", "Open workspace"),
    os.environ.get("GEMCODE_PICKER_INIT", "")
)
if folder:
    print(folder)
'''
    pyqt_ran_ok = False
    try:
        proc = subprocess.run(
            [sys.executable, "-c", py_code],
            env=picker_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=120
        )
        if proc.returncode == 0:
            pyqt_ran_ok = True
        lines = [l.strip() for l in proc.stdout.splitlines() if l.strip()]
        for l in reversed(lines):
            if Path(l).is_dir():
                return str(Path(l).resolve())
    except Exception as e:
        print(f"[WorkspacePicker] Error launching PyQt folder dialog: {e}")

    # Do not open a duplicate PowerShell dialog if PyQt6 succeeded and the user clicked Cancel
    if pyqt_ran_ok:
        return None

    # Fallback to PowerShell FolderBrowserDialog on Windows if PyQt6 is unavailable or crashed
    if os.name == "nt":
        ps_code = '''
[System.Reflection.Assembly]::LoadWithPartialName("System.Windows.Forms") | Out-Null
$f = New-Object System.Windows.Forms.FolderBrowserDialog
$f.Description = $env:GEMCODE_PICKER_TITLE
$f.ShowNewFolderButton = $true
if ($env:GEMCODE_PICKER_INIT) { $f.SelectedPath = $env:GEMCODE_PICKER_INIT }
$topForm = New-Object System.Windows.Forms.Form
$topForm.TopMost = $true
if ($f.ShowDialog($topForm) -eq [System.Windows.Forms.DialogResult]::OK) {
    Write-Output $f.SelectedPath
}
'''
        try:
            ps_proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-STA", "-Command", ps_code],
                env=picker_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=120
            )
            lines = [l.strip() for l in ps_proc.stdout.splitlines() if l.strip()]
            for l in reversed(lines):
                if Path(l).is_dir():
                    return str(Path(l).resolve())
        except Exception as pe:
            print(f"[WorkspacePicker] PowerShell folder browser fallback error: {pe}")

    return None


def scaffold_project(target_dir: Path, project_name: str, template: str = "empty") -> List[str]:
    """
    Scaffolds starter files for a newly created project.
    Returns list of created relative file paths.
    """
    clean_display = " ".join(str(project_name or "project").splitlines()).strip() or "project"
    slug_kebab = re.sub(r"[^a-z0-9\-]+", "-", clean_display.lower()).strip("-") or "gemcode-app"
    slug_snake = re.sub(r"[^a-z0-9_]+", "_", clean_display.lower()).strip("_") or "gemcode_app"
    safe_str_lit = json.dumps(clean_display)[1:-1]
    safe_html = html.escape(clean_display)
    tpl = str(template or "empty").strip().lower()

    target_dir.mkdir(parents=True, exist_ok=True)
    created_files = []

    # Common .gitignore
    gitignore_content = """# General
__pycache__/
*.pyc
*.pyo
node_modules/
dist/
build/
.env
.DS_Store
Thumbs.db
*.log
"""
    (target_dir / ".gitignore").write_text(gitignore_content, encoding="utf-8")
    created_files.append(".gitignore")

    # Common README.md
    readme_content = f"""# {clean_display}

Created with GemCode IDE.

## Overview
This project was scaffolded using the GemCode Agentic IDE.

## Getting Started
Edit files or ask the GemCode Coding Assistant to help build features.
"""
    (target_dir / "README.md").write_text(readme_content, encoding="utf-8")
    created_files.append("README.md")

    if tpl == "python":
        main_py = f'''"""
{safe_str_lit} - Main Entrypoint
"""

def main():
    print("Hello from {safe_str_lit}!")

if __name__ == "__main__":
    main()
'''
        (target_dir / "main.py").write_text(main_py, encoding="utf-8")
        created_files.append("main.py")

        reqs = "# Add your project dependencies here\nrequests>=2.31.0\n"
        (target_dir / "requirements.txt").write_text(reqs, encoding="utf-8")
        created_files.append("requirements.txt")

    elif tpl == "web":
        html_content = f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{safe_html}</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <div class="container">
    <h1>Welcome to {safe_html}</h1>
    <p>Built with GemCode IDE.</p>
    <button id="btn-click">Click Me</button>
  </div>
  <script src="app.js"></script>
</body>
</html>
'''
        (target_dir / "index.html").write_text(html_content, encoding="utf-8")
        created_files.append("index.html")

        css_content = """body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  background-color: #0d1117;
  color: #c9d1d9;
  display: flex;
  justify-content: center;
  align-items: center;
  height: 100vh;
}

.container {
  text-align: center;
  padding: 2rem;
  background: #161b22;
  border: 1px solid #30363d;
  border-radius: 8px;
}

button {
  padding: 8px 16px;
  background: #238636;
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
}
button:hover {
  background: #2ea043;
}
"""
        (target_dir / "style.css").write_text(css_content, encoding="utf-8")
        created_files.append("style.css")

        js_content = """document.getElementById("btn-click")?.addEventListener("click", () => {
  alert("Hello from " + document.title + "!");
});
"""
        (target_dir / "app.js").write_text(js_content, encoding="utf-8")
        created_files.append("app.js")

    elif tpl in ["typescript", "ts"]:
        pkg_obj = {
            "name": slug_kebab,
            "version": "1.0.0",
            "description": "Scaffolded with GemCode IDE",
            "main": "dist/index.js",
            "scripts": {
                "build": "tsc",
                "start": "node dist/index.js",
                "dev": "tsx src/index.ts",
            },
            "dependencies": {},
            "devDependencies": {
                "typescript": "^5.3.0",
            },
        }
        (target_dir / "package.json").write_text(json.dumps(pkg_obj, indent=2) + "\n", encoding="utf-8")
        created_files.append("package.json")

        tsconfig = '''{
  "compilerOptions": {
    "target": "ES2022",
    "module": "NodeNext",
    "moduleResolution": "NodeNext",
    "outDir": "./dist",
    "rootDir": "./src",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "forceConsistentCasingInFileNames": true
  },
  "include": ["src/**/*"]
}
'''
        (target_dir / "tsconfig.json").write_text(tsconfig, encoding="utf-8")
        created_files.append("tsconfig.json")

        src_dir = target_dir / "src"
        src_dir.mkdir(exist_ok=True)
        index_ts = f'''// {clean_display} - Main Entrypoint
console.log("Hello from {safe_str_lit} (TypeScript)!");
'''
        (src_dir / "index.ts").write_text(index_ts, encoding="utf-8")
        created_files.append("src/index.ts")

    elif tpl in ["go", "golang"]:
        go_mod = f'''module {slug_kebab}

go 1.22
'''
        (target_dir / "go.mod").write_text(go_mod, encoding="utf-8")
        created_files.append("go.mod")

        main_go = f'''package main

import "fmt"

func main() {{
\tfmt.Println("Hello from {safe_str_lit} (Go)!")
}}
'''
        (target_dir / "main.go").write_text(main_go, encoding="utf-8")
        created_files.append("main.go")

    elif tpl in ["rust", "cargo"]:
        cargo_toml = f'''[package]
name = "{slug_snake}"
version = "0.1.0"
edition = "2021"

[dependencies]
'''
        (target_dir / "Cargo.toml").write_text(cargo_toml, encoding="utf-8")
        created_files.append("Cargo.toml")

        src_dir = target_dir / "src"
        src_dir.mkdir(exist_ok=True)
        main_rs = f'''fn main() {{
    println!("Hello from {safe_str_lit} (Rust)!");
}}
'''
        (src_dir / "main.rs").write_text(main_rs, encoding="utf-8")
        created_files.append("src/main.rs")

    elif tpl in ["java"]:
        pom_xml = f'''<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.app</groupId>
    <artifactId>{html.escape(slug_kebab)}</artifactId>
    <version>1.0-SNAPSHOT</version>
    <properties>
        <maven.compiler.source>17</maven.compiler.source>
        <maven.compiler.target>17</maven.compiler.target>
    </properties>
</project>
'''
        (target_dir / "pom.xml").write_text(pom_xml, encoding="utf-8")
        created_files.append("pom.xml")

        java_dir = target_dir / "src" / "main" / "java" / "com" / "app"
        java_dir.mkdir(parents=True, exist_ok=True)
        main_java = f'''package com.app;

public class Main {{
    public static void main(String[] args) {{
        System.out.println("Hello from {safe_str_lit} (Java)!");
    }}
}}
'''
        (java_dir / "Main.java").write_text(main_java, encoding="utf-8")
        created_files.append("src/main/java/com/app/Main.java")

    elif tpl in ["c", "cpp"]:
        main_c = f'''#include <stdio.h>

int main(int argc, char *argv[]) {{
    printf("Hello from {safe_str_lit}!\\\\n");
    return 0;
}}
'''
        (target_dir / "main.c").write_text(main_c, encoding="utf-8")
        created_files.append("main.c")

    return created_files
