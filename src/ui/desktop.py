"""
Desktop Application Launcher for GemCode AI Coding Agent.
Uses PyQt6 and PyQt6-WebEngine to render a native desktop window for the
autonomous GemCode IDE.
"""

import sys
import time
import webbrowser


def _resolve_desktop_theme() -> str:
    """Resolve UI theme preference ('dark' or 'light') from saved config."""
    try:
        from ..config import load_config
        cfg = load_config()
        raw = str(cfg.get("theme") or "dark").strip().lower()
        return "light" if raw == "light" else "dark"
    except Exception:
        return "dark"


def run_desktop_app(server_url: str = "http://127.0.0.1:8765"):
    theme = _resolve_desktop_theme()
    bg_hex = "#f6f7f9" if theme == "light" else "#0c0d10"
    is_dark = theme != "light"

    try:
        from PyQt6.QtWidgets import QApplication, QMainWindow
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        from PyQt6.QtWebEngineCore import QWebEnginePage
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QColor, QDesktopServices, QIcon
        from pathlib import Path

        app = QApplication.instance() or QApplication(sys.argv)
        app.setApplicationName("GemCode")

        window = QMainWindow()
        window.setWindowTitle("GemCode IDE")
        window.resize(1440, 920)
        window.setStyleSheet(f"QMainWindow {{ background-color: {bg_hex}; }}")

        root_dir = Path(__file__).resolve().parent.parent.parent
        for icon_rel in ("src/ui/static/favicon.ico", "src/ui/static/favicon.png", "src/ui/static/icon.png"):
            icon_path = root_dir / icon_rel
            if icon_path.is_file():
                icon = QIcon(str(icon_path))
                if not icon.isNull():
                    window.setWindowIcon(icon)
                    app.setWindowIcon(icon)
                break

        # Windows 10/11 Immersive Dark/Light Mode for Native Title Bar
        if sys.platform == "win32":
            try:
                import ctypes
                DWMWA_USE_IMMERSIVE_DARK_MODE = 20
                hwnd = int(window.winId())
                val = ctypes.c_int(1 if is_dark else 0)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(val), ctypes.sizeof(val)
                )
            except Exception:
                pass

        popup_pages = set()

        class PopupWebPage(QWebEnginePage):
            """Transient page capturing target=_blank popups cleanly and opening http/https externally."""

            def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool):
                scheme = url.scheme().lower() if url.isValid() else ""
                if scheme == "about":
                    return True
                if url.isValid() and scheme in ("http", "https"):
                    QDesktopServices.openUrl(url)
                popup_pages.discard(self)
                self.deleteLater()
                return False

        class GemCodeWebPage(QWebEnginePage):
            def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
                super().javaScriptConsoleMessage(level, message, lineNumber, sourceID)

            def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool):
                if url.isValid():
                    scheme = url.scheme().lower()
                    host = (url.host() or "").lower()
                    if is_main_frame:
                        if scheme not in ("http", "https") or host not in ("127.0.0.1", "localhost", "::1"):
                            if scheme in ("http", "https"):
                                QDesktopServices.openUrl(url)
                            return False
                    else:
                        if scheme in ("http", "https"):
                            return super().acceptNavigationRequest(url, nav_type, is_main_frame)
                        if scheme not in ("about", "blob", "data"):
                            return False
                return super().acceptNavigationRequest(url, nav_type, is_main_frame)

            def createWindow(self, _window_type):
                popup = PopupWebPage(self)
                popup_pages.add(popup)
                popup.destroyed.connect(lambda *_args, p=popup: popup_pages.discard(p))
                return popup

        # Central Agent WebEngine View hosting the Autonomous Agent Console
        agent_webview = QWebEngineView()
        agent_webview.setStyleSheet(f"background-color: {bg_hex};")
        page = GemCodeWebPage(agent_webview)
        # Prevent Chromium's default white canvas flash before first paint
        page.setBackgroundColor(QColor(bg_hex))
        agent_webview.setPage(page)
        agent_webview.setUrl(QUrl(server_url))

        window.setCentralWidget(agent_webview)
        window.show()
        return int(app.exec())

    except ImportError as e:
        print(f"[Notice] PyQt6 WebEngine not available or running in headless mode: {e}")
        print(f"[Notice] Opening default web browser at {server_url} (press Ctrl+C to quit)...")
        webbrowser.open(server_url)
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass
