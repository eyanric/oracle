import { app } from 'electron'
import { readFileSync, writeFileSync, existsSync, mkdirSync } from 'fs'
import { join } from 'path'
import log from 'electron-log'
import { OracleSettings, DEFAULT_SETTINGS } from '@shared/types'

interface WindowBounds {
  x: number
  y: number
  width: number
  height: number
}

interface PersistentData {
  settings: OracleSettings
  windowBounds?: WindowBounds
}

export class SettingsService {
  private static instance: SettingsService
  private dataPath: string
  private data: PersistentData

  private constructor() {
    const userDataPath = app.getPath('userData')
    mkdirSync(userDataPath, { recursive: true })
    this.dataPath = join(userDataPath, 'oracle-data.json')
    this.data = this.load()
  }

  static getInstance(): SettingsService {
    if (!SettingsService.instance) {
      SettingsService.instance = new SettingsService()
    }
    return SettingsService.instance
  }

  private load(): PersistentData {
    if (existsSync(this.dataPath)) {
      try {
        const raw = readFileSync(this.dataPath, 'utf-8')
        const parsed = JSON.parse(raw) as Partial<PersistentData>
        return {
          settings: { ...DEFAULT_SETTINGS, ...(parsed.settings ?? {}) },
          windowBounds: parsed.windowBounds,
        }
      } catch (err) {
        log.warn('Failed to load settings, using defaults:', err)
      }
    }
    return { settings: { ...DEFAULT_SETTINGS } }
  }

  private save(): void {
    try {
      writeFileSync(this.dataPath, JSON.stringify(this.data, null, 2), 'utf-8')
    } catch (err) {
      log.error('Failed to save settings:', err)
    }
  }

  getSettings(): OracleSettings {
    return this.data.settings
  }

  saveSettings(settings: OracleSettings): void {
    this.data.settings = settings
    this.save()
  }

  getWindowPos(): WindowBounds | undefined {
    return this.data.windowBounds
  }

  saveWindowPos(bounds: Electron.Rectangle): void {
    this.data.windowBounds = bounds
    this.save()
  }

  /** Resolve the oracle project directory. Precedence:
   * 1. settings.projectPath (if set)
   * 2. parent of the electron app directory (dev: ../.. from ui/)
   */
  resolveProjectPath(): string {
    const configured = this.data.settings.projectPath
    if (configured && existsSync(configured)) return configured
    // In dev: __dirname is dist/main/; app.getAppPath() is ui/
    // Project root is one level up from ui/
    return join(app.getAppPath(), '..')
  }

  /** Try to find python in the project venv, fallback to settings or 'python' */
  resolvePythonPath(projectPath: string): string {
    // Check for .venv in project root
    const venvWin = join(projectPath, '.venv', 'Scripts', 'python.exe')
    const venvUnix = join(projectPath, '.venv', 'bin', 'python')
    if (existsSync(venvWin)) return venvWin
    if (existsSync(venvUnix)) return venvUnix
    return this.data.settings.pythonPath || 'python'
  }
}
