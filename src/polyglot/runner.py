"""
Polyglot Multi-Language Execution & Compilation Engine.
Supports compiling and executing code in Python, JavaScript/Node.js, C, C++, Java, and Shell.
"""

import os
import re
import subprocess
import tempfile
import shutil
from pathlib import Path
from typing import Dict, Any, List, Optional


class PolyglotRunner:
    @staticmethod
    def _detect_node_major() -> int:
        node_bin = shutil.which("node")
        if not node_bin:
            return 0
        try:
            res = subprocess.run([node_bin, "-v"], capture_output=True, text=True, timeout=2)
            if res.returncode == 0:
                m = re.search(r"v(\d+)", (res.stdout or "").strip())
                if m:
                    return int(m.group(1))
        except Exception:
            pass
        return 0

    @staticmethod
    def _detect_dotnet_tfm(dotnet_bin: str = "dotnet") -> str:
        try:
            res = subprocess.run([dotnet_bin, "--list-sdks"], capture_output=True, text=True, timeout=3)
            versions = [int(m.group(1)) for m in re.finditer(r"(?m)^(\d+)\.", res.stdout or "")]
            if versions:
                return f"net{max(versions)}.0"
        except Exception:
            pass
        return "net8.0"

    @classmethod
    def _find_csharp_compiler(cls) -> Optional[str]:
        """Discovers C# compiler via dotnet CLI, csc in PATH, or standard Windows .NET framework installations."""
        csc = shutil.which("csc")
        if csc:
            return csc
        dotnet = shutil.which("dotnet")
        if dotnet:
            return dotnet
        if os.name == "nt":
            standard_paths = [
                r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
                r"C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe",
                r"C:\Program Files\dotnet\dotnet.exe",
            ]
            for p in standard_paths:
                if os.path.exists(p):
                    return p
        return None

    @classmethod
    def _find_rust_compiler(cls) -> Optional[str]:
        """Discovers Rust compiler via PATH or user cargo toolchain."""
        rustc = shutil.which("rustc")
        if rustc:
            return rustc
        if os.name == "nt":
            user_cargo = os.path.expanduser(r"~/.cargo/bin/rustc.exe")
            if os.path.exists(user_cargo):
                return user_cargo
        return None

    @classmethod
    def _find_java_compiler(cls) -> Optional[str]:
        """Discovers Java compiler via PATH, JAVA_HOME, or standard JDK installations."""
        javac = shutil.which("javac")
        if javac:
            return javac
        java_home = os.environ.get("JAVA_HOME")
        if java_home:
            cand = Path(java_home) / "bin" / ("javac.exe" if os.name == "nt" else "javac")
            if cand.exists():
                return str(cand)
        if os.name == "nt":
            candidates = [
                r"C:\Program Files\Microsoft\jdk-17.0.21.21-hotspot\bin\javac.exe",
                r"C:\Program Files\Java\jdk-17\bin\javac.exe",
                r"C:\Program Files\Java\jdk-21\bin\javac.exe",
                r"C:\Program Files\Eclipse Adoptium\jdk-17\bin\javac.exe",
            ]
            for c in candidates:
                if os.path.exists(c):
                    return c
        return None

    @classmethod
    def _find_java_runtime(cls) -> Optional[str]:
        """Discovers Java runtime via PATH, JAVA_HOME, or standard JRE/JDK installations."""
        java = shutil.which("java")
        if java:
            return java
        java_home = os.environ.get("JAVA_HOME")
        if java_home:
            cand = Path(java_home) / "bin" / ("java.exe" if os.name == "nt" else "java")
            if cand.exists():
                return str(cand)
        if os.name == "nt":
            candidates = [
                r"C:\Program Files\Microsoft\jdk-17.0.21.21-hotspot\bin\java.exe",
                r"C:\Program Files\Java\jdk-17\bin\java.exe",
                r"C:\Program Files\Java\jdk-21\bin\java.exe",
            ]
            for c in candidates:
                if os.path.exists(c):
                    return c
        return None

    @classmethod
    def get_supported_languages(cls) -> Dict[str, Dict[str, Any]]:
        csharp_compiler = cls._find_csharp_compiler()
        rust_compiler = cls._find_rust_compiler()
        java_compiler = cls._find_java_compiler()
        java_runtime = cls._find_java_runtime()

        return {
            "python": {
                "name": "Python 3",
                "extension": ".py",
                "available": bool(shutil.which("python")),
                "type": "interpreted",
            },
            "javascript": {
                "name": "Node.js (JavaScript)",
                "extension": ".js",
                "available": bool(shutil.which("node")),
                "type": "interpreted",
            },
            "typescript": {
                "name": "TypeScript (Node / tsx / tsc)",
                "extension": ".ts",
                "available": bool(shutil.which("tsx") or cls._detect_node_major() >= 22 or shutil.which("tsc")),
                "type": "interpreted",
            },
            "c": {
                "name": "C (GCC)",
                "extension": ".c",
                "available": bool(shutil.which("gcc")),
                "type": "compiled",
            },
            "cpp": {
                "name": "C++ (G++)",
                "extension": ".cpp",
                "available": bool(shutil.which("g++")),
                "type": "compiled",
            },
            "csharp": {
                "name": "C# (.NET / Roslyn CSC)",
                "extension": ".cs",
                "available": bool(csharp_compiler),
                "compiler_path": csharp_compiler,
                "type": "compiled",
            },
            "rust": {
                "name": "Rust (rustc / cargo)",
                "extension": ".rs",
                "available": bool(rust_compiler),
                "compiler_path": rust_compiler,
                "type": "compiled",
            },
            "go": {
                "name": "Go (Golang)",
                "extension": ".go",
                "available": bool(shutil.which("go")),
                "type": "compiled",
            },
            "java": {
                "name": "Java (JDK)",
                "extension": ".java",
                "available": bool(java_compiler and java_runtime),
                "compiler_path": java_compiler,
                "type": "compiled",
            },
            "php": {
                "name": "PHP",
                "extension": ".php",
                "available": bool(shutil.which("php")),
                "type": "interpreted",
            },
            "ruby": {
                "name": "Ruby",
                "extension": ".rb",
                "available": bool(shutil.which("ruby")),
                "type": "interpreted",
            },
            "lua": {
                "name": "Lua",
                "extension": ".lua",
                "available": bool(shutil.which("lua") or shutil.which("luajit")),
                "type": "interpreted",
            },
            "powershell": {
                "name": "PowerShell",
                "extension": ".ps1",
                "available": bool(shutil.which("powershell") or shutil.which("pwsh")),
                "type": "script",
            },
            "batch": {
                "name": "Windows Batch / CMD",
                "extension": ".bat",
                "available": os.name == "nt" or bool(shutil.which("cmd")),
                "type": "script",
            },
            "bash": {
                "name": "Bash",
                "extension": ".sh",
                "available": bool(shutil.which("bash")),
                "type": "script",
            },
            "kotlin": {
                "name": "Kotlin",
                "extension": ".kt",
                "available": bool(shutil.which("kotlinc") and cls._find_java_runtime()),
                "type": "compiled",
            },
            "swift": {
                "name": "Swift",
                "extension": ".swift",
                "available": bool(shutil.which("swift")),
                "type": "compiled",
            },
            "dart": {
                "name": "Dart",
                "extension": ".dart",
                "available": bool(shutil.which("dart")),
                "type": "interpreted",
            },
            "r": {
                "name": "R",
                "extension": ".r",
                "available": bool(shutil.which("Rscript") or shutil.which("r")),
                "type": "interpreted",
            }
        }

    @classmethod
    def execute_code(cls, language: str, code: str, workspace_root: str = ".", timeout_seconds: int = 30) -> Dict[str, Any]:
        if not isinstance(language, str) or not language.strip():
            return {"success": False, "error": "Language must be a non-empty string."}
        if not isinstance(code, str):
            code = str(code or "")
        lang = language.lower().strip()
        supported = cls.get_supported_languages()

        # Alias resolution
        if lang in ["js", "node"]:
            lang = "javascript"
        elif lang in ["ts"]:
            lang = "typescript"
        elif lang in ["c++", "cc", "cxx"]:
            lang = "cpp"
        elif lang in ["py"]:
            lang = "python"
        elif lang in ["rs"]:
            lang = "rust"
        elif lang in ["golang"]:
            lang = "go"
        elif lang in ["cs", "c#", "dotnet"]:
            lang = "csharp"
        elif lang in ["rb"]:
            lang = "ruby"
        elif lang in ["pwsh", "ps"]:
            lang = "powershell"
        elif lang in ["bat", "cmd"]:
            lang = "batch"
        elif lang in ["sh"]:
            lang = "bash"
        elif lang in ["kt"]:
            lang = "kotlin"
        elif lang in ["rscript"]:
            lang = "r"

        if lang not in supported:
            return {"success": False, "error": f"Unsupported language '{language}'. Supported: {list(supported.keys())}"}

        if not supported[lang]["available"]:
            return {"success": False, "error": f"Runtime compiler/interpreter for '{lang}' is not installed or not in PATH."}

        # Temp directory for compilation and running
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)

            try:
                # 1. PYTHON
                if lang == "python":
                    script_file = tmp_path / "script.py"
                    script_file.write_text(code, encoding="utf-8")
                    return cls._run_process(["python", str(script_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 2. JAVASCRIPT / NODE.JS
                elif lang == "javascript":
                    script_file = tmp_path / "script.js"
                    script_file.write_text(code, encoding="utf-8")
                    return cls._run_process(["node", str(script_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 3. TYPESCRIPT (Node >=22.6 native strip-types, tsx, or tsc)
                elif lang == "typescript":
                    script_file = tmp_path / "script.ts"
                    script_file.write_text(code, encoding="utf-8")
                    node_major = cls._detect_node_major()
                    tsx_bin = shutil.which("tsx")
                    if node_major >= 23:
                        return cls._run_process(["node", str(script_file)], cwd=workspace_root, timeout=timeout_seconds)
                    if node_major == 22:
                        return cls._run_process(["node", "--experimental-strip-types", str(script_file)], cwd=workspace_root, timeout=timeout_seconds)
                    if tsx_bin:
                        return cls._run_process([tsx_bin, str(script_file)], cwd=workspace_root, timeout=timeout_seconds)
                    tsc_bin = shutil.which("tsc")
                    if tsc_bin and shutil.which("node"):
                        js_out = tmp_path / "script.js"
                        comp_res = cls._run_process([tsc_bin, str(script_file), "--outFile", str(js_out)], cwd=tmp_dir, timeout=15)
                        if not comp_res["success"]:
                            return {"success": False, "error": f"TypeScript Compilation Error:\n{comp_res['output']}"}
                        return cls._run_process(["node", str(js_out)], cwd=workspace_root, timeout=timeout_seconds)
                    return {"success": False, "error": "TypeScript execution requires Node.js >=22.6, tsx, or tsc."}

                # 4. C (GCC)
                elif lang == "c":
                    source_file = tmp_path / "main.c"
                    binary_file = tmp_path / ("main.exe" if os.name == "nt" else "main")
                    source_file.write_text(code, encoding="utf-8")

                    # Compile step
                    compile_res = cls._run_process(["gcc", "-O2", str(source_file), "-o", str(binary_file)], cwd=tmp_dir, timeout=15)
                    if not compile_res["success"]:
                        return {"success": False, "error": f"C Compilation Error:\n{compile_res['output']}"}

                    # Execute binary
                    return cls._run_process([str(binary_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 5. C++ (G++)
                elif lang == "cpp":
                    source_file = tmp_path / "main.cpp"
                    binary_file = tmp_path / ("main.exe" if os.name == "nt" else "main")
                    source_file.write_text(code, encoding="utf-8")

                    # Compile step
                    compile_res = cls._run_process(["g++", "-O2", "-std=c++17", str(source_file), "-o", str(binary_file)], cwd=tmp_dir, timeout=15)
                    if not compile_res["success"]:
                        return {"success": False, "error": f"C++ Compilation Error:\n{compile_res['output']}"}

                    # Execute binary
                    return cls._run_process([str(binary_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 6. RUST (rustc)
                elif lang == "rust":
                    rustc_bin = cls._find_rust_compiler() or "rustc"
                    source_file = tmp_path / "main.rs"
                    binary_file = tmp_path / ("main.exe" if os.name == "nt" else "main")
                    
                    rust_code = code
                    if "fn main" not in rust_code:
                        rust_code = f"fn main() {{\n{code}\n}}"
                    source_file.write_text(rust_code, encoding="utf-8")

                    # Compile step
                    compile_res = cls._run_process([rustc_bin, "-O", str(source_file), "-o", str(binary_file)], cwd=tmp_dir, timeout=25)
                    if not compile_res["success"]:
                        return {"success": False, "error": f"Rust Compilation Error:\n{compile_res['output']}"}

                    # Execute binary
                    return cls._run_process([str(binary_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 7. GO (Golang - handles single-line and multi-line import (...) blocks)
                elif lang == "go":
                    source_file = tmp_path / "main.go"
                    if "package " not in code:
                        import_chunks: List[str] = []
                        body_lines: List[str] = []
                        in_imp_block = False
                        for ln in code.splitlines():
                            st = ln.strip()
                            if in_imp_block:
                                import_chunks.append(ln)
                                if st == ")":
                                    in_imp_block = False
                            elif st.startswith("import ("):
                                import_chunks.append(ln)
                                if not st.endswith(")"):
                                    in_imp_block = True
                            elif st.startswith("import "):
                                import_chunks.append(ln)
                            else:
                                body_lines.append(ln)
                        imp_block = ("\n".join(import_chunks) + "\n\n") if import_chunks else ('import "fmt"\n\n' if "fmt." in code else "")
                        code = f"package main\n\n{imp_block}func main() {{\n" + "\n".join(body_lines) + "\n}\n"
                    source_file.write_text(code, encoding="utf-8")
                    return cls._run_process(["go", "run", str(source_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 8. JAVA
                elif lang == "java":
                    javac_bin = cls._find_java_compiler() or "javac"
                    java_bin = cls._find_java_runtime() or "java"

                    class_name = "Main"
                    match = re.search(r"public\s+class\s+([A-Za-z0-9_]+)", code)
                    if match:
                        class_name = match.group(1)
                    else:
                        if "class " not in code:
                            imp_lines = [ln for ln in code.splitlines() if ln.strip().startswith("import ")]
                            body_lines = [ln for ln in code.splitlines() if not ln.strip().startswith("import ")]
                            imp_hdr = ("\n".join(imp_lines) + "\n\n") if imp_lines else ""
                            code = f"{imp_hdr}public class Main {{\n    public static void main(String[] args) {{\n" + "\n".join(body_lines) + "\n    }\n}"
                            class_name = "Main"
                        else:
                            cls_m = re.search(r"\bclass\s+([A-Za-z0-9_]+)", code)
                            if cls_m:
                                class_name = cls_m.group(1)

                    source_file = tmp_path / f"{class_name}.java"
                    source_file.write_text(code, encoding="utf-8")

                    compile_res = cls._run_process([javac_bin, str(source_file)], cwd=tmp_dir, timeout=15)
                    if not compile_res["success"]:
                        return {"success": False, "error": f"Java Compilation Error:\n{compile_res['output']}"}

                    return cls._run_process([java_bin, "-cp", tmp_dir, class_name], cwd=workspace_root, timeout=timeout_seconds)

                # 9. C# (.NET / Roslyn CSC)
                elif lang == "csharp":
                    csc_bin = cls._find_csharp_compiler()
                    if not csc_bin:
                        return {"success": False, "error": "C# compiler (.NET SDK or csc.exe) is not found on this system."}

                    source_file = tmp_path / "Program.cs"
                    binary_file = tmp_path / ("Program.exe" if os.name == "nt" else "Program")

                    # Intelligent snippet wrapper preserving top-level `using` directives
                    csharp_code = code
                    if "class " not in csharp_code and "namespace " not in csharp_code:
                        using_lines = [ln for ln in code.splitlines() if ln.strip().startswith("using ") and ln.strip().endswith(";")]
                        body_lines = [ln for ln in code.splitlines() if not (ln.strip().startswith("using ") and ln.strip().endswith(";"))]
                        base_usings = "using System;\nusing System.Collections.Generic;\nusing System.Linq;\n"
                        extra_usings = "\n".join(u for u in using_lines if u.strip() not in ("using System;", "using System.Collections.Generic;", "using System.Linq;"))
                        if extra_usings:
                            base_usings += extra_usings + "\n"
                        csharp_code = f"{base_usings}\nclass Program {{\n    static void Main(string[] args) {{\n" + "\n".join(body_lines) + "\n    }\n}"

                    source_file.write_text(csharp_code, encoding="utf-8")

                    if "dotnet" in Path(csc_bin).name.lower():
                        tfm = cls._detect_dotnet_tfm(csc_bin)
                        proj_file = tmp_path / "Program.csproj"
                        proj_file.write_text(f"""<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>{tfm}</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
  </PropertyGroup>
</Project>""", encoding="utf-8")
                        return cls._run_process([csc_bin, "run", "--project", str(tmp_path)], cwd=workspace_root, timeout=timeout_seconds)
                    else:
                        compile_res = cls._run_process([csc_bin, f"/out:{binary_file}", "/nologo", "/optimize", str(source_file)], cwd=tmp_dir, timeout=15)
                        if not compile_res["success"]:
                            return {"success": False, "error": f"C# Compilation Error:\n{compile_res['output']}"}
                        return cls._run_process([str(binary_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 10. PHP
                elif lang == "php":
                    script_file = tmp_path / "script.php"
                    if not code.strip().startswith("<?php"):
                        code = "<?php\n" + code
                    script_file.write_text(code, encoding="utf-8")
                    return cls._run_process(["php", str(script_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 11. RUBY
                elif lang == "ruby":
                    script_file = tmp_path / "script.rb"
                    script_file.write_text(code, encoding="utf-8")
                    return cls._run_process(["ruby", str(script_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 12. LUA
                elif lang == "lua":
                    script_file = tmp_path / "script.lua"
                    script_file.write_text(code, encoding="utf-8")
                    lua_bin = shutil.which("lua") or shutil.which("luajit") or "lua"
                    return cls._run_process([lua_bin, str(script_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 13. POWERSHELL
                elif lang == "powershell":
                    script_file = tmp_path / "script.ps1"
                    script_file.write_text(code, encoding="utf-8")
                    ps_bin = shutil.which("pwsh") or shutil.which("powershell") or "powershell"
                    return cls._run_process([ps_bin, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 14. BATCH / CMD
                elif lang == "batch":
                    script_file = tmp_path / "script.bat"
                    script_file.write_text(f"@echo off\n{code}", encoding="utf-8")
                    return cls._run_process(["cmd.exe", "/c", str(script_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 15. BASH
                elif lang == "bash":
                    script_file = tmp_path / "script.sh"
                    script_file.write_text(code, encoding="utf-8")
                    return cls._run_process(["bash", str(script_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 16. KOTLIN
                elif lang == "kotlin":
                    source_file = tmp_path / "main.kt"
                    jar_file = tmp_path / "main.jar"
                    source_file.write_text(code, encoding="utf-8")
                    kotlinc_bin = shutil.which("kotlinc") or "kotlinc"
                    compile_res = cls._run_process([kotlinc_bin, str(source_file), "-include-runtime", "-d", str(jar_file)], cwd=tmp_dir, timeout=25)
                    if not compile_res["success"]:
                        return {"success": False, "error": f"Kotlin Compilation Error:\n{compile_res['output']}"}
                    java_bin = cls._find_java_runtime() or "java"
                    return cls._run_process([java_bin, "-jar", str(jar_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 17. SWIFT
                elif lang == "swift":
                    source_file = tmp_path / "main.swift"
                    source_file.write_text(code, encoding="utf-8")
                    swift_bin = shutil.which("swift") or "swift"
                    return cls._run_process([swift_bin, str(source_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 18. DART
                elif lang == "dart":
                    source_file = tmp_path / "main.dart"
                    source_file.write_text(code, encoding="utf-8")
                    dart_bin = shutil.which("dart") or "dart"
                    return cls._run_process([dart_bin, "run", str(source_file)], cwd=workspace_root, timeout=timeout_seconds)

                # 19. R
                elif lang == "r":
                    source_file = tmp_path / "main.r"
                    source_file.write_text(code, encoding="utf-8")
                    r_bin = shutil.which("Rscript") or shutil.which("r") or "Rscript"
                    return cls._run_process([r_bin, str(source_file)], cwd=workspace_root, timeout=timeout_seconds)

            except Exception as e:
                return {"success": False, "error": f"Execution error: {str(e)}"}

    @staticmethod
    def _run_process(cmd_list, cwd: str, timeout: int) -> Dict[str, Any]:
        safe_cwd = cwd if (cwd and os.path.isdir(cwd)) else str(Path.home())
        try:
            proc = subprocess.run(
                cmd_list,
                cwd=safe_cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout
            )
            return {
                "success": proc.returncode == 0,
                "exit_code": proc.returncode,
                "output": proc.stdout or "(No output)"
            }
        except subprocess.TimeoutExpired as tex:
            partial = tex.stdout if isinstance(tex.stdout, str) else ""
            return {
                "success": False,
                "exit_code": -1,
                "output": partial,
                "error": f"Process timed out after {timeout} seconds.",
            }
        except Exception as exc:
            return {"success": False, "exit_code": -1, "error": str(exc)}
