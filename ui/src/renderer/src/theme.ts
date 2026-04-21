import { alpha, createTheme } from '@mui/material/styles'

// ── Color tokens ──────────────────────────────────────────────────────────────
export const ORACLE_GOLD    = '#C99B3A'
export const ORACLE_GOLD_L  = '#E2B84F'
export const ORACLE_GOLD_D  = '#9A7028'

export const ORACLE_BLUE    = '#5B9BD5'   // secondary — oracle/vision blue
export const ORACLE_BLUE_L  = '#7DBCE8'
export const ORACLE_BLUE_D  = '#3A7AB8'

export const BG_BASE        = '#0A0C12'   // app chrome background
export const BG_PAPER       = '#10131E'   // cards, sidebar, topbar
export const BG_RAISED      = '#171A28'   // elevated surfaces
export const BG_SURFACE     = '#1D2035'   // table rows, hover states
export const BG_ACCENT      = '#1A1E30'   // subtle accent areas

export const BORDER         = 'rgba(255, 255, 255, 0.07)'
export const BORDER_STRONG  = 'rgba(255, 255, 255, 0.14)'
export const TEXT_PRIMARY   = '#E4ECF5'
export const TEXT_SECONDARY = '#8896A8'
export const TEXT_DISABLED  = '#4A5568'

// Score tier colors
export const SCORE_S  = '#C99B3A'  // gold — 0.85+
export const SCORE_A  = '#3FB950'  // green — 0.70+
export const SCORE_B  = '#5B9BD5'  // blue — 0.55+
export const SCORE_C  = '#D29922'  // amber — 0.40+
export const SCORE_D  = '#F85149'  // red — <0.40

export function scoreColor(score: number): string {
  if (score >= 0.85) return SCORE_S
  if (score >= 0.70) return SCORE_A
  if (score >= 0.55) return SCORE_B
  if (score >= 0.40) return SCORE_C
  return SCORE_D
}

export function scoreTier(score: number): string {
  if (score >= 0.85) return 'S'
  if (score >= 0.70) return 'A'
  if (score >= 0.55) return 'B'
  if (score >= 0.40) return 'C'
  return 'D'
}

export function tierColor(tier: string): string {
  const map: Record<string, string> = {
    budget: '#3FB950',
    mid: ORACLE_BLUE,
    high: SCORE_C,
    mirror: SCORE_D,
  }
  return map[tier?.toLowerCase()] ?? TEXT_SECONDARY
}

// ── MUI Theme ─────────────────────────────────────────────────────────────────
const theme = createTheme({
  palette: {
    mode: 'dark',
    primary:    { main: ORACLE_GOLD, light: ORACLE_GOLD_L, dark: ORACLE_GOLD_D, contrastText: '#000' },
    secondary:  { main: ORACLE_BLUE, light: ORACLE_BLUE_L, dark: ORACLE_BLUE_D, contrastText: '#fff' },
    error:      { main: '#F85149' },
    warning:    { main: '#D29922' },
    success:    { main: '#3FB950' },
    info:       { main: '#58A6FF' },
    background: { default: BG_BASE, paper: BG_PAPER },
    text:       { primary: TEXT_PRIMARY, secondary: TEXT_SECONDARY, disabled: TEXT_DISABLED },
    divider:    BORDER,
  },
  typography: {
    fontFamily: '"Inter", "Roboto", "Helvetica Neue", sans-serif',
    button:   { textTransform: 'none', fontWeight: 600 },
    h4:       { fontWeight: 700, letterSpacing: '-0.5px' },
    h5:       { fontWeight: 700, letterSpacing: '-0.3px' },
    h6:       { fontWeight: 700 },
    subtitle1:{ fontWeight: 600 },
    caption:  { letterSpacing: '0.08em' },
  },
  shape: { borderRadius: 8 },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        body: {
          backgroundColor: BG_BASE,
          userSelect: 'none',
          scrollbarWidth: 'thin',
          scrollbarColor: `#2D3148 ${BG_BASE}`,
          '&::-webkit-scrollbar': { width: 6, height: 6 },
          '&::-webkit-scrollbar-thumb': { background: '#2D3148', borderRadius: 3 },
          '&::-webkit-scrollbar-track': { background: BG_BASE },
        },
      },
    },
    MuiPaper: {
      styleOverrides: {
        root: {
          backgroundImage: 'none',
          border: `1px solid ${BORDER}`,
          transition: 'border-color 0.2s, box-shadow 0.2s',
        },
      },
    },
    MuiCard: {
      styleOverrides: {
        root: {
          backgroundImage: 'none',
          backgroundColor: BG_PAPER,
          border: `1px solid ${BORDER}`,
          '&:hover': {
            borderColor: alpha(ORACLE_GOLD, 0.30),
            boxShadow: `0 0 0 1px ${alpha(ORACLE_GOLD, 0.08)}, 0 4px 20px ${alpha('#000', 0.4)}`,
          },
        },
      },
    },
    MuiButton: {
      styleOverrides: {
        containedPrimary: {
          background: `linear-gradient(135deg, ${ORACLE_GOLD} 0%, ${ORACLE_GOLD_D} 100%)`,
          color: '#000',
          fontWeight: 700,
          boxShadow: `0 2px 12px ${alpha(ORACLE_GOLD, 0.35)}`,
          '&:hover': {
            background: `linear-gradient(135deg, ${ORACLE_GOLD_L} 0%, ${ORACLE_GOLD} 100%)`,
            boxShadow: `0 4px 20px ${alpha(ORACLE_GOLD, 0.5)}`,
          },
        },
        outlinedPrimary: {
          borderColor: alpha(ORACLE_GOLD, 0.4),
          color: ORACLE_GOLD,
          '&:hover': { borderColor: ORACLE_GOLD, backgroundColor: alpha(ORACLE_GOLD, 0.06) },
        },
        outlinedSecondary: {
          borderColor: alpha(ORACLE_BLUE, 0.4),
          color: ORACLE_BLUE,
          '&:hover': { borderColor: ORACLE_BLUE, backgroundColor: alpha(ORACLE_BLUE, 0.06) },
        },
        root: { borderRadius: 6 },
      },
    },
    MuiChip: {
      styleOverrides: {
        root: { borderRadius: 6, fontWeight: 600, fontSize: '0.72rem' },
      },
    },
    MuiTableHead: {
      styleOverrides: {
        root: {
          '& .MuiTableCell-head': {
            backgroundColor: BG_RAISED,
            color: TEXT_SECONDARY,
            fontWeight: 700,
            fontSize: '0.72rem',
            textTransform: 'uppercase',
            letterSpacing: '0.07em',
            borderBottom: `1px solid ${BORDER}`,
          },
        },
      },
    },
    MuiTableRow: {
      styleOverrides: {
        root: {
          '&:hover td': { backgroundColor: alpha(ORACLE_GOLD, 0.04) },
          '&:last-child td': { border: 0 },
        },
      },
    },
    MuiTableCell: {
      styleOverrides: {
        root: { borderColor: BORDER, padding: '10px 16px' },
      },
    },
    MuiTabs: {
      styleOverrides: {
        root: { minHeight: 40 },
        indicator: { backgroundColor: ORACLE_GOLD, height: 2, borderRadius: 1 },
      },
    },
    MuiTab: {
      styleOverrides: {
        root: {
          minHeight: 40,
          fontWeight: 600,
          fontSize: '0.82rem',
          color: TEXT_SECONDARY,
          '&.Mui-selected': { color: ORACLE_GOLD },
        },
      },
    },
    MuiTextField: {
      defaultProps: { variant: 'outlined', size: 'small' },
      styleOverrides: {
        root: {
          '& .MuiOutlinedInput-root': {
            backgroundColor: BG_RAISED,
            '& fieldset': { borderColor: BORDER_STRONG },
            '&:hover fieldset': { borderColor: alpha(ORACLE_GOLD, 0.4) },
            '&.Mui-focused fieldset': { borderColor: ORACLE_GOLD },
          },
        },
      },
    },
    MuiSelect: {
      styleOverrides: {
        root: { backgroundColor: BG_RAISED },
      },
    },
    MuiSlider: {
      styleOverrides: {
        track: { backgroundColor: ORACLE_GOLD, border: 'none' },
        thumb: {
          backgroundColor: ORACLE_GOLD,
          '&:hover, &.Mui-focusVisible': { boxShadow: `0 0 0 8px ${alpha(ORACLE_GOLD, 0.16)}` },
        },
        rail: { backgroundColor: BG_RAISED },
      },
    },
    MuiLinearProgress: {
      styleOverrides: {
        root: { borderRadius: 4, backgroundColor: BG_RAISED },
        bar: { borderRadius: 4, backgroundColor: ORACLE_GOLD },
      },
    },
    MuiTooltip: {
      styleOverrides: {
        tooltip: {
          backgroundColor: BG_RAISED,
          border: `1px solid ${BORDER_STRONG}`,
          color: TEXT_PRIMARY,
          fontSize: '0.78rem',
          borderRadius: 6,
        },
        arrow: { color: BG_RAISED },
      },
    },
    MuiDivider: {
      styleOverrides: { root: { borderColor: BORDER } },
    },
    MuiIconButton: {
      styleOverrides: {
        root: {
          borderRadius: 6,
          '&:hover': { backgroundColor: alpha('#fff', 0.06) },
        },
      },
    },
  },
})

export default theme
