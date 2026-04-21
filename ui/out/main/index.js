"use strict";
const electron = require("electron");
const path = require("path");
const log = require("electron-log");
const child_process = require("child_process");
const os = require("os");
const fs = require("fs");
const DEFAULT_SETTINGS = {
  pythonPath: "python",
  projectPath: "",
  defaultLeague: "Mirage",
  defaultClass: "Chieftain",
  defaultSkills: ["Righteous Fire"],
  defaultSupportGems: [],
  defaultItems: [],
  defaultPassives: [],
  defaultAtlas: [],
  defaultBandit: "",
  defaultPantheonMajor: "",
  defaultPantheonMinor: "",
  defaultSearch: "",
  cacheTtlSeconds: 86400,
  weights: {
    survivability: 0.4,
    dps: 0.35,
    speed: 0.1,
    consistency: 0.15
  },
  gggClientId: "",
  gggClientSecret: ""
};
class SettingsService {
  static instance;
  dataPath;
  data;
  constructor() {
    const userDataPath = electron.app.getPath("userData");
    fs.mkdirSync(userDataPath, { recursive: true });
    this.dataPath = path.join(userDataPath, "oracle-data.json");
    this.data = this.load();
  }
  static getInstance() {
    if (!SettingsService.instance) {
      SettingsService.instance = new SettingsService();
    }
    return SettingsService.instance;
  }
  load() {
    if (fs.existsSync(this.dataPath)) {
      try {
        const raw = fs.readFileSync(this.dataPath, "utf-8");
        const parsed = JSON.parse(raw);
        return {
          settings: { ...DEFAULT_SETTINGS, ...parsed.settings ?? {} },
          windowBounds: parsed.windowBounds
        };
      } catch (err) {
        log.warn("Failed to load settings, using defaults:", err);
      }
    }
    return { settings: { ...DEFAULT_SETTINGS } };
  }
  save() {
    try {
      fs.writeFileSync(this.dataPath, JSON.stringify(this.data, null, 2), "utf-8");
    } catch (err) {
      log.error("Failed to save settings:", err);
    }
  }
  getSettings() {
    return this.data.settings;
  }
  saveSettings(settings) {
    this.data.settings = settings;
    this.save();
  }
  getWindowPos() {
    return this.data.windowBounds;
  }
  saveWindowPos(bounds) {
    this.data.windowBounds = bounds;
    this.save();
  }
  /** Resolve the oracle project directory. Precedence:
   * 1. settings.projectPath (if set)
   * 2. parent of the electron app directory (dev: ../.. from ui/)
   */
  resolveProjectPath() {
    const configured = this.data.settings.projectPath;
    if (configured && fs.existsSync(configured)) return configured;
    return path.join(electron.app.getAppPath(), "..");
  }
  /** Try to find python in the project venv, fallback to settings or 'python' */
  resolvePythonPath(projectPath) {
    const venvWin = path.join(projectPath, ".venv", "Scripts", "python.exe");
    const venvUnix = path.join(projectPath, ".venv", "bin", "python");
    if (fs.existsSync(venvWin)) return venvWin;
    if (fs.existsSync(venvUnix)) return venvUnix;
    return this.data.settings.pythonPath || "python";
  }
}
const ANSI_RE = /\x1b\[[0-9;]*[mGKHF]/g;
function stripAnsi(str) {
  return str.replace(ANSI_RE, "").replace(/\r/g, "").trim();
}
function makeLogId() {
  return Math.random().toString(36).slice(2, 10);
}
function ts() {
  return (/* @__PURE__ */ new Date()).toLocaleTimeString("en-US", { hour12: false });
}
class OracleRunner {
  static instance;
  proc = null;
  window = null;
  running = false;
  constructor() {
  }
  static getInstance() {
    if (!OracleRunner.instance) {
      OracleRunner.instance = new OracleRunner();
    }
    return OracleRunner.instance;
  }
  setWindow(win) {
    this.window = win;
  }
  isRunning() {
    return this.running;
  }
  async runAnalysis(params) {
    if (this.running) throw new Error("Analysis already in progress");
    const svc = SettingsService.getInstance();
    const projectPath = svc.resolveProjectPath();
    const pythonPath = svc.resolvePythonPath(projectPath);
    const tempFile = path.join(os.tmpdir(), `oracle-result-${Date.now()}.json`);
    const args = this.buildArgs(params, tempFile);
    this.pushLog("info", `Starting: ${pythonPath} ${args.join(" ")}`);
    this.pushLog("info", `Project path: ${projectPath}`);
    this.running = true;
    this.pushProgress("Initializing", 0, 4);
    return new Promise((resolve, reject) => {
      this.proc = child_process.spawn(pythonPath, args, {
        cwd: projectPath,
        env: { ...process.env, PYTHONUTF8: "1", PYTHONIOENCODING: "utf-8", PYTHONUNBUFFERED: "1" }
      });
      let stage = 0;
      const stages = ["Collecting builds", "Fetching PoB data", "Scoring builds", "Aggregating"];
      const progressLabels = {
        collect: "Collecting builds",
        pob: "Fetching PoB data",
        score: "Scoring builds",
        aggregate: "Aggregating"
      };
      let stdoutBuf = "";
      this.proc.stdout?.on("data", (data) => {
        stdoutBuf += data.toString();
        const lines = stdoutBuf.split("\n");
        stdoutBuf = lines.pop() ?? "";
        for (const raw of lines) {
          const line = stripAnsi(raw);
          if (!line) continue;
          const progressMatch = line.match(/^PROGRESS:(\w+):(\d+)\/(\d+)$/);
          if (progressMatch) {
            const [, phase, cur, tot] = progressMatch;
            const label = progressLabels[phase] ?? phase;
            this.pushProgress(label, parseInt(cur), parseInt(tot) || 1);
            continue;
          }
          this.pushLog("info", line);
          for (let i = 0; i < stages.length; i++) {
            if (line.toLowerCase().includes(stages[i].toLowerCase())) {
              stage = i + 1;
              this.pushProgress(stages[i], stage, stages.length);
            }
          }
        }
      });
      this.proc.stderr?.on("data", (data) => {
        const lines = data.toString().split("\n");
        for (const raw of lines) {
          const line = stripAnsi(raw);
          if (!line || line.includes("DeprecationWarning")) continue;
          const level = line.includes("ERROR") ? "error" : line.includes("WARNING") ? "warn" : "debug";
          this.pushLog(level, line);
        }
      });
      this.proc.on("error", (err) => {
        this.running = false;
        this.pushLog("error", `Failed to start oracle: ${err.message}`);
        this.window?.webContents.send("analysis:error", err.message);
        reject(err);
      });
      this.proc.on("close", (code) => {
        this.running = false;
        this.proc = null;
        if (code === 0 && fs.existsSync(tempFile)) {
          try {
            const content = fs.readFileSync(tempFile, "utf-8");
            const result = JSON.parse(content);
            this.pushProgress("Complete", 4, 4);
            this.pushLog("success", `Analysis complete — ${result.leaderboard.length} builds analyzed.`);
            this.window?.webContents.send("analysis:complete", result);
            try {
              fs.unlinkSync(tempFile);
            } catch {
            }
            resolve();
          } catch (e) {
            const msg = `Failed to parse results: ${e.message}`;
            this.pushLog("error", msg);
            this.window?.webContents.send("analysis:error", msg);
            reject(new Error(msg));
          }
        } else if (code !== null && code !== 0) {
          const msg = `oracle exited with code ${code}`;
          this.pushLog("error", msg);
          this.window?.webContents.send("analysis:error", msg);
          reject(new Error(msg));
        } else {
          resolve();
        }
      });
    });
  }
  cancel() {
    if (this.proc && this.running) {
      this.proc.kill("SIGTERM");
      this.running = false;
      this.pushLog("warn", "Analysis cancelled by user.");
      this.window?.webContents.send("analysis:error", "Cancelled");
    }
  }
  async clearCache() {
    const svc = SettingsService.getInstance();
    const projectPath = svc.resolveProjectPath();
    const pythonPath = svc.resolvePythonPath(projectPath);
    return new Promise((resolve, reject) => {
      const proc = child_process.spawn(pythonPath, ["-m", "oracle", "cache", "clear"], {
        cwd: projectPath,
        env: { ...process.env }
      });
      proc.on("close", (code) => code === 0 ? resolve() : reject(new Error(`Exit ${code}`)));
    });
  }
  async getCacheStats() {
    const svc = SettingsService.getInstance();
    const projectPath = svc.resolveProjectPath();
    const pythonPath = svc.resolvePythonPath(projectPath);
    let output = "";
    return new Promise((resolve, reject) => {
      const proc = child_process.spawn(pythonPath, ["-m", "oracle", "cache", "stats"], {
        cwd: projectPath,
        env: { ...process.env }
      });
      proc.stdout?.on("data", (d) => {
        output += stripAnsi(d.toString());
      });
      proc.on("close", (code) => code === 0 ? resolve(output.trim()) : reject(new Error(`Exit ${code}`)));
    });
  }
  async testCli() {
    const svc = SettingsService.getInstance();
    const projectPath = svc.resolveProjectPath();
    const pythonPath = svc.resolvePythonPath(projectPath);
    let output = "";
    return new Promise((resolve) => {
      const proc = child_process.spawn(pythonPath, ["-m", "oracle", "--version"], {
        cwd: projectPath,
        env: { ...process.env }
      });
      proc.stdout?.on("data", (d) => {
        output += stripAnsi(d.toString());
      });
      proc.stderr?.on("data", (d) => {
        output += stripAnsi(d.toString());
      });
      proc.on("error", (err) => {
        resolve({ ok: false, error: `${err.message} — check Python path in Settings` });
      });
      proc.on("close", (code) => {
        if (code === 0) {
          resolve({ ok: true, version: output.trim() || "oracle CLI found" });
        } else {
          resolve({ ok: false, error: output.trim() || `oracle exited with code ${code}` });
        }
      });
    });
  }
  async getFilterValues(league) {
    const svc = SettingsService.getInstance();
    const projectPath = svc.resolveProjectPath();
    const pythonPath = svc.resolvePythonPath(projectPath);
    let output = "";
    return new Promise((resolve, reject) => {
      const proc = child_process.spawn(pythonPath, ["-m", "oracle", "filters", "--league", league], {
        cwd: projectPath,
        env: { ...process.env, PYTHONUTF8: "1", PYTHONIOENCODING: "utf-8", PYTHONUNBUFFERED: "1" }
      });
      proc.stdout?.on("data", (d) => {
        output += stripAnsi(d.toString());
      });
      proc.stderr?.on("data", (d) => {
        output += stripAnsi(d.toString());
      });
      proc.on("error", (err) => {
        reject(new Error(`${err.message} — check Python path in Settings`));
      });
      proc.on("close", (code) => {
        if (code === 0) {
          try {
            resolve(JSON.parse(output));
          } catch (err) {
            reject(new Error(`Failed parsing filter values: ${err.message}`));
          }
        } else {
          reject(new Error(`oracle exited with code ${code}: ${output.trim()}`));
        }
      });
    });
  }
  buildArgs(p, outFile) {
    const args = ["-m", "oracle", "analyze"];
    args.push("--league", p.league);
    if (p.characterClass) args.push("--class", p.characterClass);
    for (const s of p.skills) args.push("--skill", s);
    for (const s of p.supportGems) args.push("--support", s);
    for (const item of p.items) args.push("--item", item);
    for (const passive of p.passives) args.push("--passive", passive);
    for (const atlasNode of p.atlas) args.push("--atlas", atlasNode);
    if (p.bandit) args.push("--bandit", p.bandit);
    if (p.pantheonMajor) args.push("--pantheon-major", p.pantheonMajor);
    if (p.pantheonMinor) args.push("--pantheon-minor", p.pantheonMinor);
    if (p.search) args.push("--search", p.search);
    args.push("--output", "json");
    args.push("--out-file", outFile);
    return args;
  }
  pushLog(level, message) {
    const entry = { id: makeLogId(), timestamp: ts(), level, message };
    this.window?.webContents.send("log:entry", entry);
    log[level === "success" ? "info" : level](message);
  }
  pushProgress(stage, current, total) {
    this.window?.webContents.send("analysis:progress", { stage, current, total });
  }
}
function registerIpcHandlers(win) {
  const runner = OracleRunner.getInstance();
  const settings = SettingsService.getInstance();
  runner.setWindow(win);
  electron.ipcMain.on("window:minimize", () => win.minimize());
  electron.ipcMain.on("window:maximize", () => win.isMaximized() ? win.unmaximize() : win.maximize());
  electron.ipcMain.on("window:close", () => win.close());
  electron.ipcMain.handle("window:isMaximized", () => win.isMaximized());
  electron.ipcMain.handle("oracle:run", async (_e, params) => {
    await runner.runAnalysis(params);
  });
  electron.ipcMain.handle("oracle:cancel", () => {
    runner.cancel();
  });
  electron.ipcMain.handle("oracle:isRunning", () => runner.isRunning());
  electron.ipcMain.handle("oracle:clearCache", async () => {
    await runner.clearCache();
  });
  electron.ipcMain.handle("oracle:cacheStats", async () => {
    return await runner.getCacheStats();
  });
  electron.ipcMain.handle("oracle:testCli", async () => {
    return await runner.testCli();
  });
  electron.ipcMain.handle("oracle:getFilterValues", async (_e, league) => {
    return await runner.getFilterValues(league);
  });
  electron.ipcMain.handle("settings:get", () => settings.getSettings());
  electron.ipcMain.handle("settings:save", (_e, newSettings) => {
    settings.saveSettings(newSettings);
  });
  electron.ipcMain.on("shell:openExternal", (_e, url) => {
    if (url.startsWith("https://")) electron.shell.openExternal(url);
  });
}
log.transports.file.level = "info";
log.transports.console.level = "info";
let mainWindow = null;
function createWindow() {
  const settings = SettingsService.getInstance();
  mainWindow = new electron.BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1100,
    minHeight: 700,
    frame: false,
    titleBarStyle: "hidden",
    backgroundColor: "#0A0C12",
    show: false,
    webPreferences: {
      preload: path.join(__dirname, "../preload/index.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false
    }
  });
  const pos = settings.getWindowPos();
  if (pos) {
    mainWindow.setBounds(pos);
  }
  mainWindow.on("ready-to-show", () => {
    mainWindow?.show();
  });
  mainWindow.on("maximize", () => {
    mainWindow?.webContents.send("window:maximized");
  });
  mainWindow.on("unmaximize", () => {
    mainWindow?.webContents.send("window:unmaximized");
  });
  mainWindow.on("close", () => {
    if (mainWindow) {
      settings.saveWindowPos(mainWindow.getBounds());
    }
  });
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    electron.shell.openExternal(url);
    return { action: "deny" };
  });
  if (process.env["ELECTRON_RENDERER_URL"]) {
    mainWindow.loadURL(process.env["ELECTRON_RENDERER_URL"]);
  } else {
    mainWindow.loadFile(path.join(__dirname, "../renderer/index.html"));
  }
  registerIpcHandlers(mainWindow);
}
electron.app.whenReady().then(() => {
  createWindow();
  electron.app.on("activate", () => {
    if (electron.BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});
electron.app.on("window-all-closed", () => {
  if (process.platform !== "darwin") electron.app.quit();
});
