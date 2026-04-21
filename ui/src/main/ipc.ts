import { BrowserWindow, ipcMain, shell } from 'electron'
import { AnalysisParams, OracleSettings } from '@shared/types'
import { OracleRunner } from './oracle-runner'
import { SettingsService } from './settings-service'

export function registerIpcHandlers(win: BrowserWindow): void {
  const runner = OracleRunner.getInstance()
  const settings = SettingsService.getInstance()
  runner.setWindow(win)

  // ── Window controls ────────────────────────────────────────────────────────
  ipcMain.on('window:minimize', () => win.minimize())
  ipcMain.on('window:maximize', () => (win.isMaximized() ? win.unmaximize() : win.maximize()))
  ipcMain.on('window:close', () => win.close())
  ipcMain.handle('window:isMaximized', () => win.isMaximized())

  // ── Oracle analysis ────────────────────────────────────────────────────────
  ipcMain.handle('oracle:run', async (_e, params: AnalysisParams) => {
    await runner.runAnalysis(params)
  })

  ipcMain.handle('oracle:cancel', () => {
    runner.cancel()
  })

  ipcMain.handle('oracle:isRunning', () => runner.isRunning())

  // ── Cache ──────────────────────────────────────────────────────────────────
  ipcMain.handle('oracle:clearCache', async () => {
    await runner.clearCache()
  })

  ipcMain.handle('oracle:cacheStats', async () => {
    return await runner.getCacheStats()
  })

  ipcMain.handle('oracle:testCli', async () => {
    return await runner.testCli()
  })

  ipcMain.handle('oracle:getFilterValues', async (_e, league: string) => {
    return await runner.getFilterValues(league)
  })

  // ── Settings ───────────────────────────────────────────────────────────────
  ipcMain.handle('settings:get', () => settings.getSettings())

  ipcMain.handle('settings:save', (_e, newSettings: OracleSettings) => {
    settings.saveSettings(newSettings)
  })

  // ── External links ─────────────────────────────────────────────────────────
  ipcMain.on('shell:openExternal', (_e, url: string) => {
    if (url.startsWith('https://')) shell.openExternal(url)
  })
}
