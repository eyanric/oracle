import { useState, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Box, Card, CardContent, Typography, Stack, Button, TextField,
  Table, TableHead, TableBody, TableRow, TableCell, TableContainer,
  TableSortLabel, Chip, Tooltip, LinearProgress, IconButton, alpha,
} from '@mui/material'
import { motion } from 'framer-motion'
import AutoAwesomeIcon from '@mui/icons-material/AutoAwesome'
import OpenInNewIcon from '@mui/icons-material/OpenInNew'
import ShieldIcon from '@mui/icons-material/Shield'
import FlashOnIcon from '@mui/icons-material/FlashOn'
import SearchIcon from '@mui/icons-material/Search'
import {
  ORACLE_GOLD, TEXT_SECONDARY, BG_RAISED, BORDER, scoreColor, scoreTier,
} from '@renderer/theme'
import { useAppStore } from '@renderer/store/appStore'
import type { BuildResult } from '@shared/types'

const pageVariants = {
  initial: { opacity: 0, y: 10 },
  animate: { opacity: 1, y: 0 },
  exit:    { opacity: 0, y: -6 },
}

type SortKey = 'score' | 'ehp' | 'dps' | 'level' | 'rank'
type SortDir = 'asc' | 'desc'

function ScoreBar({ value, color }: { value: number; color: string }): JSX.Element {
  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.75, minWidth: 80 }}>
      <LinearProgress
        variant="determinate"
        value={value * 100}
        sx={{
          flex: 1, height: 4, borderRadius: 2,
          backgroundColor: alpha(color, 0.15),
          '& .MuiLinearProgress-bar': { backgroundColor: color },
        }}
      />
      <Typography variant="caption" sx={{ color, fontWeight: 700, minWidth: 36 }}>
        {value.toFixed(3)}
      </Typography>
    </Box>
  )
}

function DimensionBars({ s }: { s: BuildResult['score'] }): JSX.Element {
  const dims = [
    { key: 'survivability', color: '#5B9BD5' },
    { key: 'dps',           color: '#D29922' },
    { key: 'speed',         color: '#3FB950' },
  ] as const

  return (
    <Stack gap={0.25}>
      {dims.map(({ key, color }) => (
        <Box key={key} sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
          <Typography sx={{ width: 16, fontSize: '0.6rem', color: TEXT_SECONDARY, textTransform: 'uppercase' }}>
            {key[0]}
          </Typography>
          <LinearProgress
            variant="determinate"
            value={s[key] * 100}
            sx={{
              width: 60, height: 3, borderRadius: 2,
              backgroundColor: alpha(color, 0.1),
              '& .MuiLinearProgress-bar': { backgroundColor: color },
            }}
          />
        </Box>
      ))}
    </Stack>
  )
}

export default function Results(): JSX.Element {
  const navigate = useNavigate()
  const { result } = useAppStore()
  const [sortKey, setSortKey] = useState<SortKey>('score')
  const [sortDir, setSortDir] = useState<SortDir>('desc')
  const [search, setSearch] = useState('')

  const builds = result?.leaderboard ?? []

  const sorted = useMemo(() => {
    const filtered = search
      ? builds.filter(
          (b) =>
            b.character.toLowerCase().includes(search.toLowerCase()) ||
            b.account.toLowerCase().includes(search.toLowerCase()) ||
            (b.main_skill ?? '').toLowerCase().includes(search.toLowerCase()),
        )
      : builds

    return [...filtered].sort((a, b) => {
      let va = 0, vb = 0
      switch (sortKey) {
        case 'score': va = a.score.total; vb = b.score.total; break
        case 'ehp':   va = a.effective_hp ?? 0; vb = b.effective_hp ?? 0; break
        case 'dps':   va = a.dps ?? 0; vb = b.dps ?? 0; break
        case 'level': va = a.level; vb = b.level; break
        case 'rank':  va = a.rank; vb = b.rank; break
      }
      return sortDir === 'desc' ? vb - va : va - vb
    })
  }, [builds, sortKey, sortDir, search])

  function toggleSort(key: SortKey): void {
    if (sortKey === key) setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'))
    else { setSortKey(key); setSortDir('desc') }
  }

  function SortLabel({ sortId, label }: { sortId: SortKey; label: string }): JSX.Element {
    return (
      <TableSortLabel
        active={sortKey === sortId}
        direction={sortKey === sortId ? sortDir : 'desc'}
        onClick={() => toggleSort(sortId)}
      >
        {label}
      </TableSortLabel>
    )
  }

  if (!result) {
    return (
      <motion.div variants={pageVariants} initial="initial" animate="animate" exit="exit" transition={{ duration: 0.2 }}>
        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '60vh', flexDirection: 'column', gap: 2 }}>
          <AutoAwesomeIcon sx={{ fontSize: 56, color: TEXT_SECONDARY }} />
          <Typography variant="h6" color="text.secondary">No analysis loaded</Typography>
          <Button variant="contained" onClick={() => navigate('/analyze')}>Run Analysis</Button>
        </Box>
      </motion.div>
    )
  }

  return (
    <motion.div variants={pageVariants} initial="initial" animate="animate" exit="exit" transition={{ duration: 0.2 }}>
      <Box>
        {/* Header */}
        <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 3 }}>
          <Box>
            <Typography variant="h5">Leaderboard</Typography>
            <Typography variant="body2" color="text.secondary">
              {builds.length} builds · sorted by {sortKey}
            </Typography>
          </Box>
          <Stack direction="row" gap={1}>
            <Button variant="outlined" size="small" onClick={() => navigate('/optimal')} startIcon={<AutoAwesomeIcon />}>
              Optimal Build
            </Button>
          </Stack>
        </Stack>

        <Card>
          <CardContent sx={{ p: 0 }}>
            {/* Search bar */}
            <Box sx={{ px: 2, py: 1.5, borderBottom: `1px solid ${BORDER}` }}>
              <TextField
                size="small"
                placeholder="Search character, account, or skill…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                InputProps={{
                  startAdornment: <SearchIcon sx={{ color: TEXT_SECONDARY, mr: 1, fontSize: 18 }} />,
                }}
                sx={{ width: 340 }}
              />
            </Box>

            <TableContainer>
              <Table size="small" stickyHeader>
                <TableHead>
                  <TableRow>
                    <TableCell sx={{ width: 44 }}>#</TableCell>
                    <TableCell>Character</TableCell>
                    <TableCell>Account</TableCell>
                    <TableCell><SortLabel sortId="level" label="Lvl" /></TableCell>
                    <TableCell><SortLabel sortId="score" label="Score" /></TableCell>
                    <TableCell>Breakdown</TableCell>
                    <TableCell>Skill</TableCell>
                    <TableCell><SortLabel sortId="ehp" label="EHP" /></TableCell>
                    <TableCell><SortLabel sortId="dps" label="DPS" /></TableCell>
                    <TableCell sx={{ width: 40 }}></TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {sorted.map((b, i) => {
                    const color = scoreColor(b.score.total)
                    return (
                      <TableRow key={b.character} hover>
                        <TableCell>
                          <Typography variant="caption" sx={{ color: TEXT_SECONDARY, fontWeight: 700 }}>
                            {i + 1}
                          </Typography>
                        </TableCell>
                        <TableCell>
                          <Stack direction="row" alignItems="center" gap={0.75}>
                            <Typography variant="body2" fontWeight={600}>{b.character}</Typography>
                            <Chip
                              label={scoreTier(b.score.total)}
                              size="small"
                              sx={{
                                height: 16,
                                fontSize: '0.62rem',
                                fontWeight: 700,
                                backgroundColor: alpha(color, 0.14),
                                color,
                                border: `1px solid ${alpha(color, 0.3)}`,
                              }}
                            />
                          </Stack>
                        </TableCell>
                        <TableCell>
                          <Typography variant="caption" color="text.secondary">{b.account}</Typography>
                        </TableCell>
                        <TableCell>
                          <Typography variant="body2">{b.level}</Typography>
                        </TableCell>
                        <TableCell>
                          <ScoreBar value={b.score.total} color={color} />
                        </TableCell>
                        <TableCell>
                          <DimensionBars s={b.score} />
                        </TableCell>
                        <TableCell>
                          {b.main_skill ? (
                            <Chip label={b.main_skill} size="small" sx={{ fontSize: '0.68rem', height: 20 }} />
                          ) : (
                            <Typography variant="caption" color="text.secondary">—</Typography>
                          )}
                        </TableCell>
                        <TableCell>
                          <Stack direction="row" alignItems="center" gap={0.5}>
                            <ShieldIcon sx={{ fontSize: 12, color: '#5B9BD5' }} />
                            <Typography variant="caption">
                              {b.effective_hp ? `${(b.effective_hp / 1000).toFixed(1)}k` : '\u2014'}
                            </Typography>
                          </Stack>
                        </TableCell>
                        <TableCell>
                          <Typography variant="caption">
                            {b.dps ? `${(b.dps / 1_000_000).toFixed(1)}M` : '\u2014'}
                          </Typography>
                        </TableCell>
                        <TableCell>
                          <Tooltip title={b.ninja_url ? 'View on poe.ninja' : 'No link available'}>
                            <span>
                              <IconButton
                                size="small"
                                disabled={!b.ninja_url}
                                onClick={() => b.ninja_url && window.api.shell.openExternal(b.ninja_url)}
                                sx={{ opacity: b.ninja_url ? 0.5 : 0.2, '&:hover': { opacity: 1 } }}
                              >
                                <OpenInNewIcon sx={{ fontSize: 12 }} />
                              </IconButton>
                            </span>
                          </Tooltip>
                        </TableCell>
                      </TableRow>
                    )
                  })}
                </TableBody>
              </Table>
            </TableContainer>

            <Box sx={{ px: 2, py: 1, borderTop: `1px solid ${BORDER}` }}>
              <Typography variant="caption" color="text.secondary">
                Showing {sorted.length} of {builds.length} builds
              </Typography>
            </Box>
          </CardContent>
        </Card>
      </Box>
    </motion.div>
  )
}
