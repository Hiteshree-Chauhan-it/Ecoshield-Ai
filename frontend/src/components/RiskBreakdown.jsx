/**
 * RiskBreakdown.jsx — FIXED for light mode
 * Problems fixed from screenshot (images 5 & 6):
 * - Recharts radar axis labels (Envi, Soci, Gove...) were invisible (white SVG fill)
 * - Pillar name labels on the left of bars were barely visible
 * - Pillar percentage numbers on the right were barely visible
 * - Engine score list — engine names were light grey, unreadable
 * - Section heading "ENGINE SCORES" was faint
 *
 * Fix strategy:
 * - Recharts: use tick prop to render SVG text with CSS var fill
 * - All inline colors → CSS variables
 * - data-theme CSS in index.css handles recharts SVG as additional safety
 */

import {
  RadarChart, Radar, PolarGrid, PolarAngleAxis, ResponsiveContainer,
} from 'recharts'

const PILLAR_COLORS = {
  Environmental: '#10b981',
  Social:        '#38bdf8',
  Governance:    '#a78bfa',
  Financial:     '#f59e0b',
  Greenwashing:  '#f43f5e',
}

// Custom tick for PolarAngleAxis — renders with CSS variable fill
function RadarTick({ payload, x, y, textAnchor }) {
  return (
    <text
      x={x}
      y={y}
      textAnchor={textAnchor}
      fill="var(--text-muted)"    /* ← FIXED: was defaulting to SVG white/dark */
      fontSize={10}
      fontFamily="DM Mono, monospace"
      dominantBaseline="central"
    >
      {payload.value}
    </text>
  )
}

export default function RiskBreakdown({ breakdown, components }) {
  if (!breakdown && !components) return null

  const radarData = breakdown
    ? Object.entries(breakdown).map(([pillar, data]) => ({
        pillar:   pillar.slice(0, 4),
        fullName: pillar,
        score:    Math.round((data.score || 0) * 100),
        color:    PILLAR_COLORS[pillar] || '#94a3b8',
      }))
    : []

  const gradeColor = (g) => ({
    A:'#10b981', B:'#34d399', C:'#f59e0b', D:'#f97316', F:'#f43f5e',
  }[g] || '#94a3b8')

  return (
    <div className="card" style={{ padding:'20px', display:'flex', flexDirection:'column', gap:'18px' }}>
      <span className="label">Risk Breakdown</span>

      {/* ── Radar chart ──────────────────────────────────────────────── */}
      {radarData.length > 0 && (
        <div style={{ height:'180px' }}>
          <ResponsiveContainer width="100%" height="100%">
            <RadarChart data={radarData} margin={{ top:10, right:24, bottom:10, left:24 }}>
              <PolarGrid stroke="var(--border-default)" strokeWidth={1} />
              {/*
                FIXED: use custom tick component so fill reads CSS variable.
                Recharts' built-in tick uses hardcoded fill that breaks in light mode.
              */}
              <PolarAngleAxis dataKey="pillar" tick={<RadarTick />} />
              <Radar
                dataKey="score"
                stroke="#10b981"
                fill="#10b981"
                fillOpacity={0.15}
                strokeWidth={1.5}
              />
            </RadarChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* ── Pillar score bars ─────────────────────────────────────────── */}
      {radarData.length > 0 && (
        <div style={{ display:'flex', flexDirection:'column', gap:'10px' }}>
          {radarData.map(({ fullName, score, color }) => (
            <div key={fullName}>
              <div style={{ display:'flex', justifyContent:'space-between', marginBottom:'4px' }}>
                {/* Pillar name — FIXED: was hardcoded slate text */}
                <span style={{
                  fontSize:'12px',
                  color: 'var(--text-secondary)',    /* ← FIXED */
                  fontFamily:'DM Sans, sans-serif',
                }}>
                  {fullName}
                </span>
                {/* Score % — FIXED: was hardcoded to match colour but was faint */}
                <span style={{
                  fontFamily:'DM Mono, monospace', fontSize:'11px',
                  color, fontWeight:600,
                }}>
                  {score}%
                </span>
              </div>
              <div style={{
                height:'5px', background:'var(--bg-score-bar)',
                borderRadius:'3px', overflow:'hidden',
              }}>
                <div style={{
                  height:'100%', borderRadius:'3px',
                  width:`${score}%`,
                  background: color,
                  boxShadow: `0 0 5px ${color}60`,
                  transition:'width 0.6s ease-out',
                }} />
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ── Engine scores table ──────────────────────────────────────── */}
      {components?.length > 0 && (
        <div style={{ borderTop:'1px solid var(--border-default)', paddingTop:'14px' }}>
          {/* Section heading — FIXED: was faint */}
          <span className="label" style={{ display:'block', marginBottom:'10px' }}>
            Engine Scores
          </span>
          <div style={{ display:'flex', flexDirection:'column', gap:'6px' }}>
            {components.map(c => (
              <div key={c.engine} style={{
                display:'flex', alignItems:'center', gap:'8px',
              }}>
                {/* Grade badge circle */}
                <div style={{
                  width:'22px', height:'22px', borderRadius:'6px',
                  display:'flex', alignItems:'center', justifyContent:'center',
                  fontSize:'10px', fontWeight:700, fontFamily:'DM Mono, monospace',
                  flexShrink: 0,
                  background: `${gradeColor(c.grade)}18`,
                  color:       gradeColor(c.grade),
                  border:      `1px solid ${gradeColor(c.grade)}35`,
                }}>
                  {c.grade}
                </div>
                {/* Engine name — FIXED: was barely readable */}
                <div style={{
                  flex:1, fontSize:'12px',
                  color: 'var(--text-secondary)',    /* ← FIXED */
                  fontFamily:'DM Sans, sans-serif',
                  textTransform:'capitalize',
                  overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap',
                }}>
                  {c.engine.replace(/_/g, ' ')}
                </div>
                {/* Score % */}
                <span style={{
                  fontFamily:'DM Mono, monospace', fontSize:'11px',
                  color: 'var(--text-faint)',        /* ← FIXED */
                  flexShrink:0,
                }}>
                  {Math.round(c.score * 100)}%
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}