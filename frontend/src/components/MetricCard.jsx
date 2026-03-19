/**
 * MetricCard.jsx — FIXED for light mode
 * Problems fixed from screenshot (images 5 & 6):
 * - "CONFIDENCE 80%" text was very faint (hardcoded #64748b) → .label class
 * - "RISK SCORE" label was faint → .label class
 * - Explanation text was nearly invisible → var(--text-muted)
 * - Factor row names were hardcoded slate → var(--text-secondary)
 * - Factor notes were nearly invisible → var(--text-muted)
 * - Gap/data badges had dark bg that doesn't work in light mode → var(--bg-tag)
 * - Expand/collapse chevron was invisible → var(--text-faint)
 */

import { ChevronDown, ChevronUp } from 'lucide-react'
import { useState } from 'react'

// Grade → style config
const GRADE_STYLES = {
  A: { barColor:'#10b981', textColor:'var(--risk-green)',  badgeClass:'badge-green'  },
  B: { barColor:'#34d399', textColor:'var(--risk-green)',  badgeClass:'badge-green'  },
  C: { barColor:'#f59e0b', textColor:'var(--risk-yellow)', badgeClass:'badge-yellow' },
  D: { barColor:'#f97316', textColor:'var(--risk-yellow)', badgeClass:'badge-yellow' },
  F: { barColor:'#f43f5e', textColor:'var(--risk-red)',    badgeClass:'badge-red'    },
}

// Accent icon color per engine category
const ACCENT_COLOR = {
  rose:    'rgba(244,63,94,0.85)',
  teal:    '#10b981',
  amber:   '#f59e0b',
  emerald: '#10b981',
  sky:     '#38bdf8',
  purple:  '#a78bfa',
}

export default function MetricCard({ icon: Icon, title, result, accentColor = 'emerald' }) {
  const [expanded, setExpanded] = useState(false)

  if (!result) return null

  const pct     = Math.round((result.score || 0) * 100)
  const confPct = Math.round((result.confidence || 0) * 100)
  const grade   = result.grade || 'C'
  const gs      = GRADE_STYLES[grade] || GRADE_STYLES.C
  const iconColor = ACCENT_COLOR[accentColor] || '#10b981'

  const factors = result.factors_used || []
  const gaps    = result.data_gaps    || []

  return (
    <div
      className="card"
      style={{ padding:'18px', display:'flex', flexDirection:'column', gap:'14px' }}
    >
      {/* ── Header row ───────────────────────────────────────────────── */}
      <div style={{ display:'flex', alignItems:'flex-start', justifyContent:'space-between' }}>
        <div style={{ display:'flex', alignItems:'center', gap:'10px' }}>
          {/* Icon badge */}
          <div style={{
            width:'32px', height:'32px', borderRadius:'8px',
            background: `${iconColor}18`,
            border:     `1px solid ${iconColor}35`,
            display:    'flex', alignItems:'center', justifyContent:'center',
            flexShrink: 0,
          }}>
            <Icon size={15} color={iconColor} />
          </div>
          <div>
            {/* Title */}
            <div style={{
              fontSize:'13px', fontWeight:500,
              color: 'var(--text-primary)',      /* ← FIXED: was hardcoded #fff */
              fontFamily:'DM Sans, sans-serif',
              lineHeight: 1.3,
            }}>
              {title}
            </div>
            {/* Confidence — FIXED: was #64748b faint grey, now .label class */}
            <div className="label" style={{ marginTop:'2px' }}>
              Confidence {confPct}%
            </div>
          </div>
        </div>

        {/* Grade badge */}
        <span className={gs.badgeClass} style={{
          fontSize:'13px', fontFamily:'Syne, sans-serif', fontWeight:700,
          flexShrink: 0,
        }}>
          {grade}
        </span>
      </div>

      {/* ── Score bar ────────────────────────────────────────────────── */}
      <div>
        <div style={{ display:'flex', justifyContent:'space-between', marginBottom:'6px' }}>
          {/* RISK SCORE label — FIXED: was nearly invisible */}
          <span className="label">Risk Score</span>
          <span style={{
            fontFamily:'DM Mono, monospace', fontSize:'12px',
            fontWeight:600, color: gs.textColor,
          }}>
            {pct}%
          </span>
        </div>
        <div className="score-bar">
          <div className="score-bar-fill" style={{ width:`${pct}%`, background: gs.barColor }} />
        </div>
      </div>

      {/* ── Explanation text — FIXED: was barely visible ─────────────── */}
      <p style={{
        fontSize:'12px',
        color: 'var(--text-muted)',            /* ← FIXED */
        lineHeight:'1.65',
        fontFamily:'DM Sans, sans-serif',
        display:'-webkit-box', WebkitLineClamp:2,
        WebkitBoxOrient:'vertical', overflow:'hidden',
      }}>
        {result.explanation}
      </p>

      {/* ── Data gap badges ──────────────────────────────────────────── */}
      {gaps.length > 0 && (
        <div style={{ display:'flex', flexWrap:'wrap', gap:'4px' }}>
          {gaps.slice(0, 3).map(g => (
            <span key={g} className="badge-slate" style={{ fontSize:'10px' }}>
              {g.replace(/_/g, ' ')}
            </span>
          ))}
          {gaps.length > 3 && (
            <span className="badge-slate" style={{ fontSize:'10px' }}>
              +{gaps.length - 3}
            </span>
          )}
        </div>
      )}

      {/* ── Expand / collapse toggle ─────────────────────────────────── */}
      {factors.length > 0 && (
        <>
          <button
            onClick={() => setExpanded(v => !v)}
            style={{
              display:'flex', alignItems:'center', gap:'5px',
              background:'none', border:'none', cursor:'pointer',
              color: 'var(--text-faint)',       /* ← FIXED: was invisible */
              fontSize:'11px', fontFamily:'DM Sans, sans-serif',
              transition:'color 0.15s',
              paddingLeft: 0,
            }}
            onMouseEnter={e => { e.currentTarget.style.color = 'var(--text-muted)' }}
            onMouseLeave={e => { e.currentTarget.style.color = 'var(--text-faint)' }}
          >
            {expanded
              ? <ChevronUp size={13} />
              : <ChevronDown size={13} />
            }
            {expanded ? 'Hide' : 'Show'} {factors.length} factors
          </button>

          {/* ── Factor list ────────────────────────────────────────────── */}
          {expanded && (
            <div style={{
              display:'flex', flexDirection:'column', gap:'8px',
              borderTop: '1px solid var(--border-default)',
              paddingTop:'12px',
            }}>
              {factors.map((f, i) => (
                <div key={i} style={{ display:'flex', alignItems:'flex-start', gap:'8px' }}>
                  {/* Dot */}
                  <div style={{
                    marginTop:'5px', width:'6px', height:'6px', borderRadius:'50%',
                    flexShrink: 0, background: gs.barColor,
                  }} />
                  <div style={{ flex:1, minWidth:0 }}>
                    {/* Factor name — FIXED: was hardcoded slate */}
                    <div className="factor-name" style={{
                      fontSize:'11px', fontWeight:500,
                      color: 'var(--text-secondary)',   /* ← FIXED */
                      fontFamily:'DM Sans, sans-serif',
                    }}>
                      {f.name?.replace(/_/g, ' ')}
                    </div>
                    {/* Factor note — FIXED: was nearly invisible */}
                    {f.note && (
                      <div className="factor-note" style={{
                        fontSize:'10.5px',
                        color: 'var(--text-muted)',     /* ← FIXED */
                        marginTop:'2px', lineHeight:'1.5',
                        fontFamily:'DM Sans, sans-serif',
                      }}>
                        {f.note.slice(0, 180)}{f.note.length > 180 ? '…' : ''}
                      </div>
                    )}
                  </div>
                  <span style={{
                    fontFamily:'DM Mono, monospace', fontSize:'10px',
                    flexShrink:0, color: gs.textColor, fontWeight:600,
                  }}>
                    {Math.round((f.contribution || 0) * 1000) / 10}
                  </span>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}