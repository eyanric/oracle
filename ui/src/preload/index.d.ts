import type { AnalysisParams, OracleSettings, AnalysisResult, LogEntry, AnalysisProgress, FilterValues } from '@shared/types'

type EventCallback<T = unknown> = (payload: T) => void
type Cleanup = () => void

declare global {
  interface Window {
    api: {
      window: {
        minimize: () => void
        maximize: () => void
        close: () => void
        isMaximized: () => Promise<boolean>
      }
      oracle: {
        run: (params: AnalysisParams) => Promise<void>
        cancel: () => Promise<void>
        isRunning: () => Promise<boolean>
        clearCache: () => Promise<void>
        cacheStats: () => Promise<string>
        testCli: () => Promise<{ ok: boolean; version?: string; error?: string }>
        getFilterValues: (league: string) => Promise<FilterValues>
      }
      settings: {
        get: () => Promise<OracleSettings>
        save: (settings: OracleSettings) => Promise<void>
      }
      shell: {
        openExternal: (url: string) => void
      }
      on: {
        (channel: 'log:entry', cb: (entry: LogEntry) => void): Cleanup
        (channel: 'analysis:progress', cb: (p: AnalysisProgress) => void): Cleanup
        (channel: 'analysis:complete', cb: (result: AnalysisResult) => void): Cleanup
        (channel: 'analysis:error', cb: (msg: string) => void): Cleanup
        (channel: 'window:maximized', cb: () => void): Cleanup
        (channel: 'window:unmaximized', cb: () => void): Cleanup
        (channel: string, cb: EventCallback): Cleanup
      }
      off: (channel: string, cb?: EventCallback) => void
    }
  }
}
