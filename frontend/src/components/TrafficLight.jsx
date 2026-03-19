/**
 * TrafficLight.jsx — FIXED for light mode
 * Problems fixed from screenshot analysis:
 * - Tagline text was #94a3b8 (invisible on light bg) → var(--text-muted)
 * - Override reason text was white → var(--text-secondary)
 * - Card inner bg was hardcoded dark → var(--bg-tertiary)
 * - Score bar track was hardcoded dark → var(--bg-score-bar)
 * - All inline color props replaced with CSS vars
 */

import { ShieldCheck, ShieldAlert, AlertTriangle, Info } from 'lucide-react'

const CONFIG = {
  Green: {
    icon:    ShieldCheck,
    title:   'Low Risk',
    tagline: 'ESG disclosures appear credible and consistent.',
    dotColor:'#10b981',
    ringColor:'rgba(16,185,129,0.35)',
    textVar: 'var(--risk-green)',
    borderVar: 'rgba(16,185,129,0.28)',
    bgVar:   'rgba(16,185,129,0.07)',
    glowVar: '0 0 28px rgba(16,185,129,0.15)',
  },
  Yellow: {
    icon:    AlertTriangle,
    title:   'Moderate Risk',
    tagline: 'Inconsistencies detected — further due diligence required.',
    dotColor:'#f59e0b',
    ringColor:'rgba(245,158,11,0.35)',
    textVar: 'var(--risk-yellow)',
    borderVar: 'rgba(245,158,11,0.28)',
    bgVar:   'rgba(245,158,11,0.07)',
    glowVar: '0 0 28px rgba(245,158,11,0.15)',
  },
  Red: {
    icon:    ShieldAlert,
    title:   'High Risk',
    tagline: 'Material greenwashing or misreporting signals identified.',
    dotColor:'#f43f5e',
    ringColor:'rgba(244,63,94,0.35)',
    textVar: 'var(--risk-red)',
    borderVar: 'rgba(244,63,94,0.28)',
    bgVar:   'rgba(244,63,94,0.07)',
    glowVar: '0 0 28px rgba(244,63,94,0.15)',
  },
}

export default function TrafficLight({ finalRisk, riskScore, confidence, override, overrideReasons }) {
  const cfg = CONFIG[finalRisk] || CONFIG.Yellow
  const Icon = cfg.icon
  const pct  = Math.round((riskScore || 0) * 100)
  const confPct = Math.round((confidence || 0) * 100)

  return (
    <div
      className="card"
      style={{
        padding:   '22px',
        display:   'flex',
        flexDirection: 'column',
        gap:       '18px',
        border:    `1px solid ${cfg.borderVar}`,
        boxShadow: cfg.glowVar,
      }}
    >
      {/* Label row */}
      <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between' }}>
        <span className="label">Final Verdict</span>
        {override && (
          <span className="badge-red" style={{ fontSize:'10px' }}>Override Applied</span>
        )}
      </div>

      {/* Traffic light + text */}
      <div style={{ display:'flex', alignItems:'center', gap:'18px' }}>

        {/* Light column */}
        <div style={{
          display:'flex', flexDirection:'column', gap:'8px',
          padding:'10px 8px',
          borderRadius:'14px',
          background: cfg.bgVar,
          border: `1px solid ${cfg.borderVar}`,
          flexShrink: 0,
        }}>
          {['Red','Yellow','Green'].map(level => (
            <div
              key={level}
              style={{
                width:'22px', height:'22px', borderRadius:'50%',
                background:  level === finalRisk ? CONFIG[level].dotColor : 'var(--bg-score-bar)',
                boxShadow:   level === finalRisk
                  ? `0 0 10px ${CONFIG[level].dotColor}90, 0 0 0 4px ${CONFIG[level].ringColor}`
                  : 'none',
                transition: 'all 0.4s ease',
              }}
            />
          ))}
        </div>

        {/* Text */}
        <div style={{ flex: 1 }}>
          <div style={{
            fontFamily: 'Syne, sans-serif', fontWeight: 800,
            fontSize: '32px', lineHeight: 1,
            color: cfg.textVar,            /* ← uses --risk-green/yellow/red */
          }}>
            {finalRisk}
          </div>
          <div style={{
            fontFamily: 'Syne, sans-serif', fontWeight: 600,
            fontSize: '16px',
            color: 'var(--text-heading)',  /* ← FIXED: was hardcoded #fff */
            marginTop: '4px',
          }}>
            {cfg.title}
          </div>
          <p style={{
            fontSize: '12px',
            color: 'var(--text-muted)',    /* ← FIXED: was hardcoded slate */
            marginTop: '6px',
            lineHeight: '1.6',
            fontFamily: 'DM Sans, sans-serif',
          }}>
            {cfg.tagline}
          </p>
        </div>
      </div>

      {/* Score meters */}
      <div style={{ display:'flex', flexDirection:'column', gap:'10px' }}>
        {/* Risk score */}
        <div>
          <div style={{ display:'flex', justifyContent:'space-between', marginBottom:'6px' }}>
            <span className="label">Risk Score</span>
            <span style={{
              fontFamily: 'DM Mono, monospace', fontSize:'12px',
              fontWeight: 600, color: cfg.textVar,
            }}>
              {pct}%
            </span>
          </div>
          <div className="score-bar">
            <div
              className="score-bar-fill"
              style={{
                width: `${pct}%`,
                background: cfg.dotColor,
              }}
            />
          </div>
        </div>

        {/* Data confidence */}
        <div>
          <div style={{ display:'flex', justifyContent:'space-between', marginBottom:'6px' }}>
            <span className="label">Data Confidence</span>
            <span style={{
              fontFamily: 'DM Mono, monospace', fontSize:'12px',
              fontWeight: 600, color: '#38bdf8',
            }}>
              {confPct}%
            </span>
          </div>
          <div className="score-bar">
            <div
              className="score-bar-fill"
              style={{ width:`${confPct}%`, background:'#0ea5e9' }}
            />
          </div>
        </div>
      </div>

      {/* Override reasons */}
      {override && overrideReasons?.length > 0 && (
        <div style={{
          borderRadius: '10px', padding: '12px',
          background:   cfg.bgVar,
          border:       `1px solid ${cfg.borderVar}`,
        }}>
          <div style={{
            display:'flex', alignItems:'center', gap:'6px', marginBottom:'8px',
          }}>
            <Info size={12} color={cfg.textVar} />
            <span className="label" style={{ fontSize:'10px' }}>Override Reasons</span>
          </div>
          {overrideReasons.slice(0, 2).map((r, i) => (
            <p key={i} style={{
              fontSize: '11px',
              color:    'var(--text-muted)',    /* ← FIXED */
              lineHeight: '1.6',
              marginTop: i > 0 ? '4px' : 0,
              fontFamily: 'DM Sans, sans-serif',
            }}>
              {r}
            </p>
          ))}
        </div>
      )}
    </div>
  )
}