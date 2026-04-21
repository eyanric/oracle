import { useNavigate } from 'react-router-dom'
import {
  Box, Grid, Card, CardContent, Typography, Button, Stack, Chip,
  List, ListItem, alpha, LinearProgress, Divider,
} from '@mui/material'
import { motion } from 'framer-motion'
import PlayArrowIcon from '@mui/icons-material/PlayArrow'
import LeaderboardIcon from '@mui/icons-material/Leaderboard'
import AutoAwesomeIcon from '@mui/icons-material/AutoAwesome'
import ShieldIcon from '@mui/icons-material/Shield'
import FlashOnIcon from '@mui/icons-material/FlashOn'
import GroupIcon from '@mui/icons-material/Group'
import CheckCircleIcon from '@mui/icons-material/CheckCircle'
import ErrorIcon from '@mui/icons-material/Error'
import InfoIcon from '@mui/icons-material/Info'
import WarningIcon from '@mui/icons-material/Warning'
import {
  ORACLE_GOLD, BG_RAISED, BORDER, TEXT_SECONDARY, ORACLE_BLUE,
  scoreColor, scoreTier,
} from '@renderer/theme'
import { useAppStore } from '@renderer/store/appStore'
import type { LogEntry } from '@shared/types'

const pageVariants = {
  initial: { opacity: 0, y: 10 },
  animate: { opacity: 1, y: 0 },
  exit:    { opacity: 0, y: -6 },
}

interface StatCardProps {
  label: string
  value: string | number
  sub?: string
  icon: JSX.Element
  color: string
}

function StatCard({ label, value, sub, icon, color }: StatCardProps): JSX.Element {
  return (
    <Card sx={{ position: 'relative', overflow: 'hidden' }}>
      <CardContent sx={{ p: 2.5 }}>
        <Stack direction="row" alignItems="flex-start" justifyContent="space-between">
          <Box>
            <Typography
              variant="caption"
              sx={{ color: TEXT_SECONDARY, fontWeight: 700, letterSpacing: '0.07em', textTransform: 'uppercase' }}
            >
              {label}
            </Typography>
            <Typography variant="h5" sx={{ mt: 0.5, fontWeight: 700 }}>
              {value}
            </Typography>
            {sub && (
              <Typography variant="caption" sx={{ color: TEXT_SECONDARY }}>
                {sub}
              </Typography>
            )}
          </Box>
          <Box
            sx={{
              width: 44,
              height: 44,
              borderRadius: 2,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: alpha(color, 0.15),
              color,
            }}
          >
            {icon}
          </Box>
        </Stack>
      </CardContent>
      {/* Gold accent bottom strip */}
      <Box
        sx={{
          position: 'absolute',
          bottom: 0,
          left: 0,
          right: 0,
          height: 2,
          background: `linear-gradient(90deg, ${alpha(color, 0.6)}, transparent)`,
        }}
      />
    </Card>
  )
}

function logLevelIcon(level: LogEntry['level']): JSX.Element {
  const sz = { fontSize: 14 }
  if (level === 'error')   return <ErrorIcon   sx={{ ...sz, color: '#F85149' }} />
  if (level === 'warn')    return <WarningIcon  sx={{ ...sz, color: '#D29922' }} />
  if (level === 'success') return <CheckCircleIcon sx={{ ...sz, color: '#3FB950' }} />
  if (level === 'debug')   return <InfoIcon     sx={{ ...sz, color: TEXT_SECONDARY }} />
  return <InfoIcon sx={{ ...sz, color: ORACLE_BLUE }} />
}

export default function Dashboard(): JSX.Element {
  const navigate = useNavigate()
  const { result, logs, isAnalyzing, progress, lastParams } = useAppStore()

  const topBuild = result?.leaderboard[0]
  const pop      = result?.population

  // stat card values
  const totalBuilds  = result?.leaderboard.length ?? '—'
  const topScore     = topBuild ? topBuild.score.total.toFixed(3) : '—'
  const topScoreSub  = topBuild ? `${topBuild.character} · ${scoreTier(topBuild.score.total)} tier` : 'No analysis yet'
  const meanEhp      = pop?.mean_ehp ? `${(pop.mean_ehp / 1000).toFixed(1)}k` : '—'
  const mainSkill    = result?.optimal.main_skill ?? '—'

  return (
    <motion.div variants={pageVariants} initial="initial" animate="animate" exit="exit" transition={{ duration: 0.2 }}>
      <Box>
        {/* Header */}
        <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 3 }}>
          <Box>
            <Typography variant="h5">Dashboard</Typography>
            <Typography variant="body2" color="text.secondary">
              {result
                ? `Last analysis: ${lastParams?.league ?? ''} ${lastParams?.characterClass ?? ''} · ${lastParams?.skills?.join(', ') ?? ''}`
                : 'No analysis loaded — run one to get started'}
            </Typography>
          </Box>
          <Stack direction="row" gap={1}>
            {result && (
              <Button
                variant="outlined"
                size="small"
                startIcon={<LeaderboardIcon />}
                onClick={() => navigate('/results')}
              >
                View Leaderboard
              </Button>
            )}
            <Button
              variant="contained"
              startIcon={<PlayArrowIcon />}
              onClick={() => navigate('/analyze')}
              disabled={isAnalyzing}
            >
              {isAnalyzing ? 'Analyzing…' : 'New Analysis'}
            </Button>
          </Stack>
        </Stack>

        {/* Progress bar */}
        {isAnalyzing && progress && (
          <Card sx={{ mb: 3, p: 2 }}>
            <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 1 }}>
              <Typography variant="body2" fontWeight={600}>{progress.stage}</Typography>
              <Typography variant="caption" color="text.secondary">
                {progress.current}/{progress.total}
              </Typography>
            </Stack>
            <LinearProgress
              variant="determinate"
              value={(progress.current / progress.total) * 100}
            />
          </Card>
        )}

        {/* Stat cards */}
        <Grid container spacing={2} sx={{ mb: 3 }}>
          <Grid item xs={12} sm={6} lg={3}>
            <StatCard
              label="Builds Analyzed"
              value={totalBuilds}
              sub={pop ? `${pop.count} total population` : undefined}
              icon={<GroupIcon />}
              color={ORACLE_BLUE}
            />
          </Grid>
          <Grid item xs={12} sm={6} lg={3}>
            <StatCard
              label="Top Score"
              value={topScore}
              sub={topScoreSub}
              icon={<LeaderboardIcon />}
              color={ORACLE_GOLD}
            />
          </Grid>
          <Grid item xs={12} sm={6} lg={3}>
            <StatCard
              label="Mean EHP"
              value={meanEhp}
              sub={pop ? 'effective hit pool' : undefined}
              icon={<ShieldIcon />}
              color="#5B9BD5"
            />
          </Grid>
          <Grid item xs={12} sm={6} lg={3}>
            <StatCard
              label="Consensus Skill"
              value={mainSkill}
              sub={
                result?.population.top_skills[0]
                  ? `${(result.population.top_skills[0][1] * 100).toFixed(0)}% adoption`
                  : undefined
              }
              icon={<FlashOnIcon />}
              color="#D29922"
            />
          </Grid>
        </Grid>

        <Grid container spacing={2}>
          {/* Top builds preview */}
          <Grid item xs={12} md={7}>
            <Card>
              <CardContent sx={{ p: 0 }}>
                <Stack
                  direction="row"
                  alignItems="center"
                  justifyContent="space-between"
                  sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}
                >
                  <Typography variant="subtitle1">Top Builds</Typography>
                  {result && (
                    <Button size="small" variant="text" onClick={() => navigate('/results')}>
                      View all →
                    </Button>
                  )}
                </Stack>

                {!result ? (
                  <Box sx={{ py: 5, textAlign: 'center' }}>
                    <AutoAwesomeIcon sx={{ color: TEXT_SECONDARY, fontSize: 40, mb: 1 }} />
                    <Typography color="text.secondary" variant="body2">
                      Run an analysis to see results here
                    </Typography>
                    <Button
                      variant="outlined"
                      size="small"
                      sx={{ mt: 2 }}
                      onClick={() => navigate('/analyze')}
                    >
                      Go to Analyze
                    </Button>
                  </Box>
                ) : (
                  <List disablePadding>
                    {result.leaderboard.slice(0, 8).map((b, i) => {
                      const sc = b.score.total
                      const color = scoreColor(sc)
                      return (
                        <Box key={b.character}>
                          <ListItem
                            sx={{
                              px: 2.5,
                              py: 1,
                              '&:hover': { backgroundColor: alpha(ORACLE_GOLD, 0.04) },
                            }}
                          >
                            <Typography
                              sx={{
                                width: 28,
                                color: TEXT_SECONDARY,
                                fontSize: '0.78rem',
                                fontWeight: 700,
                              }}
                            >
                              #{i + 1}
                            </Typography>
                            <Box sx={{ flex: 1, ml: 1 }}>
                              <Stack direction="row" alignItems="center" gap={0.75}>
                                <Typography variant="body2" fontWeight={600}>
                                  {b.character}
                                </Typography>
                                <Typography variant="caption" color="text.secondary">
                                  Lv{b.level}
                                </Typography>
                                {b.main_skill && (
                                  <Chip label={b.main_skill} size="small" sx={{ fontSize: '0.68rem', height: 18 }} />
                                )}
                              </Stack>
                              <Typography variant="caption" color="text.secondary">
                                {b.account}
                              </Typography>
                            </Box>
                            <Stack alignItems="flex-end" gap={0.25}>
                              <Typography
                                variant="body2"
                                fontWeight={700}
                                sx={{ color }}
                              >
                                {sc.toFixed(3)}
                              </Typography>
                              <Chip
                                label={scoreTier(sc)}
                                size="small"
                                sx={{
                                  fontSize: '0.65rem',
                                  height: 16,
                                  backgroundColor: alpha(color, 0.15),
                                  color,
                                  border: `1px solid ${alpha(color, 0.3)}`,
                                }}
                              />
                            </Stack>
                          </ListItem>
                          {i < 7 && <Divider sx={{ mx: 2.5 }} />}
                        </Box>
                      )
                    })}
                  </List>
                )}
              </CardContent>
            </Card>
          </Grid>

          {/* Log feed */}
          <Grid item xs={12} md={5}>
            <Card sx={{ height: '100%' }}>
              <CardContent sx={{ p: 0, height: '100%', display: 'flex', flexDirection: 'column' }}>
                <Stack
                  direction="row"
                  alignItems="center"
                  justifyContent="space-between"
                  sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}
                >
                  <Typography variant="subtitle1">Activity Log</Typography>
                  <Typography variant="caption" color="text.secondary">
                    {logs.length} entries
                  </Typography>
                </Stack>

                <Box
                  sx={{
                    flex: 1,
                    overflowY: 'auto',
                    maxHeight: 340,
                    px: 1.5,
                    py: 1,
                  }}
                >
                  {logs.length === 0 ? (
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 2, textAlign: 'center' }}>
                      No activity yet
                    </Typography>
                  ) : (
                    logs.slice(0, 50).map((entry) => (
                      <Stack
                        key={entry.id}
                        direction="row"
                        alignItems="flex-start"
                        gap={0.75}
                        sx={{ mb: 0.5, py: 0.25 }}
                      >
                        <Box sx={{ mt: 0.2, flexShrink: 0 }}>{logLevelIcon(entry.level)}</Box>
                        <Box sx={{ flex: 1, minWidth: 0 }}>
                          <Typography
                            variant="caption"
                            sx={{
                              fontFamily: 'monospace',
                              fontSize: '0.7rem',
                              color: entry.level === 'error' ? '#F85149'
                                   : entry.level === 'success' ? '#3FB950'
                                   : entry.level === 'warn' ? '#D29922'
                                   : TEXT_SECONDARY,
                              wordBreak: 'break-word',
                            }}
                          >
                            <span style={{ color: '#484F58', marginRight: 6 }}>{entry.timestamp}</span>
                            {entry.message}
                          </Typography>
                        </Box>
                      </Stack>
                    ))
                  )}
                </Box>
              </CardContent>
            </Card>
          </Grid>
        </Grid>
      </Box>
    </motion.div>
  )
}
