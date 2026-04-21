"use strict";
const electron = require("electron");
const PUSH_CHANNELS = [
  "log:entry",
  "analysis:progress",
  "analysis:complete",
  "analysis:error",
  "window:maximized",
  "window:unmaximized"
];
electron.contextBridge.exposeInMainWorld("api", {
  // ── Window ─────────────────────────────────────────────────────────────────
  window: {
    minimize: () => electron.ipcRenderer.send("window:minimize"),
    maximize: () => electron.ipcRenderer.send("window:maximize"),
    close: () => electron.ipcRenderer.send("window:close"),
    isMaximized: () => electron.ipcRenderer.invoke("window:isMaximized")
  },
  // ── Oracle ─────────────────────────────────────────────────────────────────
  oracle: {
    run: (params) => electron.ipcRenderer.invoke("oracle:run", params),
    cancel: () => electron.ipcRenderer.invoke("oracle:cancel"),
    isRunning: () => electron.ipcRenderer.invoke("oracle:isRunning"),
    clearCache: () => electron.ipcRenderer.invoke("oracle:clearCache"),
    cacheStats: () => electron.ipcRenderer.invoke("oracle:cacheStats"),
    testCli: () => electron.ipcRenderer.invoke("oracle:testCli"),
    getFilterValues: (league) => electron.ipcRenderer.invoke("oracle:getFilterValues", league)
  },
  // ── Settings ───────────────────────────────────────────────────────────────
  settings: {
    get: () => electron.ipcRenderer.invoke("settings:get"),
    save: (s) => electron.ipcRenderer.invoke("settings:save", s)
  },
  // ── External links ─────────────────────────────────────────────────────────
  shell: {
    openExternal: (url) => electron.ipcRenderer.send("shell:openExternal", url)
  },
  // ── Push events from main ──────────────────────────────────────────────────
  on: (channel, cb) => {
    if (!PUSH_CHANNELS.includes(channel)) return;
    const handler = (_, payload) => cb(payload);
    electron.ipcRenderer.on(channel, handler);
    return () => electron.ipcRenderer.removeListener(channel, handler);
  },
  off: (channel, cb) => {
    electron.ipcRenderer.removeAllListeners(channel);
  }
});
