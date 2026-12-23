import { contextBridge, ipcRenderer } from "electron";

export interface StudioDesktopAPI {
  platform: string;
  minimize: () => void;
  maximize: () => void;
  close: () => void;
  isMaximized: () => Promise<boolean>;
  openExternal: (url: string) => Promise<void>;
}

const api: StudioDesktopAPI = {
  platform: process.platform,
  minimize: () => ipcRenderer.send("window-minimize"),
  maximize: () => ipcRenderer.send("window-maximize"),
  close: () => ipcRenderer.send("window-close"),
  isMaximized: () => ipcRenderer.invoke("window-is-maximized"),
  openExternal: (url: string) => {
    if (typeof url !== "string" || (!url.startsWith("http://") && !url.startsWith("https://"))) {
      return Promise.resolve();
    }
    return ipcRenderer.invoke("open-external", url);
  }
};

contextBridge.exposeInMainWorld("studioDesktop", api);
