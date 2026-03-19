/**
 * PipelineStatus.jsx — FIXED for light mode
 * Problems fixed from screenshot (image 6):
 * - Stage names (PDF Extraction, ESG Attribute Extraction…) were barely visible
 * - Timing values (210.4s, 1.7s…) were faint
 * - Stage row backgrounds were dark hardcoded values
 * - "success" badge text was white on green — OK in dark, washed in light
 * - "Total pipeline time" label + value were nearly invisible
 */

import { CheckCircle, XCircle, Clock, Loader } from 'lucide-react'

const STAGE_LABELS = {
  extraction:  'PDF Extraction',
  esg_extract: 'ESG Attribute Extraction',
  cleaning:    'Data Cleaning & Normalisation',
  proxy:       'Proxy Handler',
  metrics:     'Metric Engines',
  aggregation: 'Risk Aggregation',
}

export default function PipelineStatus({ stages = {}, timings = {}, status }) {
  const allStages   = Object.keys(STAGE_LABELS)
  const stagesDone  = Object.keys(stages).length

  return (
    <div className="card" style={{ padding:'18px', display:'flex', flexDirection:'column', gap:'14px' }}>
      {/* Header */}
      <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between' }}>
        <span className="label">Pipeline Execution</span>
        <span className={
          status === 'success' ? 'badge-green' :
          status === 'partial' ? 'badge-yellow' : 'badge-red'
        } style={{ fontSize:'10px' }}>
          {status}
        </span>
      </div>

      {/* Stage rows */}
      <div style={{ display:'flex', flexDirection:'column', gap:'6px' }}>
        {allStages.map((stage, i) => {
          const info    = stages[stage]
          const elapsed = timings[stage]

          const isDone    = !!info
          const isOk      = info?.ok === true
          const isFailed  = info?.ok === false
          const isPending = !isDone && i === stagesDone

          // Row background — FIXED: was hardcoded dark colours
          let rowBg     = 'transparent'
          let rowBorder = '1px solid transparent'
          if (isOk) {
            rowBg     = 'rgba(16,185,129,0.06)'
            rowBorder = '1px solid rgba(16,185,129,0.18)'
          } else if (isFailed) {
            rowBg     = 'rgba(244,63,94,0.06)'
            rowBorder = '1px solid rgba(244,63,94,0.18)'
          } else if (isPending) {
            rowBg     = 'var(--bg-tertiary)'
            rowBorder = '1px solid var(--border-default)'
          }

          // Stage name color — FIXED: was hardcoded light/white slate
          const nameColor = isOk      ? 'var(--text-secondary)' :
                            isFailed  ? 'var(--risk-red)'        :
                            isPending ? 'var(--text-muted)'      :
                            'var(--text-faint)'

          return (
            <div
              key={stage}
              style={{
                display:       'flex',
                alignItems:    'center',
                gap:           '10px',
                padding:       '8px 10px',
                borderRadius:  '8px',
                background:    rowBg,
                border:        rowBorder,
                transition:    'background 0.2s',
              }}
            >
              {/* Status icon */}
              <div style={{ flexShrink:0 }}>
                {isOk      && <CheckCircle size={14} color="var(--risk-green)"  />}
                {isFailed  && <XCircle     size={14} color="var(--risk-red)"    />}
                {isPending && (
                  <Loader size={14} color="var(--risk-yellow)"
                    style={{ animation:'spin 1s linear infinite' }} />
                )}
                {!isDone && !isPending && <Clock size={14} color="var(--text-faint)" />}
              </div>

              {/* Stage name — FIXED */}
              <div style={{ flex:1, minWidth:0 }}>
                <div style={{
                  fontSize:   '12px',
                  color:      nameColor,                /* ← FIXED */
                  fontFamily: 'DM Sans, sans-serif',
                  fontWeight: isOk || isFailed ? 500 : 400,
                }}>
                  {STAGE_LABELS[stage]}
                </div>
                {isFailed && info.error && (
                  <div style={{
                    fontSize:'10px', color:'var(--risk-red)',
                    marginTop:'2px', fontFamily:'DM Mono, monospace',
                    overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap',
                  }}>
                    {info.error}
                  </div>
                )}
              </div>

              {/* Timing — FIXED: was faint */}
              {elapsed !== undefined && elapsed > 0 && (
                <span style={{
                  fontFamily: 'DM Mono, monospace', fontSize:'10px',
                  color:      'var(--text-faint)',      /* ← FIXED */
                  flexShrink: 0,
                }}>
                  {elapsed.toFixed(2)}s
                </span>
              )}
            </div>
          )
        })}
      </div>

      {/* Total timing footer */}
      {timings.total > 0 && (
        <div style={{
          display:        'flex',
          justifyContent: 'space-between',
          paddingTop:     '10px',
          borderTop:      '1px solid var(--border-default)',
        }}>
          {/* "Total pipeline time" — FIXED: was very faint */}
          <span style={{
            fontSize:   '12px',
            color:      'var(--text-muted)',       /* ← FIXED */
            fontFamily: 'DM Mono, monospace',
          }}>
            Total pipeline time
          </span>
          <span style={{
            fontSize:   '12px',
            color:      'var(--text-primary)',     /* ← FIXED: was faint */
            fontFamily: 'DM Mono, monospace',
            fontWeight: 600,
          }}>
            {timings.total.toFixed(2)}s
          </span>
        </div>
      )}

      <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
    </div>
  )
}