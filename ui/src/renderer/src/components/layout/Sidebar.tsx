import {
  Box, List, ListItemButton, ListItemIcon, ListItemText,
  Typography, Divider, Tooltip, alpha,
} from '@mui/material'
import DashboardIcon from '@mui/icons-material/Dashboard'
import ManageSearchIcon from '@mui/icons-material/ManageSearch'
import LeaderboardIcon from '@mui/icons-material/Leaderboard'
import AutoAwesomeIcon from '@mui/icons-material/AutoAwesome'
import SettingsIcon from '@mui/icons-material/Settings'
import FilterDramaIcon from '@mui/icons-material/FilterDrama'
import { useLocation, useNavigate } from 'react-router-dom'
import { BG_PAPER, BORDER, ORACLE_GOLD, ORACLE_GOLD_L, TEXT_SECONDARY } from '@renderer/theme'

interface NavItem {
  path: string
  label: string
  icon: JSX.Element
  badge?: string
}

interface NavSection {
  title: string
  items: NavItem[]
}

const NAV: NavSection[] = [
  {
    title: 'Overview',
    items: [
      { path: '/dashboard', label: 'Dashboard', icon: <DashboardIcon fontSize="small" /> },
    ],
  },
  {
    title: 'Analysis',
    items: [
      { path: '/analyze',  label: 'Analyze',       icon: <ManageSearchIcon fontSize="small" /> },
      { path: '/results',  label: 'Leaderboard',   icon: <LeaderboardIcon fontSize="small" /> },
      { path: '/optimal',  label: 'Optimal Build',  icon: <AutoAwesomeIcon fontSize="small" /> },
    ],
  },
  {
    title: 'Configuration',
    items: [
      { path: '/settings', label: 'Settings', icon: <SettingsIcon fontSize="small" /> },
    ],
  },
]

interface SidebarProps {
  width: number
}

export default function Sidebar({ width }: SidebarProps): JSX.Element {
  const location = useLocation()
  const navigate = useNavigate()

  return (
    <Box
      sx={{
        position: 'fixed',
        top: 48,    // topbar height
        left: 0,
        bottom: 0,
        width,
        backgroundColor: BG_PAPER,
        borderRight: `1px solid ${BORDER}`,
        display: 'flex',
        flexDirection: 'column',
        zIndex: 1200,
        overflowY: 'auto',
        overflowX: 'hidden',
      }}
    >
      {/* Brand row */}
      <Box
        sx={{
          px: 2.5,
          py: 2,
          borderBottom: `1px solid ${BORDER}`,
        }}
      >
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <FilterDramaIcon sx={{ color: ORACLE_GOLD, fontSize: 22 }} />
          <Box>
            <Typography
              variant="subtitle1"
              sx={{
                color: ORACLE_GOLD,
                fontWeight: 800,
                letterSpacing: '0.15em',
                fontSize: '0.82rem',
                lineHeight: 1.2,
              }}
            >
              ORACLE
            </Typography>
            <Typography
              variant="caption"
              sx={{ color: TEXT_SECONDARY, fontSize: '0.65rem', lineHeight: 1 }}
            >
              Build Analysis Engine
            </Typography>
          </Box>
        </Box>
      </Box>

      {/* Nav sections */}
      <Box sx={{ flex: 1, py: 1.5 }}>
        {NAV.map((section, si) => (
          <Box key={section.title} sx={{ mb: si < NAV.length - 1 ? 1 : 0 }}>
            <Typography
              variant="caption"
              sx={{
                px: 2.5,
                py: 0.75,
                display: 'block',
                color: TEXT_SECONDARY,
                fontWeight: 700,
                letterSpacing: '0.1em',
                fontSize: '0.65rem',
                textTransform: 'uppercase',
              }}
            >
              {section.title}
            </Typography>
            <List dense disablePadding>
              {section.items.map((item) => {
                const active = location.pathname === item.path
                return (
                  <ListItemButton
                    key={item.path}
                    selected={active}
                    onClick={() => navigate(item.path)}
                    sx={{
                      mx: 1,
                      mb: 0.25,
                      px: 1.5,
                      py: 0.85,
                      borderRadius: 1.5,
                      transition: 'all 0.15s',
                      '&.Mui-selected': {
                        backgroundColor: alpha(ORACLE_GOLD, 0.1),
                        '&:hover': { backgroundColor: alpha(ORACLE_GOLD, 0.14) },
                        '& .MuiListItemIcon-root': { color: ORACLE_GOLD },
                        '& .MuiListItemText-primary': {
                          color: ORACLE_GOLD_L,
                          fontWeight: 700,
                        },
                        borderLeft: `2px solid ${ORACLE_GOLD}`,
                        pl: '10px',
                      },
                      '&:hover': { backgroundColor: alpha('#fff', 0.04) },
                      '& .MuiListItemIcon-root': {
                        color: TEXT_SECONDARY,
                        minWidth: 32,
                      },
                      '& .MuiListItemText-primary': {
                        color: TEXT_SECONDARY,
                        fontSize: '0.83rem',
                        fontWeight: 500,
                      },
                    }}
                  >
                    <ListItemIcon>{item.icon}</ListItemIcon>
                    <ListItemText primary={item.label} />
                  </ListItemButton>
                )
              })}
            </List>
            {si < NAV.length - 1 && (
              <Divider sx={{ mx: 2, mt: 1, borderColor: BORDER }} />
            )}
          </Box>
        ))}
      </Box>

      {/* Version footer */}
      <Box sx={{ px: 2.5, py: 1.5, borderTop: `1px solid ${BORDER}` }}>
        <Typography variant="caption" sx={{ color: TEXT_SECONDARY, fontSize: '0.65rem' }}>
          v1.0.0 · PoE 1
        </Typography>
      </Box>
    </Box>
  )
}
