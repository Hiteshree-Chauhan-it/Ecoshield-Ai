/**
 * NonDisclosureRisks.jsx — FIXED for light mode
 * Problems fixed from screenshot (image 6):
 * - Risk signal cards had near-black backgrounds → invisible text in light mode
 * - Risk field names were white text (invisible on light card)
 * - Rationale text was faint grey (unreadable on light background)
 * - Category badges had dark backgrounds that don't work in light mode
 * - "Show all N signals" link was invisible
 */

import { AlertOctagon, AlertTriangle, Info, Shield } from 'lucide-react'
import { useState } from 'react'

const LEVEL_CONFIG = {
  CRITICAL: {
    Icon:        AlertOctagon,
    iconColor:   'var(--risk-red)',
    badgeClass:  'badge-red',
    bg:          'rgba(244,63,94,0.07)',
    border:      'rgba(244,63,94,0.22)',
  },
  HIGH: {
    Icon:        AlertTriangle,
    iconColor:   'var(--risk-yellow)',
    badgeClass:  'badge-yellow',
    bg:          'rgba(245,158,11,0.07)',
    border:      'rgba(245,158,11,0.22)',
  },
  MEDIUM: {
    Icon:        Info,
    iconColor:   '#38bdf8',
    badgeClass:  'badge-sky',
    bg:          'var(--bg-tertiary)',   /* ← FIXED: was dark hardcoded */
    border:      'var(--border-default)',
  },
  LOW: {
    Icon:        Shield,
    iconColor:   'var(--text-faint)',
    badgeClass:  'badge-slate',
    bg:          'var(--bg-tertiary)',   /* ← FIXED */
    border:      'var(--border-default)',
  },
}

export default function NonDisclosureRisks({ risks = [] }) {
  const [showAll, setShowAll] = useState(false)

  if (!risks.length) return null

  const critCount = risks.filter(r => r.risk_level === 'CRITICAL').length
  const highCount = risks.filter(r => r.risk_level === 'HIGH').length

  const displayed = showAll ? risks : risks.slice(0, 5)

  return (
    <div className="card" style={{ padding:'18px', display:'flex', flexDirection:'column', gap:'14px' }}>
      {/* Header */}
      <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', flexWrap:'wrap', gap:'6px' }}>
        <span className="label">Non-Disclosure Risk Signals</span>
        <div style={{ display:'flex', gap:'6px' }}>
          {critCount > 0 && (
            <span className="badge-red" style={{ fontSize:'10px' }}>
              {critCount} CRITICAL
            </span>
          )}
          {highCount > 0 && (
            <span className="badge-yellow" style={{ fontSize:'10px' }}>
              {highCount} HIGH
            </span>
          )}
        </div>
      </div>

      {/* Risk signal cards */}
      <div style={{ display:'flex', flexDirection:'column', gap:'8px' }}>
        {displayed.map((risk, i) => {
          const cfg = LEVEL_CONFIG[risk.risk_level] || LEVEL_CONFIG.LOW
          const { Icon, iconColor, badgeClass, bg, border } = cfg

          return (
            <div
              key={i}
              style={{
                display:      'flex',
                alignItems:   'flex-start',
                gap:          '10px',
                padding:      '12px',
                borderRadius: '10px',
                background:   bg,       /* ← FIXED: was near-black */
                border:       `1px solid ${border}`,
              }}
            >
              {/* Icon */}
              <Icon size={14} color={iconColor} style={{ flexShrink:0, marginTop:'2px' }} />

              {/* Content */}
              <div style={{ flex:1, minWidth:0 }}>
                <div style={{ display:'flex', alignItems:'center', gap:'6px', flexWrap:'wrap', marginBottom:'4px' }}>
                  {/* Field name — FIXED: was white/invisible */}
                  <span style={{
                    fontSize:   '12px',
                    fontWeight: 600,
                    color:      'var(--text-primary)',       /* ← FIXED */
                    fontFamily: 'DM Sans, sans-serif',
                    overflow:   'hidden',
                    textOverflow:'ellipsis',
                    whiteSpace: 'nowrap',
                    maxWidth:   '160px',
                  }}>
                    {risk.field?.replace(/_/g, ' ')}
                  </span>
                  <span className={badgeClass} style={{ fontSize:'10px' }}>
                    {risk.risk_level}
                  </span>
                  {risk.category && (
                    <span className="badge-slate" style={{ fontSize:'10px' }}>
                      {risk.category}
                    </span>
                  )}
                </div>
                {/* Rationale — FIXED: was barely visible */}
                <p style={{
                  fontSize:   '11.5px',
                  color:      'var(--text-muted)',           /* ← FIXED */
                  lineHeight: '1.6',
                  margin:     0,
                  fontFamily: 'DM Sans, sans-serif',
                  display:    '-webkit-box',
                  WebkitLineClamp: 2,
                  WebkitBoxOrient: 'vertical',
                  overflow:   'hidden',
                }}>
                  {risk.rationale}
                </p>
              </div>
            </div>
          )
        })}
      </div>

      {/* Show all toggle — FIXED: was invisible */}
      {risks.length > 5 && (
        <button
          onClick={() => setShowAll(v => !v)}
          style={{
            background:  'none',
            border:      'none',
            cursor:      'pointer',
            fontSize:    '12px',
            color:       'var(--text-accent)',             /* ← FIXED */
            fontFamily:  'DM Sans, sans-serif',
            padding:     0,
            textAlign:   'left',
            fontWeight:  500,
          }}
          onMouseEnter={e => { e.currentTarget.style.opacity = '0.75' }}
          onMouseLeave={e => { e.currentTarget.style.opacity = '1' }}
        >
          {showAll ? 'Show fewer' : `Show all ${risks.length} signals`}
        </button>
      )}
    </div>
  )
}