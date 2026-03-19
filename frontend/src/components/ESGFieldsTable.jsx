/**
 * ESGFieldsTable.jsx — FIXED for light mode
 * Problems fixed from screenshot (image 6):
 * - Field names (Scope 1 Emissions, Scope 2…) were nearly invisible
 * - Value numbers were faint
 * - Confidence percentages were invisible
 * - Category header text (Environmental, Social…) was unreadable
 * - Open/close chevrons were invisible
 * - "valid/uncertain/rejected/missing" legend items were faint
 * - Proxy indicator text was invisible
 */

import { useState } from 'react'
import { ChevronDown, ChevronUp, CheckCircle, XCircle, AlertCircle, HelpCircle } from 'lucide-react'

const CATEGORIES = {
  E:         { label:'Environmental', color:'#10b981' },
  S:         { label:'Social',        color:'#38bdf8' },
  G:         { label:'Governance',    color:'#a78bfa' },
  Financial: { label:'Financial',     color:'#f59e0b' },
}

const STATUS_CONFIG = {
  valid:     { Icon:CheckCircle,  color:'var(--risk-green)'  },
  uncertain: { Icon:AlertCircle,  color:'var(--risk-yellow)' },
  rejected:  { Icon:XCircle,      color:'var(--risk-red)'    },
  missing:   { Icon:HelpCircle,   color:'var(--text-faint)'  },
}

const ESG_FIELD_LABELS = {
  scope_1_emissions:          { label:'Scope 1 Emissions',     cat:'E' },
  scope_2_emissions:          { label:'Scope 2 Emissions',     cat:'E' },
  scope_3_emissions:          { label:'Scope 3 Emissions',     cat:'E' },
  total_ghg_emissions:        { label:'Total GHG',             cat:'E' },
  energy_consumption:         { label:'Energy Consumption',    cat:'E' },
  renewable_energy_percent:   { label:'Renewable Energy %',    cat:'E' },
  total_employees:            { label:'Total Employees',       cat:'S' },
  female_employees_percent:   { label:'Female Employees %',    cat:'S' },
  employee_turnover_rate:     { label:'Turnover Rate',         cat:'S' },
  lost_time_injury_rate:      { label:'Injury Rate (LTIR)',    cat:'S' },
  board_independence_percent: { label:'Board Independence %',  cat:'G' },
  female_board_percent:       { label:'Female Board %',        cat:'G' },
  ceo_pay_ratio:              { label:'CEO Pay Ratio',         cat:'G' },
  total_revenue:              { label:'Total Revenue',         cat:'Financial' },
  capex:                      { label:'CapEx',                 cat:'Financial' },
  green_capex:                { label:'Green CapEx',           cat:'Financial' },
  green_capex_percent:        { label:'Green CapEx %',         cat:'Financial' },
}

function fmtValue(attr) {
  if (!attr) return '—'
  const v = attr.value
  if (v === 'Not Mentioned' || v === null || v === undefined) return '—'
  const norm = attr.normalized
  if (norm?.value !== null && norm?.value !== undefined) {
    const n = norm.value
    if (typeof n === 'number') {
      if (n >= 1e9) return `${(n/1e9).toFixed(2)} B`
      if (n >= 1e6) return `${(n/1e6).toFixed(2)} M`
      if (n >= 1e3) return `${(n/1e3).toFixed(1)} K`
      return n.toFixed(2)
    }
    return String(n)
  }
  if (typeof v === 'number') return v.toFixed(2)
  return String(v)
}

function fmtUnit(attr) {
  if (!attr) return ''
  const u = attr.normalized?.unit || attr.unit || ''
  return u === 'Not Mentioned' ? '' : u
}

function getStatus(attr) {
  if (!attr || attr.value === 'Not Mentioned') return 'missing'
  return attr.normalized?.validation_status || 'uncertain'
}

export default function ESGFieldsTable({ proxyData }) {
  const [openCat, setOpenCat] = useState('E')

  if (!proxyData) return null

  // Group fields by category
  const grouped = { E:[], S:[], G:[], Financial:[] }
  for (const [key, meta] of Object.entries(ESG_FIELD_LABELS)) {
    const attr   = proxyData[key]
    const status = getStatus(attr)
    const proxy  = attr?.proxy?.proxy_used ? attr.proxy : null
    grouped[meta.cat].push({ key, label:meta.label, attr, status, proxy })
  }

  return (
    <div className="card" style={{ padding:'18px', display:'flex', flexDirection:'column', gap:'14px' }}>
      {/* Header with legend */}
      <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', flexWrap:'wrap', gap:'8px' }}>
        <span className="label">ESG Field Extraction</span>
        {/* Legend — FIXED: all text now uses var(--text-faint) */}
        <div style={{ display:'flex', alignItems:'center', gap:'10px' }}>
          {[
            { label:'Valid',     color:'var(--risk-green)',  Icon:CheckCircle  },
            { label:'Uncertain', color:'var(--risk-yellow)', Icon:AlertCircle  },
            { label:'Rejected',  color:'var(--risk-red)',    Icon:XCircle      },
            { label:'Missing',   color:'var(--text-faint)',  Icon:HelpCircle   },
          ].map(({ label, color, Icon }) => (
            <span key={label} style={{
              display:'flex', alignItems:'center', gap:'3px',
              fontSize:'10px', fontFamily:'DM Mono, monospace',
              color: 'var(--text-faint)',     /* ← FIXED */
            }}>
              <Icon size={10} color={color} /> {label}
            </span>
          ))}
        </div>
      </div>

      {/* Category groups */}
      <div style={{ display:'flex', flexDirection:'column', gap:'6px' }}>
        {Object.entries(grouped).map(([catKey, fields]) => {
          const catMeta = CATEGORIES[catKey]
          const found   = fields.filter(f => f.status !== 'missing').length
          const isOpen  = openCat === catKey

          return (
            <div
              key={catKey}
              style={{
                border:       '1px solid var(--border-default)',
                borderRadius: '10px',
                overflow:     'hidden',
              }}
            >
              {/* Category header */}
              <button
                onClick={() => setOpenCat(isOpen ? null : catKey)}
                style={{
                  width:          '100%',
                  display:        'flex',
                  alignItems:     'center',
                  justifyContent: 'space-between',
                  padding:        '10px 14px',
                  background:     'var(--bg-tertiary)',    /* ← FIXED: was dark hardcoded */
                  border:         'none', cursor:'pointer',
                  transition:     'background 0.15s',
                }}
                onMouseEnter={e => { e.currentTarget.style.background = 'var(--bg-secondary)' }}
                onMouseLeave={e => { e.currentTarget.style.background = 'var(--bg-tertiary)' }}
              >
                <div style={{ display:'flex', alignItems:'center', gap:'8px' }}>
                  <div style={{
                    width:'8px', height:'8px', borderRadius:'50%',
                    background: catMeta.color,
                  }} />
                  {/* Category name — FIXED: was unreadable */}
                  <span style={{
                    fontSize:'13px', fontWeight:500,
                    color: 'var(--text-primary)',          /* ← FIXED */
                    fontFamily:'DM Sans, sans-serif',
                  }}>
                    {catMeta.label}
                  </span>
                  {/* Found/total badge */}
                  <span className={found === fields.length ? 'badge-green' : found > 0 ? 'badge-yellow' : 'badge-red'}
                    style={{ fontSize:'10px' }}>
                    {found}/{fields.length}
                  </span>
                </div>
                {isOpen
                  ? <ChevronUp  size={14} color="var(--text-faint)" />
                  : <ChevronDown size={14} color="var(--text-faint)" />
                }
              </button>

              {/* Fields list */}
              {isOpen && (
                <div style={{ borderTop:'1px solid var(--border-default)' }}>
                  {fields.map(({ key, label, attr, status, proxy }) => {
                    const { Icon, color } = STATUS_CONFIG[status] || STATUS_CONFIG.missing
                    const val  = fmtValue(attr)
                    const unit = fmtUnit(attr)
                    const conf = attr?.confidence

                    return (
                      <div
                        key={key}
                        style={{
                          display:    'flex',
                          alignItems: 'center',
                          gap:        '10px',
                          padding:    '9px 14px',
                          borderBottom: '1px solid var(--border-subtle)',
                          transition: 'background 0.15s',
                        }}
                        onMouseEnter={e => { e.currentTarget.style.background = 'var(--bg-tag)' }}
                        onMouseLeave={e => { e.currentTarget.style.background = 'transparent' }}
                      >
                        {/* Status icon */}
                        <Icon size={13} color={color} style={{ flexShrink:0 }} />

                        {/* Field label + proxy note */}
                        <div style={{ flex:1, minWidth:0 }}>
                          {/* Field name — FIXED: was invisible */}
                          <div style={{
                            fontSize:'12px',
                            color: 'var(--text-secondary)',     /* ← FIXED */
                            fontFamily:'DM Sans, sans-serif',
                          }}>
                            {label}
                          </div>
                          {proxy && (
                            <div style={{
                              fontSize:'10px',
                              color: 'var(--risk-yellow)',
                              marginTop:'1px',
                              fontFamily:'DM Mono, monospace',
                            }}>
                              Proxy: {proxy.method?.slice(0, 45)}
                            </div>
                          )}
                        </div>

                        {/* Value + unit + confidence */}
                        <div style={{ textAlign:'right', flexShrink:0 }}>
                          {val === '—' ? (
                            <span style={{
                              fontFamily:'DM Mono, monospace', fontSize:'12px',
                              color: 'var(--text-faint)',       /* ← FIXED */
                            }}>
                              —
                            </span>
                          ) : (
                            <div>
                              <span style={{
                                fontFamily:'DM Mono, monospace', fontSize:'12px',
                                fontWeight:600,
                                color: 'var(--text-primary)',   /* ← FIXED: was white/invisible */
                              }}>
                                {val}
                              </span>
                              {unit && (
                                <span style={{
                                  fontFamily:'DM Mono, monospace', fontSize:'10px',
                                  color: 'var(--text-faint)',   /* ← FIXED */
                                  marginLeft:'3px',
                                }}>
                                  {unit}
                                </span>
                              )}
                            </div>
                          )}
                          {/* Confidence % — FIXED: was invisible */}
                          {conf !== undefined && conf > 0 && (
                            <div style={{
                              fontSize:'10px',
                              color: 'var(--text-faint)',       /* ← FIXED */
                              fontFamily:'DM Mono, monospace',
                              marginTop:'1px',
                            }}>
                              {Math.round(conf * 100)}%
                            </div>
                          )}
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}