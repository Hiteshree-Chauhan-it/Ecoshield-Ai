/**
 * ScoreGauge.jsx — FIXED for light mode
 *
 * Root cause: fill="white" on SVG text was invisible on white card backgrounds.
 * Fix: all SVG text now uses fill="var(--text-primary)" / fill="var(--text-muted)"
 * The dark arc track uses --bg-score-bar which contrasts in both modes.
 */

import { useMemo } from 'react'

const GRADE_COLOR = {
  A: '#10b981',
  B: '#34d399',
  C: '#f59e0b',
  D: '#f97316',
  F: '#f43f5e',
}

function polarToXY(cx, cy, r, angleDeg) {
  const rad = ((angleDeg - 90) * Math.PI) / 180
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) }
}

function arc(cx, cy, r, startDeg, endDeg) {
  const s    = polarToXY(cx, cy, r, startDeg)
  const e    = polarToXY(cx, cy, r, endDeg)
  const large = endDeg - startDeg > 180 ? 1 : 0
  return `M ${s.x} ${s.y} A ${r} ${r} 0 ${large} 1 ${e.x} ${e.y}`
}

export default function ScoreGauge({ score = 0, grade = 'C', label = 'Score', sublabel = '' }) {
  const pct    = Math.round(score * 100)
  const color  = GRADE_COLOR[grade] || '#f59e0b'
  const startD = 250
  const totalD = 220
  const endD   = startD + (pct / 100) * totalD
  const cx = 60, cy = 60, r = 46

  const trackPath = arc(cx, cy, r, startD, startD + totalD)
  const fillPath  = useMemo(() => {
    if (pct <= 0) return ''
    return arc(cx, cy, r, startD, endD)
  }, [pct, endD])

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '6px' }}>
      <div style={{ position: 'relative', width: '112px', height: '112px' }}>
        <svg viewBox="0 0 120 120" style={{ width: '100%', height: '100%' }}>
          {/* ── Track ─────────────────────────────────────────────────── */}
          <path
            d={trackPath}
            fill="none"
            stroke="var(--bg-score-bar)"
            strokeWidth="8"
            strokeLinecap="round"
          />

          {/* ── Filled arc ────────────────────────────────────────────── */}
          {pct > 0 && (
            <path
              d={fillPath}
              fill="none"
              stroke={color}
              strokeWidth="8"
              strokeLinecap="round"
              style={{ filter: `drop-shadow(0 0 6px ${color}60)` }}
            />
          )}

          {/* ── Score number — FIXED: was fill="white" ─────────────────
              Now uses var(--text-primary) so it's dark on light, light on dark.
          ─────────────────────────────────────────────────────────────── */}
          <text
            x="60" y="56"
            textAnchor="middle"
            dominantBaseline="central"
            fill="var(--text-heading)"
            fontSize="20"
            fontWeight="800"
            fontFamily="Syne, sans-serif"
          >
            {pct}
          </text>

          {/* ── Grade letter — uses accent color, visible in both modes ─ */}
          <text
            x="60" y="73"
            textAnchor="middle"
            dominantBaseline="central"
            fill={color}
            fontSize="11"
            fontWeight="700"
            fontFamily="DM Mono, monospace"
          >
            {grade}
          </text>
        </svg>
      </div>

      {/* ── Label below gauge ──────────────────────────────────────────── */}
      <div style={{ textAlign: 'center' }}>
        <div style={{
          fontSize: '12px',
          fontWeight: 500,
          color: 'var(--text-secondary)',
          fontFamily: 'DM Sans, sans-serif',
          lineHeight: 1.3,
        }}>
          {label}
        </div>
        {sublabel && (
          <div style={{
            fontSize: '10px',
            color: 'var(--text-faint)',
            fontFamily: 'DM Mono, monospace',
            marginTop: '2px',
          }}>
            {sublabel}
          </div>
        )}
      </div>
    </div>
  )
}