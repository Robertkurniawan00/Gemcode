import { app, BrowserWindow, ipcMain, shell } from "electron";
import * as crypto from "crypto";
import * as os from "os";
import * as path from "path";
import * as fs from "fs";
import * as http from "http";
import { spawn, ChildProcess } from "child_process";

let mainWindow: BrowserWindow | null = null;
let pythonProcess: ChildProcess | null = null;
const SERVER_PORT = 8765;
const SERVER_URL = `http://127.0.0.1:${SERVER_PORT}`;
let activeServerUrl = SERVER_URL;
const spawnedIdeToken = crypto.randomBytes(24).toString("hex");
let managedByElectron = false;

function readSavedTheme(): "dark" | "light" {
  try {
    const cfgPath = path.join(os.homedir(), ".gemcode_ide", "settings.json");
    if (fs.existsSync(cfgPath)) {
      const parsed = JSON.parse(fs.readFileSync(cfgPath, "utf-8"));
      if (parsed && String(parsed.theme || "").toLowerCase() === "light") {
        return "light";
      }
    }
  } catch {
    // ignore malformed or unreadable config
  }
  return "dark";
}

function checkServerReady(url: string, retries: number = 30, interval: number = 500): Promise<boolean> {
  return new Promise((resolve) => {
    let attempts = 0;
    const check = () => {
      attempts++;
      const req = http.get(`${url}/healthz`, (res) => {
        res.resume();
        if (res.statusCode === 200) {
          resolve(true);
        } else if (attempts < retries) {
          setTimeout(check, interval);
        } else {
          resolve(false);
        }
      });
      req.on("error", () => {
        if (attempts < retries) {
          setTimeout(check, interval);
        } else {
          resolve(false);
        }
      });
      req.setTimeout(1000, () => {
        req.destroy();
        if (attempts < retries) {
          setTimeout(check, interval);
        } else {
          resolve(false);
        }
      });
    };
    check();
  });
}

function startPythonBackend(): Promise<boolean> {
  return new Promise((resolve) => {
    const rootDir = path.resolve(__dirname, "../../");
    const pythonExe = process.platform === "win32" ? "python" : "python3";
    let settled = false;
    let fallbackTimer: NodeJS.Timeout | null = null;
    const finish = (ok: boolean) => {
      if (settled) return;
      settled = true;
      if (fallbackTimer) clearTimeout(fallbackTimer);
      resolve(ok);
    };

    try {
      managedByElectron = true;
      pythonProcess = spawn(pythonExe, ["-u", "main.py", "--headless", "--port", String(SERVER_PORT)], {
        cwd: rootDir,
        env: {
          ...process.env,
          PYTHONUNBUFFERED: "1",
          GEMCODE_IDE_TOKEN: spawnedIdeToken
        },
        stdio: ["ignore", "pipe", "pipe"],
        detached: false
      });

      pythonProcess.stdout?.on("data", (data) => {
        const out = data.toString();
        const urlMatch = out.match(/URL\s*:\s*(https?:\/\/[^\s]+)/i);
        if (urlMatch && urlMatch[1]) {
          activeServerUrl = urlMatch[1].trim();
        }
        if (out.includes("GemCode IDE is running") || out.includes("Server running on")) {
          finish(true);
        }
      });

      pythonProcess.stderr?.on("data", (data) => {
        console.error(`[Python Backend Error] ${data.toString()}`);
      });

      pythonProcess.on("error", (err) => {
        console.warn(`[Python Spawn] Could not start python backend: ${err.message}`);
        finish(false);
      });

      pythonProcess.on("exit", (code) => {
        if (code !== 0) {
          finish(false);
        }
      });

      fallbackTimer = setTimeout(() => {
        const stillRunning = Boolean(pythonProcess && pythonProcess.exitCode === null && !pythonProcess.killed);
        finish(stillRunning);
      }, 6000);
    } catch (e) {
      console.warn(`[Python Spawn Error] ${e}`);
      finish(false);
    }
  });
}

function stopPythonBackend(): void {
  const proc = pythonProcess;
  if (!proc) return;
  pythonProcess = null;

  if (managedByElectron) {
    try {
      const parsed = new URL(`${activeServerUrl}/api/shutdown`);
      const req = http.request(
        {
          hostname: parsed.hostname,
          port: parsed.port || 8765,
          path: parsed.pathname,
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "Content-Length": 2,
            "X-Ide-Token": spawnedIdeToken
          },
          timeout: 1200
        },
        (res) => res.resume()
      );
      req.on("error", () => {
        // Fallback to process signal below
      });
      req.write("{}");
      req.end();
    } catch {
      // ignore graceful shutdown request error
    }
  }

  if (!proc.killed && proc.exitCode === null) {
    const pid = proc.pid;
    setTimeout(() => {
      if (proc.exitCode === null && !proc.killed) {
        try {
          proc.kill();
        } catch {
          // ignore
        }
        if (process.platform === "win32" && pid) {
          try {
            const killer = spawn("taskkill", ["/pid", String(pid), "/t", "/f"], { stdio: "ignore", detached: true });
            killer.unref();
          } catch {
            // ignore
          }
        }
      }
    }, 500);
  }
}

async function createWindow() {
  const isMac = process.platform === "darwin";
  const savedTheme = readSavedTheme();
  const isLight = savedTheme === "light";
  const bgColor = isLight ? "#ece9e1" : "#13151a";
  const iconCandidate = path.join(__dirname, "../../src/ui/static/favicon.ico");
  const windowOptions: Electron.BrowserWindowConstructorOptions = {
    width: 1440,
    height: 900,
    minWidth: 1050,
    minHeight: 650,
    backgroundColor: bgColor,
    darkTheme: !isLight,
    title: "GemCode IDE",
    frame: isMac,
    titleBarStyle: isMac ? "hiddenInset" : "hidden",
    trafficLightPosition: { x: 14, y: 12 },
    vibrancy: "under-window",
    backgroundMaterial: "acrylic",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true
    }
  };
  if (fs.existsSync(iconCandidate)) {
    windowOptions.icon = iconCandidate;
  }

  mainWindow = new BrowserWindow(windowOptions);

  // Remove default menu bar for clean IDE aesthetic
  mainWindow.setMenuBarVisibility(false);

  // Restrict external popups and unexpected navigation out of loopback origin
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (typeof url === "string") {
      try {
        const parsed = new URL(url);
        if (parsed.protocol === "http:" || parsed.protocol === "https:") {
          shell.openExternal(parsed.toString());
        }
      } catch {
        // ignore invalid popup URL
      }
    }
    return { action: "deny" };
  });
  mainWindow.webContents.on("will-navigate", (event, targetUrl) => {
    try {
      const parsed = new URL(targetUrl);
      const isHttp = parsed.protocol === "http:" || parsed.protocol === "https:";
      const isLoopback = ["127.0.0.1", "localhost", "::1"].includes(parsed.hostname);
      if (!isHttp || !isLoopback) {
        event.preventDefault();
        if (isHttp) {
          shell.openExternal(parsed.toString());
        }
      }
    } catch {
      event.preventDefault();
    }
  });

  // Check if server is already running, otherwise spawn it
  let isReady = await checkServerReady(activeServerUrl, 3, 300);
  if (!isReady) {
    console.log("[Electron] Spawning Python agent backend...");
    const spawned = await startPythonBackend();
    if (spawned) {
      isReady = await checkServerReady(activeServerUrl, 20, 500);
    }
  }

  if (isReady) {
    mainWindow.loadURL(activeServerUrl);
  } else {
    mainWindow.loadURL(`data:text/html,<html><body style="background:#13151a;color:#e6e8ec;font-family:sans-serif;padding:32px"><h2>GemCode IDE Backend Offline</h2><p>Unable to start or connect to local server on ${activeServerUrl}.</p></body></html>`);
  }

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

// Window control IPC handlers
ipcMain.on("window-minimize", () => {
  if (mainWindow) mainWindow.minimize();
});

ipcMain.on("window-maximize", () => {
  if (mainWindow) {
    if (mainWindow.isMaximized()) {
      mainWindow.unmaximize();
    } else {
      mainWindow.maximize();
    }
  }
});

ipcMain.handle("window-is-maximized", () => {
  return mainWindow ? mainWindow.isMaximized() : false;
});

ipcMain.on("window-close", () => {
  if (mainWindow) mainWindow.close();
});

ipcMain.handle("open-external", async (_event, url: unknown) => {
  if (typeof url !== "string") return;
  try {
    const parsed = new URL(url);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      await shell.openExternal(parsed.toString());
    }
  } catch {
    // ignore invalid URL
  }
});

app.whenReady().then(createWindow);

app.on("before-quit", () => {
  stopPythonBackend();
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    stopPythonBackend();
    app.quit();
  }
});

app.on("activate", () => {
  if (BrowserWindow.getAllWindows().length === 0) {
    createWindow();
  }
});
