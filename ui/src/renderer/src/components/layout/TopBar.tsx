import { useState, useEffect } from 'react'
import {
  AppBar, Toolbar, Box, Typography, IconButton, Chip, alpha,
} from '@mui/material'
import RemoveIcon from '@mui/icons-material/Remove'
import CropSquareIcon from '@mui/icons-material/CropSquare'
import CloseIcon from '@mui/icons-material/Close'
import FilterDramaIcon from '@mui/icons-material/FilterDrama'
import { useLocation } from 'react-router-dom'
import {
  BG_PAPER, BORDER, ORACLE_GOLD, TEXT_SECONDARY, TEXT_PRIMARY,
} from '@renderer/theme'
import { useAppStore } from '@renderer/store/appStore'

const ROUTE_TITLES: Record<string, string> = {
  '/dashboard': 'Dashboard',
  '/analyze':   'Analyze Builds',
  '/results':   'Leaderboard',
  '/optimal':   'Optimal Build',
  '/settings':  'Settings',
}

interface TopBarProps {
  height: number
}

export default function TopBar({ height }: TopBarProps): JSX.Element {
  const [isMaximized, setIsMaximized] = useState(false)
  const location = useLocation()
  const { isAnalyzing, result } = useAppStore()

  useEffect(() => {
    window.api.window.isMaximized().then(setIsMaximized)
    const unMax = window.api.on('window:maximized', () => setIsMaximized(true))
    const unUnMax = window.api.on('window:unmaximized', () => setIsMaximized(false))
    return () => { unMax?.(); unUnMax?.() }
  }, [])

  const pageTitle = ROUTE_TITLES[location.pathname] ?? 'ORACLE'

  return (
    <AppBar
      position="fixed"
      elevation={0}
      sx={{
        height,
        backgroundColor: BG_PAPER,
        borderBottom: `1px solid ${BORDER}`,
        zIndex: 1300,
        // Electron frameless drag region
        WebkitAppRegion: 'drag',
      } as object}
    >
      <Toolbar
        variant="dense"
        sx={{ height, minHeight: height, px: 2, gap: 1.5 }}
      >
        {/* Brand */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <FilterDramaIcon sx={{ color: ORACLE_GOLD, fontSize: 20 }} />
          <Typography
            variant="subtitle1"
            sx={{
              color: ORACLE_GOLD,
              fontWeight: 800,
              letterSpacing: '0.12em',
              fontSize: '0.9rem',
            }}
          >
            ORACLE
          </Typography>
        </Box>

        <Typography
          variant="caption"
          sx={{ color: BORDER, mx: 0.5, fontSize: '0.9rem', fontWeight: 300 }}
        >
          /
        </Typography>

        <Typography variant="body2" sx={{ color: TEXT_PRIMARY, fontWeight: 500 }}>
          {pageTitle}
        </Typography>

        {/* Spacer */}
        <Box sx={{ flex: 1 }} />

        {/* Status chips */}
        {isAnalyzing && (
          <Chip
            label="Analyzing…"
            size="small"
            sx={{
              WebkitAppRegion: 'no-drag',
              backgroundColor: alpha(ORACLE_GOLD, 0.12),
              color: ORACLE_GOLD,
              borderColor: alpha(ORACLE_GOLD, 0.3),
              border: '1px solid',
              animation: 'pulse 2s infinite',
              '@keyframes pulse': {
                '0%, 100%': { opacity: 1 },
                '50%':       { opacity: 0.6 },
              },
            } as object}
          />
        )}
        {!isAnalyzing && result && (
          <Chip
            label={`${result.leaderboard.length} builds`}
            size="small"
            sx={{
              WebkitAppRegion: 'no-drag',
              backgroundColor: alpha('#3FB950', 0.12),
              color: '#3FB950',
              borderColor: alpha('#3FB950', 0.3),
              border: '1px solid',
            } as object}
          />
        )}

        {/* Window controls */}
        <Box
          sx={{
            display: 'flex',
            gap: 0.25,
            ml: 1.5,
            WebkitAppRegion: 'no-drag',
          } as object}
        >
          <IconButton
            size="small"
            onClick={() => window.api.window.minimize()}
            sx={{ color: TEXT_SECONDARY, '&:hover': { color: TEXT_PRIMARY } }}
          >
            <RemoveIcon sx={{ fontSize: 14 }} />
          </IconButton>
          <IconButton
            size="small"
            onClick={() => window.api.window.maximize()}
            sx={{ color: TEXT_SECONDARY, '&:hover': { color: TEXT_PRIMARY } }}
          >
            <CropSquareIcon sx={{ fontSize: 14 }} />
          </IconButton>
          <IconButton
            size="small"
            onClick={() => window.api.window.close()}
            sx={{ color: TEXT_SECONDARY, '&:hover': { color: '#F85149' } }}
          >
            <CloseIcon sx={{ fontSize: 14 }} />
          </IconButton>
        </Box>
      </Toolbar>
    </AppBar>
  )
}
