import { createContext, useContext, useState, useEffect } from 'react'

const ThemeContext = createContext()

// ─── Apply all CSS variables to <html> ────────────────────────────────────
function applyTheme(theme) {
  const r = document.documentElement

  if (theme === 'light') {
    // ════════════════════════════════════════════════════════
    //  LIGHT MODE  — every value chosen for WCAG AA contrast
    // ════════════════════════════════════════════════════════

    // Backgrounds (light → mid-light, clearly stratified)
    r.style.setProperty('--bg-primary',      '#e8f5e9')   // page base
    r.style.setProperty('--bg-secondary',    '#d7ecd9')   // sidebars / sections
    r.style.setProperty('--bg-tertiary',     '#c8e6cb')   // inset blocks
    r.style.setProperty('--bg-card',         '#ffffff')   // cards — white for max contrast
    r.style.setProperty('--bg-card-hover',   '#f1fbf2')
    r.style.setProperty('--bg-nav',          'rgba(232,245,233,0.97)')
    r.style.setProperty('--bg-modal',        '#ffffff')
    r.style.setProperty('--bg-input',        '#ffffff')
    r.style.setProperty('--bg-tag',          'rgba(5,150,105,0.10)')
    r.style.setProperty('--bg-badge',        'rgba(5,150,105,0.12)')
    r.style.setProperty('--bg-dev-card',     '#ffffff')
    r.style.setProperty('--bg-score-bar',    '#bbf7d0')   // mint green bar track
    r.style.setProperty('--bg-upload-zone',  'rgba(255,255,255,0.80)')
    r.style.setProperty('--bg-pill',         'rgba(5,150,105,0.08)')
    r.style.setProperty('--bg-overlay',      'rgba(0,0,0,0.50)')

    // Text (all values ≥ 4.5:1 contrast on their background)
    r.style.setProperty('--text-primary',    '#071a07')   // near-black — headings, body
    r.style.setProperty('--text-secondary',  '#0f2e0f')   // slightly lighter body text
    r.style.setProperty('--text-muted',      '#1b4d1f')   // sub-labels, descriptions
    r.style.setProperty('--text-faint',      '#2d6a32')   // meta / timestamps
    r.style.setProperty('--text-accent',     '#047857')   // emerald — links, accents
    r.style.setProperty('--text-heading',    '#051005')   // darkest — h1/h2
    r.style.setProperty('--text-label',      '#145214')   // UPPERCASE small labels
    r.style.setProperty('--text-placeholder','#4a7c4e')   // input placeholders

    // Borders (visible against white cards and light page bg)
    r.style.setProperty('--border-default',  'rgba(5,150,105,0.30)')
    r.style.setProperty('--border-card',     'rgba(5,150,105,0.28)')
    r.style.setProperty('--border-strong',   'rgba(4,120,87,0.60)')
    r.style.setProperty('--border-nav',      'rgba(0,0,0,0.12)')
    r.style.setProperty('--border-subtle',   'rgba(0,0,0,0.10)')
    r.style.setProperty('--border-input',    'rgba(5,150,105,0.40)')

    // Shadows
    r.style.setProperty('--shadow-card',     '0 2px 16px rgba(5,150,105,0.12)')
    r.style.setProperty('--shadow-glow',     '0 0 32px rgba(5,150,105,0.20)')

    // Score / status
    r.style.setProperty('--risk-green',      '#065f46')   // dark emerald on white
    r.style.setProperty('--risk-yellow',     '#92400e')   // dark amber on white
    r.style.setProperty('--risk-red',        '#991b1b')   // dark red on white

    // Misc utilities
    r.style.setProperty('--tag-text',        '#065f46')
    r.style.setProperty('--mono-text',       '#1b4d1f')   // monospace / code elements

  } else {
    // ════════════════════════════════════════════════════════
    //  DARK MODE  — original values kept exactly as-is
    // ════════════════════════════════════════════════════════

    r.style.setProperty('--bg-primary',      '#060912')
    r.style.setProperty('--bg-secondary',    '#0b1120')
    r.style.setProperty('--bg-tertiary',     '#111827')
    r.style.setProperty('--bg-card',         'rgba(11,17,32,0.90)')
    r.style.setProperty('--bg-card-hover',   'rgba(17,24,39,0.95)')
    r.style.setProperty('--bg-nav',          'rgba(6,9,18,0.90)')
    r.style.setProperty('--bg-modal',        '#060f0a')
    r.style.setProperty('--bg-input',        'rgba(17,24,39,0.80)')
    r.style.setProperty('--bg-tag',          'rgba(16,185,129,0.08)')
    r.style.setProperty('--bg-badge',        'rgba(16,185,129,0.10)')
    r.style.setProperty('--bg-dev-card',     'rgba(4,18,10,0.90)')
    r.style.setProperty('--bg-score-bar',    '#1c2a3a')
    r.style.setProperty('--bg-upload-zone',  'rgba(17,24,39,0.40)')
    r.style.setProperty('--bg-pill',         'rgba(255,255,255,0.03)')
    r.style.setProperty('--bg-overlay',      'rgba(0,0,0,0.72)')

    r.style.setProperty('--text-primary',    '#e2e8f0')
    r.style.setProperty('--text-secondary',  '#cbd5e1')
    r.style.setProperty('--text-muted',      '#94a3b8')
    r.style.setProperty('--text-faint',      '#64748b')
    r.style.setProperty('--text-accent',     '#10b981')
    r.style.setProperty('--text-heading',    '#ffffff')
    r.style.setProperty('--text-label',      '#64748b')
    r.style.setProperty('--text-placeholder','#475569')

    r.style.setProperty('--border-default',  'rgba(255,255,255,0.06)')
    r.style.setProperty('--border-card',     '#1c2a3a')
    r.style.setProperty('--border-strong',   'rgba(16,185,129,0.35)')
    r.style.setProperty('--border-nav',      'rgba(255,255,255,0.06)')
    r.style.setProperty('--border-subtle',   'rgba(255,255,255,0.07)')
    r.style.setProperty('--border-input',    '#1c2a3a')

    r.style.setProperty('--shadow-card',     '0 8px 32px rgba(16,185,129,0.04)')
    r.style.setProperty('--shadow-glow',     '0 0 40px rgba(16,185,129,0.10)')

    r.style.setProperty('--risk-green',      '#10b981')
    r.style.setProperty('--risk-yellow',     '#fbbf24')
    r.style.setProperty('--risk-red',        '#f43f5e')

    r.style.setProperty('--tag-text',        '#64748b')
    r.style.setProperty('--mono-text',       '#94a3b8')
  }

  // Body-level baseline
  document.body.style.background = theme === 'light' ? '#e8f5e9' : '#060912'
  document.body.style.color      = theme === 'light' ? '#071a07' : '#e2e8f0'
  document.documentElement.setAttribute('data-theme', theme)
}

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(
    () => localStorage.getItem('ecoshield-theme') || 'dark'
  )

  useEffect(() => {
    applyTheme(theme)
    localStorage.setItem('ecoshield-theme', theme)
  }, [theme])

  // Prevent flash of wrong theme on first paint
  useEffect(() => { applyTheme(theme) }, []) // eslint-disable-line

  const toggle = () => setTheme(t => t === 'dark' ? 'light' : 'dark')

  return (
    <ThemeContext.Provider value={{ theme, toggle, isDark: theme === 'dark' }}>
      {children}
    </ThemeContext.Provider>
  )
}

export function useTheme() {
  return useContext(ThemeContext)
}