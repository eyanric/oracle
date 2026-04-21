import { useState, useEffect, useRef } from 'react'
import {
  Box, Card, CardContent, Typography, Stack, Button, Grid,
  TextField, Select, MenuItem, FormControl, InputLabel, Slider, Divider,
  Alert, Tabs, Tab, InputAdornment, IconButton, alpha, CircularProgress,
  Autocomplete,
} from '@mui/material'
import { motion } from 'framer-motion'
import SettingsIcon from '@mui/icons-material/Settings'
import FolderOpenIcon from '@mui/icons-material/FolderOpen'
import StorageIcon from '@mui/icons-material/Storage'
import TuneIcon from '@mui/icons-material/Tune'
import VpnKeyIcon from '@mui/icons-material/VpnKey'
import DeleteSweepIcon from '@mui/icons-material/DeleteSweep'
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined'
import CheckCircleIcon from '@mui/icons-material/CheckCircle'
import ErrorIcon from '@mui/icons-material/Error'
import Visibility from '@mui/icons-material/Visibility'
import VisibilityOff from '@mui/icons-material/VisibilityOff'
import {
  ORACLE_GOLD, BORDER, TEXT_SECONDARY, alpha as themeAlpha,
} from '@renderer/theme'
import { useAppStore } from '@renderer/store/appStore'
import type { OracleSettings } from '@shared/types'
import { DEFAULT_SETTINGS, POE1_SKILLS } from '@shared/types'
import { POE1_CLASSES, COMMON_LEAGUES } from '@shared/types'

const pageVariants = {
  initial: { opacity: 0, y: 10 },
  animate: { opacity: 1, y: 0 },
  exit:    { opacity: 0, y: -6 },
}

const WEIGHT_LABELS: { key: keyof OracleSettings['weights']; label: string; color: string }[] = [
  { key: 'survivability', label: 'Survivability', color: '#4CAF50' },
  { key: 'dps',           label: 'DPS',           color: '#FF7043' },
  { key: 'speed',         label: 'Speed',         color: '#29B6F6' },
  { key: 'consistency',   label: 'Consistency',   color: '#AB47BC' },
]

interface TabPanelProps { value: number; index: number; children: React.ReactNode }
function TabPanel({ value, index, children }: TabPanelProps) {
  return value === index ? <Box sx={{ pt: 2.5 }}>{children}</Box> : null
}

type TestStatus = 'idle' | 'loading' | 'ok' | 'error'

export default function Settings(): JSX.Element {
  const { settings, saveSettings } = useAppStore()
  const [local, setLocal] = useState<OracleSettings>(() => ({ ...settings }))
  const [tab, setTab] = useState(0)
  const [saved, setSaved] = useState(false)
  const [cacheStats, setCacheStats] = useState<string | null>(null)
  const [cacheLoading, setCacheLoading] = useState(false)
  const [clearLoading, setClearLoading] = useState(false)
  const [testStatus, setTestStatus] = useState<TestStatus>('idle')
  const [testMessage, setTestMessage] = useState('')
  const [showSecret, setShowSecret] = useState(false)
  const savedTimerRef = useRef<ReturnType<typeof setTimeout>>()

  useEffect(() => {
    setLocal({ ...settings })
  }, [settings])

  function set<K extends keyof OracleSettings>(key: K, value: OracleSettings[K]) {
    setLocal((prev) => ({ ...prev, [key]: value }))
  }

  function setWeight(key: keyof OracleSettings['weights'], value: number) {
    setLocal((prev) => ({
      ...prev,
      weights: { ...prev.weights, [key]: value },
    }))
  }

  async function handleSave() {
    await saveSettings(local)
    setSaved(true)
    clearTimeout(savedTimerRef.current)
    savedTimerRef.current = setTimeout(() => setSaved(false), 2500)
  }

  async function handleTestCli() {
    setTestStatus('loading')
    setTestMessage('')
    try {
      const result = await window.api.oracle.testCli()
      if (result.ok) {
        setTestStatus('ok')
        setTestMessage(result.version ?? 'oracle CLI found')
      } else {
        setTestStatus('error')
        setTestMessage(result.error ?? 'oracle CLI not found')
      }
    } catch (err: unknown) {
      setTestStatus('error')
      setTestMessage(String(err))
    }
  }

  async function handleClearCache() {
    setClearLoading(true)
    try {
      await window.api.oracle.clearCache()
    } finally {
      setClearLoading(false)
    }
  }

  async function handleCacheStats() {
    setCacheLoading(true)
    try {
      const stats = await window.api.oracle.cacheStats()
      setCacheStats(JSON.stringify(stats, null, 2))
    } finally {
      setCacheLoading(false)
    }
  }

  const weightSum = Object.values(local.weights).reduce((a, b) => a + b, 0)
  const weightValid = Math.abs(weightSum - 1.0) < 0.02

  return (
    <motion.div variants={pageVariants} initial="initial" animate="animate" exit="exit" transition={{ duration: 0.2 }}>
      <Box>
        <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 3 }}>
          <Box>
            <Typography variant="h5">Settings</Typography>
            <Typography variant="body2" color="text.secondary">Configure oracle CLI and analysis preferences</Typography>
          </Box>
          <Stack direction="row" gap={1.5} alignItems="center">
            {saved && (
              <Stack direction="row" alignItems="center" gap={0.5}>
                <CheckCircleIcon sx={{ fontSize: 16, color: '#4CAF50' }} />
                <Typography variant="caption" sx={{ color: '#4CAF50' }}>Saved</Typography>
              </Stack>
            )}
            <Button variant="contained" onClick={handleSave} startIcon={<SettingsIcon />}>
              Save Settings
            </Button>
          </Stack>
        </Stack>

        <Card>
          <Box sx={{ borderBottom: `1px solid ${BORDER}` }}>
            <Tabs value={tab} onChange={(_, v) => setTab(v)}>
              <Tab icon={<SettingsIcon />} iconPosition="start" label="Oracle CLI" />
              <Tab icon={<TuneIcon />} iconPosition="start" label="Defaults" />
              <Tab icon={<TuneIcon />} iconPosition="start" label="Weights" />
              <Tab icon={<StorageIcon />} iconPosition="start" label="Cache" />
              <Tab icon={<VpnKeyIcon />} iconPosition="start" label="GGG API" />
            </Tabs>
          </Box>
          <CardContent sx={{ px: 3, py: 2.5 }}>
            {/* ── Oracle CLI ── */}
            <TabPanel value={tab} index={0}>
              <Grid container spacing={2.5}>
                <Grid item xs={12}>
                  <Stack direction="row" gap={1.5} alignItems="flex-start">
                    <TextField
                      fullWidth
                      label="Python Executable"
                      value={local.pythonPath}
                      onChange={(e) => set('pythonPath', e.target.value)}
                      placeholder="python"
                      helperText="Path to Python interpreter. Leave blank to use 'python' in PATH."
                    />
                    <Button
                      variant="outlined"
                      sx={{ mt: 0.9, height: 40, whiteSpace: 'nowrap' }}
                      onClick={handleTestCli}
                      disabled={testStatus === 'loading'}
                      startIcon={testStatus === 'loading' ? <CircularProgress size={14} /> : undefined}
                    >
                      Test CLI
                    </Button>
                  </Stack>
                  {testStatus !== 'idle' && (
                    <Alert
                      severity={testStatus === 'ok' ? 'success' : testStatus === 'error' ? 'error' : 'info'}
                      icon={testStatus === 'ok' ? <CheckCircleIcon /> : testStatus === 'error' ? <ErrorIcon /> : undefined}
                      sx={{ mt: 1.5 }}
                    >
                      {testMessage}
                    </Alert>
                  )}
                </Grid>
                <Grid item xs={12}>
                  <TextField
                    fullWidth
                    label="Project Root"
                    value={local.projectPath}
                    onChange={(e) => set('projectPath', e.target.value)}
                    placeholder="Leave blank for auto-detect"
                    helperText="Absolute path to new-project/. Oracle will run with this as its working directory."
                    InputProps={{
                      endAdornment: (
                        <InputAdornment position="end">
                          <IconButton edge="end">
                            <FolderOpenIcon />
                          </IconButton>
                        </InputAdornment>
                      ),
                    }}
                  />
                </Grid>
              </Grid>
            </TabPanel>

            {/* ── Defaults ── */}
            <TabPanel value={tab} index={1}>
              <Grid container spacing={2.5}>
                <Grid item xs={12} sm={6}>
                  <FormControl fullWidth>
                    <InputLabel>Default League</InputLabel>
                    <Select
                      value={local.defaultLeague}
                      label="Default League"
                      onChange={(e) => set('defaultLeague', e.target.value)}
                    >
                      {COMMON_LEAGUES.map((l) => (
                        <MenuItem key={l} value={l}>{l}</MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12} sm={6}>
                  <FormControl fullWidth>
                    <InputLabel>Default Class</InputLabel>
                    <Select
                      value={local.defaultClass}
                      label="Default Class"
                      onChange={(e) => set('defaultClass', e.target.value)}
                    >
                      <MenuItem value=""><em>Any class</em></MenuItem>
                      {POE1_CLASSES.map((c) => (
                        <MenuItem key={c} value={c}>{c}</MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12}>
                  <Typography variant="subtitle2" sx={{ mb: 1 }}>Default Skill</Typography>
                  <Autocomplete
                    options={POE1_SKILLS}
                    value={local.defaultSkills[0] ?? null}
                    onChange={(_, v) => set('defaultSkills', v ? [v] : [])}
                    renderInput={(params) => (
                      <TextField {...params} size="small" placeholder="Select a default skill…" />
                    )}
                    size="small"
                    clearOnEscape
                  />
                  <Typography variant="caption" color="text.secondary" sx={{ mt: 0.5, display: 'block' }}>
                    Used as the pre-filled skill filter on the Analyze tab.
                  </Typography>
                </Grid>
              </Grid>
            </TabPanel>

            {/* ── Weights ── */}
            <TabPanel value={tab} index={2}>
              <Stack gap={2}>
                <Alert
                  severity={weightValid ? 'success' : 'warning'}
                  icon={weightValid ? <CheckCircleIcon /> : <InfoOutlinedIcon />}
                >
                  {weightValid
                    ? `Weights sum to ${weightSum.toFixed(2)} ✓`
                    : `Weights sum to ${weightSum.toFixed(2)} — must equal 1.00`}
                </Alert>
                {WEIGHT_LABELS.map(({ key, label, color }) => (
                  <Box key={key}>
                    <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 0.75 }}>
                      <Typography variant="body2" fontWeight={600}>{label}</Typography>
                      <Typography variant="body2" sx={{ color, fontWeight: 700 }}>
                        {DEFAULT_SETTINGS.weights[key].toFixed(2)}
                      </Typography>
                    </Stack>
                    <Slider
                    value={local.weights[key]}
                      onChange={(_, v) => setWeight(key, v as number)}
                      min={0} max={1} step={0.05}
                      valueLabelDisplay="auto"
                      sx={{ color }}
                    />
                  </Box>
                ))}
              </Stack>
            </TabPanel>

            {/* ── Cache ── */}
            <TabPanel value={tab} index={3}>
              <Grid container spacing={2.5}>
                <Grid item xs={12} sm={6}>
                  <TextField
                    fullWidth
                    type="number"
                    label="Cache TTL"
                    value={local.cacheTtlSeconds}
                    onChange={(e) => set('cacheTtlSeconds', Number(e.target.value))}
                    InputProps={{ endAdornment: <InputAdornment position="end">seconds</InputAdornment> }}
                    helperText="How long cached data is reused before refreshing (default: 3600 = 1 hour)"
                  />
                </Grid>
                <Grid item xs={12}>
                  <Divider sx={{ my: 1 }} />
                  <Stack direction="row" gap={1.5} flexWrap="wrap">
                    <Button
                      variant="outlined"
                      color="error"
                      startIcon={clearLoading ? <CircularProgress size={14} color="error" /> : <DeleteSweepIcon />}
                      disabled={clearLoading}
                      onClick={handleClearCache}
                    >
                      Clear Cache
                    </Button>
                    <Button
                      variant="outlined"
                      startIcon={cacheLoading ? <CircularProgress size={14} /> : <StorageIcon />}
                      disabled={cacheLoading}
                      onClick={handleCacheStats}
                    >
                      View Stats
                    </Button>
                  </Stack>
                  {cacheStats && (
                    <Box
                      component="pre"
                      sx={{
                        mt: 2, p: 2, borderRadius: 1.5,
                        backgroundColor: '#060810',
                        border: `1px solid ${BORDER}`,
                        fontSize: '0.75rem',
                        color: '#7EC8E3',
                        overflowX: 'auto',
                        fontFamily: '"JetBrains Mono", "Cascadia Code", monospace',
                      }}
                    >
                      {cacheStats}
                    </Box>
                  )}
                </Grid>
              </Grid>
            </TabPanel>

            {/* ── GGG API ── */}
            <TabPanel value={tab} index={4}>
              <Alert severity="info" sx={{ mb: 2.5 }}>
                GGG OAuth credentials are required to pull build data directly from the Path of Exile API. 
                Register your application at developer.pathofexile.com.
              </Alert>
              <Grid container spacing={2.5}>
                <Grid item xs={12}>
                  <TextField
                    fullWidth
                    label="GGG Client ID"
                    value={local.gggClientId}
                    onChange={(e) => set('gggClientId', e.target.value)}
                    placeholder="your-client-id"
                  />
                </Grid>
                <Grid item xs={12}>
                  <TextField
                    fullWidth
                    label="GGG Client Secret"
                    type={showSecret ? 'text' : 'password'}
                    value={local.gggClientSecret}
                    onChange={(e) => set('gggClientSecret', e.target.value)}
                    placeholder="••••••••••••"
                    InputProps={{
                      endAdornment: (
                        <InputAdornment position="end">
                          <IconButton onClick={() => setShowSecret((s) => !s)} edge="end">
                            {showSecret ? <VisibilityOff /> : <Visibility />}
                          </IconButton>
                        </InputAdornment>
                      ),
                    }}
                    helperText="Stored locally in userData. Never transmitted except to GGG's OAuth endpoint."
                  />
                </Grid>
              </Grid>
            </TabPanel>
          </CardContent>
        </Card>
      </Box>
    </motion.div>
  )
}
