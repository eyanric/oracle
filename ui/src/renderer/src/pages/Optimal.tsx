import { useNavigate } from 'react-router-dom'
import {
  Box, Card, CardContent, Typography, Stack, Button, Chip, Grid,
  Divider, Tooltip, alpha, LinearProgress,
} from '@mui/material'
import { motion } from 'framer-motion'
import AutoAwesomeIcon from '@mui/icons-material/AutoAwesome'
import ShieldIcon from '@mui/icons-material/Shield'
import FlashOnIcon from '@mui/icons-material/FlashOn'
import BuildIcon from '@mui/icons-material/Build'
import FormatListNumberedIcon from '@mui/icons-material/FormatListNumbered'
import CheckCircleIcon from '@mui/icons-material/CheckCircle'
import {
  ORACLE_GOLD, ORACLE_GOLD_L, ORACLE_BLUE, BG_RAISED, BORDER,
  TEXT_SECONDARY, TEXT_PRIMARY,
} from '@renderer/theme'
import { useAppStore } from '@renderer/store/appStore'
import type { OptimalBuildData } from '@shared/types'
import { ITEM_SLOTS } from '@shared/types'

const pageVariants = {
  initial: { opacity: 0, y: 10 },
  animate: { opacity: 1, y: 0 },
  exit:    { opacity: 0, y: -6 },
}

const SLOT_LABELS: Record<string, string> = {
  helm: 'Helmet', body: 'Body Armour', gloves: 'Gloves', boots: 'Boots',
  weapon: 'Weapon', offhand: 'Off-hand',
  ring1: 'Ring 1', ring2: 'Ring 2', amulet: 'Amulet', belt: 'Belt',
  flask1: 'Flask 1', flask2: 'Flask 2', flask3: 'Flask 3', flask4: 'Flask 4', flask5: 'Flask 5',
}

interface StatRowProps {
  icon: JSX.Element
  label: string
  value: string
  sub?: string
}

function StatRow({ icon, label, value, sub }: StatRowProps): JSX.Element {
  return (
    <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ py: 1 }}>
      <Stack direction="row" alignItems="center" gap={1}>
        <Box sx={{ color: TEXT_SECONDARY }}>{icon}</Box>
        <Box>
          <Typography variant="body2" fontWeight={600}>{label}</Typography>
          {sub && <Typography variant="caption" color="text.secondary">{sub}</Typography>}
        </Box>
      </Stack>
      <Typography variant="body2" fontWeight={700}>{value}</Typography>
    </Stack>
  )
}

function ItemCard({ slot, name, adoption }: { slot: string; name: string; adoption: number }): JSX.Element {
  return (
    <Box
      sx={{
        p: 1.5,
        borderRadius: 1.5,
        border: `1px solid ${BORDER}`,
        backgroundColor: BG_RAISED,
        transition: 'all 0.15s',
        '&:hover': {
          borderColor: alpha(ORACLE_GOLD, 0.35),
          backgroundColor: alpha(ORACLE_GOLD, 0.04),
        },
      }}
    >
      <Typography variant="caption" sx={{ color: TEXT_SECONDARY, display: 'block', mb: 0.25, fontSize: '0.65rem' }}>
        {SLOT_LABELS[slot] ?? slot}
      </Typography>
      <Typography variant="body2" fontWeight={600} sx={{ color: ORACLE_GOLD_L }}>
        {name}
      </Typography>
      <Stack direction="row" alignItems="center" gap={0.5} sx={{ mt: 0.5 }}>
        <LinearProgress
          variant="determinate"
          value={adoption * 100}
          sx={{
            flex: 1, height: 3, borderRadius: 2,
            backgroundColor: alpha(ORACLE_GOLD, 0.12),
            '& .MuiLinearProgress-bar': { backgroundColor: ORACLE_GOLD },
          }}
        />
        <Typography variant="caption" sx={{ color: ORACLE_GOLD, fontWeight: 700, fontSize: '0.65rem' }}>
          {(adoption * 100).toFixed(0)}%
        </Typography>
      </Stack>
    </Box>
  )
}

export default function Optimal(): JSX.Element {
  const navigate = useNavigate()
  const { result, lastParams } = useAppStore()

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

  const { optimal, population } = result
  const surv = optimal.expected_survivability
  const dps  = optimal.expected_dps

  const itemEntries = Object.entries(optimal.items_by_slot)
  const craftEntries = Object.entries(optimal.craft_priorities ?? {})
  const uniqueItemSlots = Object.entries(population.top_unique_item_mods_by_slot ?? {})
  const selectedFilters = new Set((lastParams?.items ?? []).map((name) => name.toLowerCase()))
  const filteredUniqueItemSlots = selectedFilters.size > 0
    ? uniqueItemSlots
        .map(([slot, items]) => [
          slot,
          items.filter((item) => selectedFilters.has(item.item_name.toLowerCase())),
        ] as const)
        .filter(([, items]) => items.length > 0)
    : []
  const flaskItemSlots = filteredUniqueItemSlots.filter(([slot]) => slot.startsWith('flask'))
  const otherUniqueItemSlots = filteredUniqueItemSlots.filter(([slot]) => !slot.startsWith('flask'))
  const topFlaskTypes = population.top_flask_types ?? []

  return (
    <motion.div variants={pageVariants} initial="initial" animate="animate" exit="exit" transition={{ duration: 0.2 }}>
      <Box>
        {/* Header */}
        <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 3 }}>
          <Box>
            <Typography variant="h5">Optimal Build</Typography>
            <Typography variant="body2" color="text.secondary">
              Synthesized from {optimal.based_on_builds} top-performing builds
            </Typography>
          </Box>
          <Button variant="outlined" size="small" onClick={() => navigate('/results')} startIcon={<FormatListNumberedIcon />}>
            View Leaderboard
          </Button>
        </Stack>

        <Grid container spacing={2.5}>
          {/* Hero card — main skill */}
          <Grid item xs={12}>
            <Card
              sx={{
                background: `linear-gradient(135deg, ${alpha(ORACLE_GOLD, 0.08)} 0%, transparent 60%)`,
                borderColor: alpha(ORACLE_GOLD, 0.2),
              }}
            >
              <CardContent sx={{ p: 3 }}>
                <Stack direction="row" alignItems="center" justifyContent="space-between" flexWrap="wrap" gap={2}>
                  <Box>
                    <Typography variant="caption" sx={{ color: TEXT_SECONDARY, letterSpacing: '0.1em', textTransform: 'uppercase' }}>
                      Consensus Main Skill
                    </Typography>
                    <Typography variant="h4" sx={{ color: ORACLE_GOLD, mt: 0.25 }}>
                      {optimal.main_skill || '—'}
                    </Typography>
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
                      Based on {optimal.based_on_builds} top-quartile builds ·
                      {' '}{optimal.passive_nodes_count} consensus passive nodes
                    </Typography>
                  </Box>
                  <Box>
                    <Typography variant="caption" sx={{ color: TEXT_SECONDARY, display: 'block', mb: 1 }}>
                      Support Gems
                    </Typography>
                    <Stack direction="row" flexWrap="wrap" gap={0.75}>
                      {optimal.support_gems.length > 0
                        ? optimal.support_gems.map((gem) => (
                            <Chip
                              key={gem}
                              label={gem}
                              size="small"
                              sx={{
                                backgroundColor: alpha(ORACLE_BLUE, 0.14),
                                color: ORACLE_BLUE,
                                border: `1px solid ${alpha(ORACLE_BLUE, 0.3)}`,
                                fontWeight: 600,
                              }}
                            />
                          ))
                        : <Typography variant="caption" color="text.secondary">No PoB data available</Typography>
                      }
                    </Stack>
                  </Box>
                </Stack>
              </CardContent>
            </Card>
          </Grid>

          {/* Expected stats */}
          <Grid item xs={12} md={4}>
            <Card sx={{ height: '100%' }}>
              <CardContent sx={{ p: 0 }}>
                <Typography variant="subtitle1" sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}>
                  Expected Stats
                </Typography>
                <Box sx={{ px: 2.5, py: 0.5 }}>
                  <StatRow
                    icon={<ShieldIcon sx={{ fontSize: 16, color: '#5B9BD5' }} />}
                    label="Effective HP"
                    value={surv.effective_hp ? `${(surv.effective_hp / 1000).toFixed(1)}k` : '—'}
                    sub="Life + ES adjusted for defences"
                  />
                  <Divider />
                  <StatRow
                    icon={<FlashOnIcon sx={{ fontSize: 16 }} />}
                    label="Energy Shield"
                    value={surv.energy_shield ? surv.energy_shield.toLocaleString() : '—'}
                  />
                  <Divider />
                  <StatRow
                    icon={<FlashOnIcon sx={{ fontSize: 16, color: '#D29922' }} />}
                    label="DPS"
                    value={dps.total_dps ? `${(dps.total_dps / 1_000_000).toFixed(2)}M` : '—'}
                    sub={dps.main_skill}
                  />
                </Box>
              </CardContent>
            </Card>
          </Grid>

          {/* Keystones & Ascendancy */}
          <Grid item xs={12} md={4}>
            <Card sx={{ height: '100%' }}>
              <CardContent sx={{ p: 0 }}>
                <Typography variant="subtitle1" sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}>
                  Keystones &amp; Ascendancy
                </Typography>
                <Box sx={{ px: 2.5, py: 1.5 }}>
                  {optimal.keystones.length > 0 && (
                    <Box sx={{ mb: 2 }}>
                      <Typography variant="caption" sx={{ color: TEXT_SECONDARY, mb: 0.75, display: 'block', letterSpacing: '0.07em', textTransform: 'uppercase' }}>
                        Keystones
                      </Typography>
                      <Stack direction="row" flexWrap="wrap" gap={0.75}>
                        {optimal.keystones.map((k) => (
                          <Chip
                            key={k}
                            label={k}
                            size="small"
                            icon={<CheckCircleIcon sx={{ fontSize: '14px !important' }} />}
                            sx={{
                              backgroundColor: alpha(ORACLE_GOLD, 0.1),
                              color: ORACLE_GOLD,
                              border: `1px solid ${alpha(ORACLE_GOLD, 0.25)}`,
                            }}
                          />
                        ))}
                      </Stack>
                    </Box>
                  )}
                  {optimal.ascendancy.length > 0 && (
                    <Box>
                      <Typography variant="caption" sx={{ color: TEXT_SECONDARY, mb: 0.75, display: 'block', letterSpacing: '0.07em', textTransform: 'uppercase' }}>
                        Ascendancy Nodes
                      </Typography>
                      <Stack gap={0.5}>
                        {optimal.ascendancy.map((a) => (
                          <Stack key={a} direction="row" alignItems="center" gap={0.75}>
                            <Box sx={{ width: 6, height: 6, borderRadius: '50%', backgroundColor: ORACLE_BLUE, flexShrink: 0 }} />
                            <Typography variant="body2">{a}</Typography>
                          </Stack>
                        ))}
                      </Stack>
                    </Box>
                  )}
                  {optimal.keystones.length === 0 && optimal.ascendancy.length === 0 && (
                    <Typography variant="caption" color="text.secondary">
                      No PoB data available to determine keystones/ascendancy
                    </Typography>
                  )}
                </Box>
              </CardContent>
            </Card>
          </Grid>

          {/* Rationale */}
          <Grid item xs={12} md={4}>
            <Card sx={{ height: '100%' }}>
              <CardContent sx={{ p: 0 }}>
                <Typography variant="subtitle1" sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}>
                  Analysis Rationale
                </Typography>
                <Box sx={{ px: 2.5, py: 1.5 }}>
                  {optimal.rationale.length === 0 ? (
                    <Typography variant="caption" color="text.secondary">No rationale available</Typography>
                  ) : (
                    <Stack gap={1.5}>
                      {optimal.rationale.map((r, i) => (
                        <Stack key={i} direction="row" alignItems="flex-start" gap={1}>
                          <Box
                            sx={{
                              width: 20,
                              height: 20,
                              borderRadius: 1,
                              backgroundColor: alpha(ORACLE_GOLD, 0.15),
                              color: ORACLE_GOLD,
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center',
                              fontSize: '0.65rem',
                              fontWeight: 700,
                              flexShrink: 0,
                              mt: 0.1,
                            }}
                          >
                            {i + 1}
                          </Box>
                          <Typography variant="body2" color="text.secondary" sx={{ lineHeight: 1.5 }}>
                            {r}
                          </Typography>
                        </Stack>
                      ))}
                    </Stack>
                  )}
                </Box>
              </CardContent>
            </Card>
          </Grid>

          {/* Item recommendations */}
          {itemEntries.length > 0 && (
            <Grid item xs={12}>
              <Card>
                <CardContent sx={{ p: 0 }}>
                  <Typography variant="subtitle1" sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}>
                    Recommended Items
                  </Typography>
                  <Box sx={{ p: 2.5 }}>
                    <Grid container spacing={1.5}>
                      {itemEntries.map(([slot, { name, adoption }]) => (
                        <Grid item xs={12} sm={6} md={4} lg={3} key={slot}>
                          <ItemCard slot={slot} name={name} adoption={adoption} />
                        </Grid>
                      ))}
                    </Grid>
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          )}

          {flaskItemSlots.length > 0 && (
            <Grid item xs={12}>
              <Card>
                <CardContent sx={{ p: 0 }}>
                  <Typography variant="subtitle1" sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}>
                    Flask Modifier Variance
                  </Typography>
                  <Box sx={{ px: 2.5, py: 1.5, borderBottom: `1px solid ${BORDER}` }}>
                    <Typography variant="body2" color="text.secondary">
                      Showing only unique flasks explicitly selected in the item filter.
                    </Typography>
                  </Box>
                  <Box sx={{ p: 2.5 }}>
                    <Grid container spacing={2}>
                      {flaskItemSlots.map(([slot, items]) => (
                        <Grid item xs={12} sm={6} md={4} key={slot}>
                          <Typography variant="caption" sx={{ color: TEXT_SECONDARY, mb: 1, display: 'block', textTransform: 'uppercase', letterSpacing: '0.08em' }}>
                            {SLOT_LABELS[slot] ?? slot}
                          </Typography>
                          <Stack gap={1}>
                            {items.map((item) => (
                              <Box
                                key={`${slot}-${item.item_name}`}
                                sx={{ p: 1, borderRadius: 1.25, border: `1px solid ${BORDER}`, backgroundColor: BG_RAISED }}
                              >
                                <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 0.5 }}>
                                  <Typography variant="body2" fontWeight={700}>{item.item_name}</Typography>
                                  <Chip
                                    label={`${(item.adoption * 100).toFixed(0)}%`}
                                    size="small"
                                    sx={{ backgroundColor: alpha(ORACLE_GOLD, 0.12), color: ORACLE_GOLD, fontWeight: 700 }}
                                  />
                                </Stack>
                                <Stack gap={0.5}>
                                  {item.mods.map((mod) => (
                                    <Stack key={mod.mod} direction="row" alignItems="center" justifyContent="space-between" sx={{ gap: 1 }}>
                                      <Typography variant="caption" sx={{ color: TEXT_SECONDARY, flex: 1 }}>
                                        {mod.mod}
                                      </Typography>
                                      <Typography variant="caption" sx={{ color: ORACLE_GOLD, fontWeight: 700, minWidth: 40, textAlign: 'right' }}>
                                        {(mod.frequency * 100).toFixed(0)}%
                                      </Typography>
                                    </Stack>
                                  ))}
                                </Stack>
                              </Box>
                            ))}
                          </Stack>
                        </Grid>
                      ))}
                    </Grid>
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          )}
          {otherUniqueItemSlots.length > 0 && (
            <Grid item xs={12}>
              <Card>
                <CardContent sx={{ p: 0 }}>
                  <Typography variant="subtitle1" sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}>
                    Unique Item Modifier Variance
                  </Typography>
                  <Box sx={{ p: 2.5 }}>
                    <Grid container spacing={2}>
                      {otherUniqueItemSlots.map(([slot, items]) => (
                        <Grid item xs={12} sm={6} md={4} key={slot}>
                          <Typography variant="caption" sx={{ color: TEXT_SECONDARY, mb: 1, display: 'block', textTransform: 'uppercase', letterSpacing: '0.08em' }}>
                            {SLOT_LABELS[slot] ?? slot}
                          </Typography>
                          <Stack gap={1}>
                            {items.map((item) => (
                              <Box
                                key={`${slot}-${item.item_name}`}
                                sx={{ p: 1, borderRadius: 1.25, border: `1px solid ${BORDER}`, backgroundColor: BG_RAISED }}
                              >
                                <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 0.5 }}>
                                  <Typography variant="body2" fontWeight={700}>{item.item_name}</Typography>
                                  <Chip
                                    label={`${(item.adoption * 100).toFixed(0)}%`}
                                    size="small"
                                    sx={{ backgroundColor: alpha(ORACLE_GOLD, 0.12), color: ORACLE_GOLD, fontWeight: 700 }}
                                  />
                                </Stack>
                                <Stack gap={0.5}>
                                  {item.mods.map((mod) => (
                                    <Stack key={mod.mod} direction="row" alignItems="center" justifyContent="space-between" sx={{ gap: 1 }}>
                                      <Typography variant="caption" sx={{ color: TEXT_SECONDARY, flex: 1 }}>
                                        {mod.mod}
                                      </Typography>
                                      <Typography variant="caption" sx={{ color: ORACLE_GOLD, fontWeight: 700, minWidth: 40, textAlign: 'right' }}>
                                        {(mod.frequency * 100).toFixed(0)}%
                                      </Typography>
                                    </Stack>
                                  ))}
                                </Stack>
                              </Box>
                            ))}
                          </Stack>
                        </Grid>
                      ))}
                    </Grid>
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          )}

          {/* Craft priorities for rare slots */}
          {craftEntries.length > 0 && (
            <Grid item xs={12}>
              <Card>
                <CardContent sx={{ p: 0 }}>
                  <Stack direction="row" alignItems="center" gap={1} sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}>
                    <BuildIcon sx={{ color: ORACLE_GOLD, fontSize: 18 }} />
                    <Typography variant="subtitle1">Rare Item Mod Priorities</Typography>
                    <Typography variant="caption" color="text.secondary" sx={{ ml: 0.5 }}>
                      top-quartile consensus
                    </Typography>
                  </Stack>
                  <Box sx={{ p: 2.5 }}>
                    <Grid container spacing={2}>
                      {craftEntries.map(([slot, mods]) => (
                        <Grid item xs={12} sm={6} md={4} key={slot}>
                          <Typography variant="caption" sx={{ color: TEXT_SECONDARY, textTransform: 'uppercase', letterSpacing: '0.07em', display: 'block', mb: 1 }}>
                            {SLOT_LABELS[slot] ?? slot}
                          </Typography>
                          <Box sx={{ overflowY: 'auto', maxHeight: 220, pr: 0.5 }}>
                            <Stack gap={0.75}>
                              {mods.map((m) => (
                                <Stack key={m.mod} direction="row" alignItems="center" justifyContent="space-between" gap={1}>
                                  <Stack direction="row" alignItems="center" gap={0.5} sx={{ minWidth: 0 }}>
                                    {m.craftable && (
                                      <Chip
                                        label="CRAFT"
                                        size="small"
                                        sx={{
                                          height: 14, fontSize: '0.57rem', fontWeight: 700, flexShrink: 0,
                                          backgroundColor: alpha(ORACLE_GOLD, 0.15),
                                          color: ORACLE_GOLD,
                                          border: `1px solid ${alpha(ORACLE_GOLD, 0.3)}`,
                                          '& .MuiChip-label': { px: 0.75 },
                                        }}
                                      />
                                    )}
                                    <Typography variant="caption" sx={{ color: TEXT_PRIMARY }}>
                                      {m.mod}
                                    </Typography>
                                  </Stack>
                                  <Typography variant="caption" sx={{ color: ORACLE_GOLD, fontWeight: 700, flexShrink: 0 }}>
                                    {(m.frequency * 100).toFixed(0)}%
                                  </Typography>
                                </Stack>
                              ))}
                            </Stack>
                          </Box>
                        </Grid>
                      ))}
                    </Grid>
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          )}

          {topFlaskTypes.length > 0 && (
            <Grid item xs={12} md={6}>
              <Card>
                <CardContent sx={{ p: 0 }}>
                  <Typography variant="subtitle1" sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}>
                    Flask Type Usage
                  </Typography>
                  <Box sx={{ px: 2.5, py: 1.5 }}>
                    <Stack gap={1.5}>
                      {topFlaskTypes.slice(0, 10).map(([name, freq]) => (
                        <Box key={name}>
                          <Stack direction="row" justifyContent="space-between" sx={{ mb: 0.4 }}>
                            <Typography variant="body2">{name}</Typography>
                            <Typography variant="caption" sx={{ color: ORACLE_GOLD, fontWeight: 700 }}>
                              {(freq * 100).toFixed(1)}%
                            </Typography>
                          </Stack>
                          <LinearProgress
                            variant="determinate"
                            value={freq * 100}
                            sx={{
                              height: 4,
                              borderRadius: 2,
                              backgroundColor: alpha(ORACLE_GOLD, 0.1),
                              '& .MuiLinearProgress-bar': { backgroundColor: ORACLE_GOLD },
                            }}
                          />
                        </Box>
                      ))}
                    </Stack>
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          )}

          {/* Top skills population distribution */}
          {population.top_skills.length > 0 && (
            <Grid item xs={12} md={6}>
              <Card>
                <CardContent sx={{ p: 0 }}>
                  <Typography variant="subtitle1" sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}>
                    Skill Distribution
                  </Typography>
                  <Box sx={{ px: 2.5, py: 1.5 }}>
                    <Stack gap={1.5}>
                      {population.top_skills.slice(0, 8).map(([name, freq]) => (
                        <Box key={name}>
                          <Stack direction="row" justifyContent="space-between" sx={{ mb: 0.4 }}>
                            <Typography variant="body2">{name}</Typography>
                            <Typography variant="caption" sx={{ color: ORACLE_GOLD, fontWeight: 700 }}>
                              {(freq * 100).toFixed(1)}%
                            </Typography>
                          </Stack>
                          <LinearProgress
                            variant="determinate"
                            value={freq * 100}
                            sx={{
                              height: 4, borderRadius: 2,
                              backgroundColor: alpha(ORACLE_GOLD, 0.1),
                              '& .MuiLinearProgress-bar': { backgroundColor: ORACLE_GOLD },
                            }}
                          />
                        </Box>
                      ))}
                    </Stack>
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          )}

          {/* Top ascendancy distribution */}
          {population.top_ascendancy_nodes.length > 0 && (
            <Grid item xs={12} md={6}>
              <Card>
                <CardContent sx={{ p: 0 }}>
                  <Typography variant="subtitle1" sx={{ px: 2.5, py: 1.75, borderBottom: `1px solid ${BORDER}` }}>
                    Ascendancy Node Popularity
                  </Typography>
                  <Box sx={{ px: 2.5, py: 1.5 }}>
                    <Stack gap={1.25}>
                      {population.top_ascendancy_nodes.slice(0, 8).map(([name, freq]) => (
                        <Box key={name}>
                          <Stack direction="row" justifyContent="space-between" sx={{ mb: 0.4 }}>
                            <Typography variant="body2">{name}</Typography>
                            <Typography variant="caption" sx={{ color: ORACLE_BLUE, fontWeight: 700 }}>
                              {(freq * 100).toFixed(1)}%
                            </Typography>
                          </Stack>
                          <LinearProgress
                            variant="determinate"
                            value={freq * 100}
                            sx={{
                              height: 4, borderRadius: 2,
                              backgroundColor: alpha(ORACLE_BLUE, 0.1),
                              '& .MuiLinearProgress-bar': { backgroundColor: ORACLE_BLUE },
                            }}
                          />
                        </Box>
                      ))}
                    </Stack>
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          )}
        </Grid>
      </Box>
    </motion.div>
  )
}
