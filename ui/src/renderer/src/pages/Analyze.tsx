import { useState, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Box, Grid, Card, CardContent, Typography, Button, Stack, TextField,
  Chip, Slider, Alert,
  LinearProgress, Autocomplete, Divider, alpha, IconButton,
} from '@mui/material'
import { motion } from 'framer-motion'
import PlayArrowIcon from '@mui/icons-material/PlayArrow'
import StopIcon from '@mui/icons-material/Stop'
import CloseIcon from '@mui/icons-material/Close'
import TuneIcon from '@mui/icons-material/Tune'
import {
  ORACLE_GOLD, BG_RAISED, BORDER, TEXT_SECONDARY, BORDER_STRONG,
} from '@renderer/theme'
import { useAppStore } from '@renderer/store/appStore'
import type { AnalysisParams, MetricWeights } from '@shared/types'
import {
  POE1_CLASSES,
  POE1_SKILLS,
  POE1_SUPPORT_GEMS,
  POE1_BANDITS,
  POE1_PANTHEON_MAJORS,
  POE1_PANTHEON_MINORS,
  COMMON_LEAGUES,
  NOTABLE_UNIQUE_ITEMS,
} from '@shared/types'

const pageVariants = {
  initial: { opacity: 0, y: 10 },
  animate: { opacity: 1, y: 0 },
  exit:    { opacity: 0, y: -6 },
}

const WEIGHT_KEYS: { key: keyof MetricWeights; label: string; description: string }[] = [
  { key: 'survivability', label: 'Survivability', description: 'EHP, resistances, block/suppress' },
  { key: 'dps',           label: 'DPS',           description: 'Main skill / DoT damage output' },
  { key: 'speed',         label: 'Speed',         description: 'Movement speed, cast/attack rate' },
  { key: 'consistency',   label: 'Consistency',   description: 'Similarity to top-quartile consensus' },
]

function weightSum(w: MetricWeights): number {
  return Object.values(w).reduce((a, b) => a + b, 0)
}

export default function Analyze(): JSX.Element {
  const navigate = useNavigate()
  const { settings, isAnalyzing, progress, analysisError, startAnalysis, cancelAnalysis, clearResult } = useAppStore()

  const [league, setLeague]             = useState(settings.defaultLeague)
  const [charClass, setCharClass]       = useState(settings.defaultClass)
  const [skill, setSkill]               = useState(settings.defaultSkills[0] ?? '')
  const [supportGems, setSupportGems]   = useState<string[]>([...settings.defaultSupportGems])
  const [items, setItems]               = useState<string[]>([...settings.defaultItems])
  const [passives, setPassives]         = useState<string[]>([...settings.defaultPassives])
  const [atlas, setAtlas]               = useState<string[]>([...settings.defaultAtlas])
  const [itemOptions, setItemOptions]   = useState<string[]>([])
  const [bandit, setBandit]             = useState(settings.defaultBandit)
  const [pantheonMajor, setPantheonMajor] = useState(settings.defaultPantheonMajor)
  const [pantheonMinor, setPantheonMinor] = useState(settings.defaultPantheonMinor)
  const [search, setSearch]             = useState(settings.defaultSearch)
  const [weights, setWeights]           = useState<MetricWeights>({ ...settings.weights })

  // Sync defaults when settings load
  useEffect(() => {
    setLeague(settings.defaultLeague)
    setCharClass(settings.defaultClass)
    setSkill(settings.defaultSkills[0] ?? '')
    setSupportGems([...settings.defaultSupportGems])
    setItems([...settings.defaultItems])
    setPassives([...settings.defaultPassives])
    setAtlas([...settings.defaultAtlas])
    setBandit(settings.defaultBandit)
    setPantheonMajor(settings.defaultPantheonMajor)
    setPantheonMinor(settings.defaultPantheonMinor)
    setSearch(settings.defaultSearch)
    setWeights({ ...settings.weights })
  }, [settings])

  useEffect(() => {
    let active = true
    window.api.oracle.getFilterValues(league)
      .then((values) => {
        if (active) {
          // Merge poe.ninja dynamic list with known notable items, deduplicated
          const merged = Array.from(new Set([...NOTABLE_UNIQUE_ITEMS, ...values.items])).sort()
          setItemOptions(merged)
        }
      })
      .catch(() => {
        if (active) setItemOptions([...NOTABLE_UNIQUE_ITEMS])
      })
    return () => { active = false }
  }, [league])

  const sum = weightSum(weights)
  const weightsValid = Math.abs(sum - 1.0) < 0.02

  function handleSetWeight(key: keyof MetricWeights, val: number): void {
    setWeights((prev) => ({ ...prev, [key]: val }))
  }

  const analysisStarted = useRef(false)

  async function handleRun(): Promise<void> {
    clearResult()
    analysisStarted.current = true
    const params: AnalysisParams = {
      league,
      characterClass: charClass,
      skills: skill ? [skill] : [],
      supportGems,
      items,
      passives,
      atlas,
      bandit,
      pantheonMajor,
      pantheonMinor,
      search,
      weights: weightsValid ? weights : settings.weights,
    }
    await startAnalysis(params)
  }

  // Navigate to results only when THIS component triggered the analysis
  const result = useAppStore((s) => s.result)
  useEffect(() => {
    if (result && !isAnalyzing && analysisStarted.current) {
      analysisStarted.current = false
      navigate('/results')
    }
  }, [result, isAnalyzing])

  return (
    <motion.div variants={pageVariants} initial="initial" animate="animate" exit="exit" transition={{ duration: 0.2 }}>
      <Box>
        {/* Header */}
        <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 3 }}>
          <Box>
            <Typography variant="h5">Analyze Builds</Typography>
            <Typography variant="body2" color="text.secondary">
              Configure filters and scoring weights, then run analysis
            </Typography>
          </Box>
        </Stack>

        {analysisError && !isAnalyzing && (
          <Alert severity="error" sx={{ mb: 2 }}>{analysisError}</Alert>
        )}

        {isAnalyzing && progress && (
          <Card sx={{ mb: 2 }}>
            <CardContent sx={{ py: 1.5, px: 2.5 }}>
              <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 1 }}>
                <Typography variant="body2" fontWeight={600}>{progress.stage}</Typography>
                <Typography variant="caption" color="text.secondary">
                  {progress.current} / {progress.total}
                </Typography>
              </Stack>
              <LinearProgress variant="determinate" value={(progress.current / progress.total) * 100} />
            </CardContent>
          </Card>
        )}

        <Grid container spacing={2.5}>
          {/* Left column — filters */}
          <Grid item xs={12} lg={6}>
            <Card>
              <CardContent sx={{ p: 0 }}>
                <Stack
                  direction="row" alignItems="center" gap={1}
                  sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}
                >
                  <TuneIcon sx={{ color: ORACLE_GOLD, fontSize: 18 }} />
                  <Typography variant="subtitle1">Filters</Typography>
                </Stack>
                <Box sx={{ p: 2.5 }}>
                  <Grid container spacing={2}>
                    {/* League */}
                    <Grid item xs={12} sm={6}>
                      <Autocomplete
                        freeSolo
                        options={COMMON_LEAGUES}
                        value={league}
                        onInputChange={(_, v) => setLeague(v)}
                        renderInput={(params) => (
                          <TextField {...params} label="League" placeholder="e.g. Mirage" />
                        )}
                        size="small"
                      />
                    </Grid>

                    {/* Class */}
                    <Grid item xs={12} sm={6}>
                      <Autocomplete
                        options={POE1_CLASSES}
                        value={charClass}
                        onChange={(_, v) => setCharClass(v ?? '')}
                        renderInput={(params) => (
                          <TextField {...params} label="Class / Ascendancy" />
                        )}
                        size="small"
                      />
                    </Grid>

                    {/* Skills */}
                    <Grid item xs={12}>
                      <Autocomplete
                        options={POE1_SKILLS}
                        value={skill || null}
                        onChange={(_, v) => setSkill(v ?? '')}
                        renderInput={(params) => (
                          <TextField {...params} label="Skill Filter" placeholder="Select or type a skill…" />
                        )}
                        size="small"
                        clearOnEscape
                      />
                    </Grid>

                    {/* Support Gems */}
                    <Grid item xs={12}>
                      <Autocomplete
                        multiple
                        freeSolo
                        options={POE1_SUPPORT_GEMS}
                        value={supportGems}
                        onChange={(_, v) => setSupportGems(v as string[])}
                        renderInput={(params) => (
                          <TextField {...params} label="Support Gems" placeholder="Select or type support gems…" />
                        )}
                        size="small"
                        clearOnEscape
                      />
                    </Grid>

                    {/* Items */}
                    <Grid item xs={12}>
                      <Autocomplete
                        multiple
                        freeSolo
                        options={itemOptions}
                        value={items}
                        onChange={(_, v) => setItems(v as string[])}
                        renderInput={(params) => (
                          <TextField {...params} label="Item Filter" placeholder="Type item names…" />
                        )}
                        size="small"
                        clearOnEscape
                      />
                    </Grid>

                    {/* Passive / Atlas */}
                    <Grid item xs={12} sm={6}>
                      <Autocomplete
                        multiple
                        freeSolo
                        options={[]}
                        value={passives}
                        onChange={(_, v) => setPassives(v as string[])}
                        renderInput={(params) => (
                          <TextField {...params} label="Passive Filters" placeholder="Type passive node names…" />
                        )}
                        size="small"
                        clearOnEscape
                      />
                    </Grid>
                    <Grid item xs={12} sm={6}>
                      <Autocomplete
                        multiple
                        freeSolo
                        options={[]}
                        value={atlas}
                        onChange={(_, v) => setAtlas(v as string[])}
                        renderInput={(params) => (
                          <TextField {...params} label="Atlas Filters" placeholder="Type atlas nodes…" />
                        )}
                        size="small"
                        clearOnEscape
                      />
                    </Grid>

                    {/* Bandit / Pantheon */}
                    <Grid item xs={12} sm={6}>
                      <Autocomplete
                        options={POE1_BANDITS}
                        value={bandit || null}
                        onChange={(_, v) => setBandit(v ?? '')}
                        renderInput={(params) => (
                          <TextField {...params} label="Bandit" placeholder="Select bandit…" />
                        )}
                        size="small"
                        clearOnEscape
                      />
                    </Grid>
                    <Grid item xs={12} sm={6}>
                      <Autocomplete
                        options={POE1_PANTHEON_MAJORS}
                        value={pantheonMajor || null}
                        onChange={(_, v) => setPantheonMajor(v ?? '')}
                        renderInput={(params) => (
                          <TextField {...params} label="Pantheon Major" placeholder="Select major deity…" />
                        )}
                        size="small"
                        clearOnEscape
                      />
                    </Grid>
                    <Grid item xs={12} sm={6}>
                      <Autocomplete
                        options={POE1_PANTHEON_MINORS}
                        value={pantheonMinor || null}
                        onChange={(_, v) => setPantheonMinor(v ?? '')}
                        renderInput={(params) => (
                          <TextField {...params} label="Pantheon Minor" placeholder="Select minor deity…" />
                        )}
                        size="small"
                        clearOnEscape
                      />
                    </Grid>

                    {/* Raw search */}
                    <Grid item xs={12}>
                      <TextField
                        label="PoE.ninja search"
                        placeholder="Optional raw search string"
                        value={search}
                        onChange={(evt) => setSearch(evt.target.value)}
                        fullWidth
                        size="small"
                      />
                    </Grid>


                  </Grid>
                </Box>
              </CardContent>
            </Card>
          </Grid>

          {/* Right column — weights */}
          <Grid item xs={12} lg={6}>
            <Card>
              <CardContent sx={{ p: 0 }}>
                <Stack
                  direction="row" alignItems="center" justifyContent="space-between"
                  sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}
                >
                  <Typography variant="subtitle1">Metric Weights</Typography>
                  <Chip
                    label={`Sum: ${sum.toFixed(2)}`}
                    size="small"
                    sx={{
                      backgroundColor: weightsValid ? alpha('#3FB950', 0.12) : alpha('#F85149', 0.12),
                      color: weightsValid ? '#3FB950' : '#F85149',
                      border: `1px solid ${weightsValid ? alpha('#3FB950', 0.3) : alpha('#F85149', 0.3)}`,
                    }}
                  />
                </Stack>
                <Box sx={{ p: 2.5 }}>
                  <Stack gap={2}>
                    {WEIGHT_KEYS.map(({ key, label, description }) => (
                      <Box key={key}>
                        <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 0.5 }}>
                          <Box>
                            <Typography variant="body2" fontWeight={600}>{label}</Typography>
                            <Typography variant="caption" color="text.secondary">{description}</Typography>
                          </Box>
                          <Typography variant="body2" fontWeight={700} sx={{ color: ORACLE_GOLD, minWidth: 36, textAlign: 'right' }}>
                            {(weights[key] * 100).toFixed(0)}%
                          </Typography>
                        </Stack>
                        <Slider
                          value={weights[key]}
                          onChange={(_, v) => handleSetWeight(key, v as number)}
                          min={0}
                          max={1}
                          step={0.05}
                          size="small"
                        />
                      </Box>
                    ))}
                  </Stack>
                  {!weightsValid && (
                    <Alert severity="warning" sx={{ mt: 1.5, py: 0 }}>
                      Weights should sum to 1.0 (currently {sum.toFixed(2)}). Saved defaults will be used.
                    </Alert>
                  )}
                </Box>
              </CardContent>
            </Card>
          </Grid>
        </Grid>

        {/* Run/Cancel */}
        <Stack direction="row" gap={1.5} sx={{ mt: 3 }} justifyContent="flex-end">
          {isAnalyzing && (
            <Button
              variant="outlined"
              color="error"
              startIcon={<StopIcon />}
              onClick={cancelAnalysis}
            >
              Cancel
            </Button>
          )}
          <Button
            variant="contained"
            size="large"
            startIcon={isAnalyzing ? undefined : <PlayArrowIcon />}
            disabled={isAnalyzing || !league || !charClass}
            onClick={handleRun}
            sx={{ minWidth: 160 }}
          >
            {isAnalyzing ? 'Running…' : 'Run Analysis'}
          </Button>
        </Stack>
      </Box>
    </motion.div>
  )
}
