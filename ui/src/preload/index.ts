import { contextBridge, ipcRenderer } from 'electron'
import type { AnalysisParams, OracleSettings, LogEntry, AnalysisProgress, AnalysisResult, FilterValues } from '@shared/types'

type EventCallback<T = unknown> = (payload: T) => void

const PUSH_CHANNELS = [
  'log:entry',
  'analysis:progress',
  'analysis:complete',
  'analysis:error',
  'window:maximized',
  'window:unmaximized',
] as const

contextBridge.exposeInMainWorld('api', {
  // ── Window ─────────────────────────────────────────────────────────────────
  window: {
    minimize: () => ipcRenderer.send('window:minimize'),
    maximize: () => ipcRenderer.send('window:maximize'),
    close: () => ipcRenderer.send('window:close'),
    isMaximized: (): Promise<boolean> => ipcRenderer.invoke('window:isMaximized'),
  },

  // ── Oracle ─────────────────────────────────────────────────────────────────
  oracle: {
    run: (params: AnalysisParams): Promise<void> => ipcRenderer.invoke('oracle:run', params),
    cancel: (): Promise<void> => ipcRenderer.invoke('oracle:cancel'),
    isRunning: (): Promise<boolean> => ipcRenderer.invoke('oracle:isRunning'),
    clearCache: (): Promise<void> => ipcRenderer.invoke('oracle:clearCache'),
    cacheStats: (): Promise<string> => ipcRenderer.invoke('oracle:cacheStats'),
    testCli: (): Promise<{ ok: boolean; version?: string; error?: string }> => ipcRenderer.invoke('oracle:testCli'),
    getFilterValues: (league: string): Promise<FilterValues> => ipcRenderer.invoke('oracle:getFilterValues', league),
  },

  // ── Settings ───────────────────────────────────────────────────────────────
  settings: {
    get: (): Promise<OracleSettings> => ipcRenderer.invoke('settings:get'),
    save: (s: OracleSettings): Promise<void> => ipcRenderer.invoke('settings:save', s),
  },

  // ── External links ─────────────────────────────────────────────────────────
  shell: {
    openExternal: (url: string): void => ipcRenderer.send('shell:openExternal', url),
  },

  // ── Push events from main ──────────────────────────────────────────────────
  on: <T = unknown>(channel: string, cb: EventCallback<T>) => {
    if (!PUSH_CHANNELS.includes(channel as (typeof PUSH_CHANNELS)[number])) return
    const handler = (_: Electron.IpcRendererEvent, payload: T) => cb(payload)
    ipcRenderer.on(channel, handler)
    // Return cleanup function
    return () => ipcRenderer.removeListener(channel, handler)
  },

  off: (channel: string, cb: EventCallback) => {
    ipcRenderer.removeAllListeners(channel)
  },
})
