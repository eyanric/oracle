import { Box, alpha } from '@mui/material'
import { AnimatePresence } from 'framer-motion'
import { useLocation } from 'react-router-dom'
import { BG_BASE } from '@renderer/theme'
import TopBar from './TopBar'
import Sidebar from './Sidebar'

const TOPBAR_H  = 48
const SIDEBAR_W = 236

export default function Layout({ children }: { children: React.ReactNode }): JSX.Element {
  const location = useLocation()

  return (
    <Box
      sx={{
        display: 'flex',
        flexDirection: 'column',
        height: '100vh',
        overflow: 'hidden',
        backgroundColor: BG_BASE,
      }}
    >
      <TopBar height={TOPBAR_H} />

      <Box sx={{ display: 'flex', flex: 1, overflow: 'hidden', mt: `${TOPBAR_H}px` }}>
        <Sidebar width={SIDEBAR_W} />

        <Box
          component="main"
          sx={{
            flex: 1,
            overflow: 'auto',
            ml: `${SIDEBAR_W}px`,
            px: 3,
            py: 2.5,
          }}
        >
          <AnimatePresence mode="wait" initial={false}>
            <Box key={location.pathname}>{children}</Box>
          </AnimatePresence>
        </Box>
      </Box>
    </Box>
  )
}
