import { useEffect } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import Layout from './components/layout/Layout'
import Dashboard from './pages/Dashboard'
import Analyze from './pages/Analyze'
import Results from './pages/Results'
import Optimal from './pages/Optimal'
import Settings from './pages/Settings'
import { useAppStore } from './store/appStore'

export default function App(): JSX.Element {
  const { loadSettings, addLog, setProgress, setResult, setError } = useAppStore()

  useEffect(() => {
    loadSettings()

    // Subscribe to IPC push events
    const cleanups = [
      window.api.on('log:entry', addLog),
      window.api.on('analysis:progress', setProgress),
      window.api.on('analysis:complete', setResult),
      window.api.on('analysis:error', setError),
    ]

    return () => {
      cleanups.forEach((fn) => fn?.())
    }
  }, [])

  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/analyze" element={<Analyze />} />
        <Route path="/results" element={<Results />} />
        <Route path="/optimal" element={<Optimal />} />
        <Route path="/settings" element={<Settings />} />
      </Routes>
    </Layout>
  )
}
