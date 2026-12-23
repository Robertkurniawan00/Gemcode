import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu --in-process-gpu")

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.server.app import start_server


class HeadlessBrowserE2ETests(unittest.TestCase):
    def test_qt_webengine_dom_boot_theme_layout_and_modal_a11y(self):
        probe = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "from PyQt6.QtWidgets import QApplication; "
                    "from PyQt6.QtWebEngineWidgets import QWebEngineView; "
                    "from PyQt6.QtCore import QEventLoop, QTimer; "
                    "app = QApplication([]); v = QWebEngineView(); "
                    "lp = QEventLoop(); v.page().loadFinished.connect(lambda ok: lp.quit()); "
                    "QTimer.singleShot(3000, lp.quit); v.setHtml('ok'); lp.exec(); print('OK')"
                ),
            ],
            env=dict(os.environ),
            capture_output=True,
            text=True,
            timeout=10,
        )
        if probe.returncode != 0 or "OK" not in probe.stdout:
            self.skipTest(
                f"QtWebEngine Chromium renderer unavailable in this headless session (rc={probe.returncode})"
            )

        from PyQt6.QtWidgets import QApplication
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        from PyQt6.QtWebEngineCore import QWebEnginePage
        from PyQt6.QtCore import QUrl, QEventLoop, QTimer

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ws:
            srv = start_server(host="127.0.0.1", port=0, workspace_override=ws, require_ide_token=True)
            app = QApplication.instance() or QApplication([])
            console_errors = []

            class CapturePage(QWebEnginePage):
                def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
                    if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
                        console_errors.append(f"{sourceID}:{lineNumber} {message}")

            view = QWebEngineView()
            page = CapturePage(view)
            view.setPage(page)

            try:
                loaded = {"ok": False}
                loop = QEventLoop()

                def on_load(ok: bool):
                    loaded["ok"] = bool(ok)
                    loop.quit()

                page.loadFinished.connect(on_load)
                QTimer.singleShot(10000, loop.quit)
                view.setUrl(QUrl(f"http://127.0.0.1:{srv.port}/"))
                loop.exec()
                self.assertTrue(loaded["ok"], "WebEngine failed to load GemCode UI")

                def run_js(expr: str, wait_ms: int = 2500):
                    box = {}
                    ev = QEventLoop()
                    page.runJavaScript(expr, lambda val: (box.__setitem__("val", val), ev.quit()))
                    QTimer.singleShot(wait_ms, ev.quit)
                    ev.exec()
                    return box.get("val")

                deadline = time.monotonic() + 5.0
                ready_state = None
                while time.monotonic() < deadline:
                    ready_state = run_js(
                        "(() => ({ hasChat: !!document.getElementById('chat-input'), "
                        "hasOfflineKit: !!window.__GemCodeOfflineToolkit, "
                        "tokenMeta: (document.querySelector('meta[name=\"gemcode-ide-token\"]') || {}).content || '', "
                        "runtimePort: (window.appState && appState.runtime && appState.runtime.port) || 0 }))()"
                    )
                    if isinstance(ready_state, dict) and ready_state.get("runtimePort") == srv.port:
                        break
                    time.sleep(0.1)

                self.assertIsInstance(ready_state, dict)
                self.assertTrue(ready_state.get("hasChat"))
                self.assertTrue(ready_state.get("hasOfflineKit"))
                self.assertEqual(ready_state.get("tokenMeta"), srv.ide_token)
                self.assertEqual(ready_state.get("runtimePort"), srv.port)

                layout_check = run_js(
                    "(() => {"
                    "  applyAppearancePreferences({ theme: 'light' });"
                    "  const isLight = document.documentElement.classList.contains('light-theme');"
                    "  applyAppearancePreferences({ theme: 'dark' });"
                    "  const isDark = document.documentElement.classList.contains('dark');"
                    "  applyLayoutPreset('focus');"
                    "  const sideHidden = document.getElementById('side-panel').classList.contains('hidden');"
                    "  const presetSaved = localStorage.getItem('gemcode_layout_preset');"
                    "  resetWindowLayout();"
                    "  const sideShownAgain = !document.getElementById('side-panel').classList.contains('hidden');"
                    "  return { isLight, isDark, sideHidden, presetSaved, sideShownAgain };"
                    "})()"
                )
                self.assertEqual(layout_check, {
                    "isLight": True,
                    "isDark": True,
                    "sideHidden": True,
                    "presetSaved": "focus",
                    "sideShownAgain": True,
                })

                modal_check = run_js(
                    "(() => {"
                    "  const m = document.getElementById('modal-settings');"
                    "  if (!m) return { skipped: true };"
                    "  openSettingsModal('general');"
                    "  const opened = !m.classList.contains('hidden');"
                    "  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));"
                    "  const closed = m.classList.contains('hidden');"
                    "  return { opened, closed };"
                    "})()"
                )
                self.assertEqual(modal_check, {"opened": True, "closed": True})
                self.assertEqual(console_errors, [], f"Unexpected browser console errors: {console_errors}")
            finally:
                view.deleteLater()
                srv.shutdown()

    def test_live_server_ui_bundle_and_offline_toolkit_execution(self):
        if not shutil.which("node"):
            self.skipTest("node runtime unavailable")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ws:
            srv = start_server(host="127.0.0.1", port=0, workspace_override=ws, require_ide_token=True)
            try:
                conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=3)
                conn.request("GET", "/vendor/offline-addons.js")
                r_off = conn.getresponse()
                offline_src = r_off.read().decode("utf-8")
                self.assertEqual(r_off.status, 200)

                conn2 = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=3)
                conn2.request("GET", "/")
                r_idx = conn2.getresponse()
                idx_src = r_idx.read().decode("utf-8")
                self.assertEqual(r_idx.status, 200)
                self.assertIn(srv.ide_token, idx_src)

                node_probe = (
                    "const vm = require('vm');"
                    "const makeEl = () => ({ dataset: {}, innerHTML: '', textContent: '', classList: { _s: new Set(), add(c){this._s.add(c)}, remove(c){this._s.delete(c)}, contains(c){return this._s.has(c)}, toggle(c,f){ if(f===undefined){ if(this._s.has(c)) this._s.delete(c); else this._s.add(c);} else if(f) this._s.add(c); else this._s.delete(c);} }, style: {}, appendChild(){}, querySelector(){return null;}, addEventListener(){} });"
                    "const win = { window: null, document: { querySelector: () => null, head: { appendChild(){} }, createElement: makeEl }, localStorage: { _m: {}, getItem(k){return this._m[k]||null}, setItem(k,v){this._m[k]=String(v)}, removeItem(k){delete this._m[k]} }, Headers: class {}, fetch: () => Promise.resolve({}) };"
                    "win.window = win;"
                    "vm.runInNewContext(process.argv[1], win);"
                    "const kit = win.__GemCodeOfflineToolkit;"
                    "const svg = kit.renderMermaidSvg('flowchart TD\\nA[Start] --> B[Done]');"
                    "const math = kit.renderMathToHtml('\\\\alpha + \\\\frac{1}{2}', false);"
                    "const codeEl = makeEl(); codeEl.textContent = 'const x = 42;'; kit.highlightElement(codeEl);"
                    "console.log(JSON.stringify({ hasSvg: svg.includes('<svg'), hasAlpha: math.includes('α'), highlighted: codeEl.innerHTML.includes('gc-tok-kw') }));"
                )
                res = subprocess.run(
                    ["node", "-e", node_probe, offline_src],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                parsed = json.loads(res.stdout.strip())
                self.assertEqual(parsed, {"hasSvg": True, "hasAlpha": True, "highlighted": True})
            finally:
                srv.shutdown()


if __name__ == "__main__":
    unittest.main()
