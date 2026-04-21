import { create } from 'zustand'
import type {
  AnalysisParams,
  AnalysisProgress,
  AnalysisResult,
  LogEntry,
  OracleSettings,
  MetricWeights,
} from '@shared/types'
import { DEFAULT_SETTINGS } from '@shared/types'

interface AppState {
  // Settings
  settings: OracleSettings
  settingsLoaded: boolean

  // Analysis
  isAnalyzing: boolean
  progress: AnalysisProgress | null
  result: AnalysisResult | null
  lastParams: AnalysisParams | null
  analysisError: string | null

  // Logs
  logs: LogEntry[]

  // Actions
  loadSettings: () => Promise<void>
  saveSettings: (s: OracleSettings) => Promise<void>
  updateWeight: (key: keyof MetricWeights, value: number) => void
  startAnalysis: (params: AnalysisParams) => Promise<void>
  cancelAnalysis: () => Promise<void>
  setProgress: (p: AnalysisProgress) => void
  setResult: (r: AnalysisResult) => void
  setError: (msg: string | null) => void
  addLog: (entry: LogEntry) => void
  clearLogs: () => void
  clearResult: () => void
}

export const useAppStore = create<AppState>((set, get) => ({
  settings: { ...DEFAULT_SETTINGS },
  settingsLoaded: false,
  isAnalyzing: false,
  progress: null,
  result: null,
  lastParams: null,
  analysisError: null,
  logs: [],

  loadSettings: async () => {
    const s = await window.api.settings.get()
    set({ settings: s, settingsLoaded: true })
  },

  saveSettings: async (s) => {
    await window.api.settings.save(s)
    set({ settings: s })
  },

  updateWeight: (key, value) => {
    set((state) => ({
      settings: {
        ...state.settings,
        weights: { ...state.settings.weights, [key]: value },
      },
    }))
  },

  startAnalysis: async (params) => {
    set({ isAnalyzing: true, progress: null, analysisError: null, lastParams: params })
    try {
      await window.api.oracle.run(params)
    } catch (e) {
      const msg = (e as Error).message ?? String(e)
      set({ isAnalyzing: false, analysisError: msg })
    }
  },

  cancelAnalysis: async () => {
    await window.api.oracle.cancel()
    set({ isAnalyzing: false, progress: null })
  },

  setProgress: (p) => set({ progress: p }),

  setResult: (r) => {
    set({ result: r, isAnalyzing: false, analysisError: null })
  },

  setError: (msg) => {
    set({ analysisError: msg, isAnalyzing: false })
  },

  addLog: (entry) => {
    set((state) => ({
      logs: [entry, ...state.logs].slice(0, 500), // keep last 500
    }))
  },

  clearLogs: () => set({ logs: [] }),

  clearResult: () => set({ result: null, progress: null }),
}))
