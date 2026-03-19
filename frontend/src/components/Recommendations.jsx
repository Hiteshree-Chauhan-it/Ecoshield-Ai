/**
 * Recommendations.jsx — FIXED for light mode
 * Problems fixed from screenshot (image 6):
 * - Recommendation cards had near-black backgrounds (#1e293b / slate-800 equivalent)
 *   making text completely invisible on light mode cards
 * - Recommendation text was white → unreadable on light bg
 * - Fixed: uses var(--bg-tertiary) for card bg and var(--text-secondary) for text
 */

import { Lightbulb, AlertOctagon, TrendingUp } from 'lucide-react'

export default function Recommendations({ recommendations = [], finalRisk }) {
  if (!recommendations.length) return null

  // Pick icon and color per recommendation content
  const getStyle = (text, i) => {
    if (text.toLowerCase().includes('urgent') || text.toLowerCase().includes('critical')) {
      return { Icon: AlertOctagon, color: 'var(--risk-red)', bg: 'rgba(244,63,94,0.08)', border: 'rgba(244,63,94,0.20)' }
    }
    if (i === 0 && finalRisk !== 'Red') {
      return { Icon: TrendingUp, color: 'var(--risk-green)', bg: 'rgba(16,185,129,0.08)', border: 'rgba(16,185,129,0.20)' }
    }
    return { Icon: Lightbulb, color: 'var(--risk-yellow)', bg: 'var(--bg-tertiary)', border: 'var(--border-default)' }
  }

  return (
    <div className="card" style={{ padding:'18px', display:'flex', flexDirection:'column', gap:'14px' }}>
      {/* Header */}
      <div style={{ display:'flex', alignItems:'center', gap:'8px' }}>
        <span className="label">Recommendations</span>
        <span className="badge-sky" style={{ fontSize:'10px' }}>
          {recommendations.length}
        </span>
      </div>

      {/* Recommendation items */}
      <div style={{ display:'flex', flexDirection:'column', gap:'8px' }}>
        {recommendations.map((rec, i) => {
          const { Icon, color, bg, border } = getStyle(rec, i)
          return (
            <div
              key={i}
              style={{
                display:      'flex',
                alignItems:   'flex-start',
                gap:          '10px',
                padding:      '12px',
                borderRadius: '10px',
                background:   bg,           /* ← FIXED: was near-black #1e293b */
                border:       `1px solid ${border}`,
              }}
            >
              <Icon
                size={14}
                color={color}
                style={{ flexShrink:0, marginTop:'2px' }}
              />
              {/* Recommendation text — FIXED: was white, invisible on light mode */}
              <p style={{
                fontSize:   '12px',
                color:      'var(--text-secondary)',   /* ← FIXED */
                lineHeight: '1.65',
                fontFamily: 'DM Sans, sans-serif',
                margin:     0,
              }}>
                {rec}
              </p>
            </div>
          )
        })}
      </div>
    </div>
  )
}