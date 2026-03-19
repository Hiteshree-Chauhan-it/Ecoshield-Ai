import { useState, useCallback } from 'react'
import {
  Wind, TrendingUp, Leaf, Activity, BarChart2, Users,
  RefreshCw, Sparkles, Shield, ArrowRight
} from 'lucide-react'

import Header             from '../components/Header'
import UploadPanel        from '../components/UploadPanel'
import TrafficLight       from '../components/TrafficLight'
import ScoreGauge         from '../components/ScoreGauge'
import MetricCard         from '../components/MetricCard'
import RiskBreakdown      from '../components/RiskBreakdown'
import Recommendations    from '../components/Recommendations'
import PipelineStatus     from '../components/PipelineStatus'
import ESGFieldsTable     from '../components/ESGFieldsTable'
import NonDisclosureRisks from '../components/NonDisclosureRisks'
import { analyzePDF }     from '../api/client'

const METRIC_CONFIG = [
  { key: 'fraud_score',            title: 'Fraud Score',           icon: Activity,   color: 'rose'    },
  { key: 'carbon_consistency',     title: 'Carbon Consistency',    icon: Wind,       color: 'teal'    },
  { key: 'financial_alignment',    title: 'Financial Alignment',   icon: TrendingUp, color: 'amber'   },
  { key: 'greenwashing_score',     title: 'Greenwashing Score',    icon: Leaf,       color: 'emerald' },
  { key: 'cross_verification',     title: 'Cross Verification',    icon: BarChart2,  color: 'sky'     },
  { key: 'sentiment_correlation',  title: 'Sentiment Correlation', icon: Users,      color: 'purple'  },
]

const PROGRESS_STAGES = [
  { at:  2000, pct: 20, label: 'Uploading PDF…'                },
  { at:  5000, pct: 38, label: 'Extracting text & tables…'     },
  { at: 10000, pct: 50, label: 'Identifying ESG attributes…'   },
  { at: 18000, pct: 62, label: 'Normalising & cleaning data…'  },
  { at: 26000, pct: 72, label: 'Running proxy handler…'        },
  { at: 38000, pct: 82, label: 'Computing metric scores…'      },
  { at: 52000, pct: 90, label: 'Aggregating risk verdict…'     },
  { at: 65000, pct: 95, label: 'Finalising results…'           },
]

// ── Shared inline style helpers using CSS variables ────────────────────────
const S = {
  page: {
    minHeight: '100vh',
    display: 'flex',
    flexDirection: 'column',
    background: 'var(--bg-primary)',
    color: 'var(--text-primary)',
    transition: 'background 0.3s, color 0.25s',
  },
  main: {
    flex: 1,
    padding: '24px',
    maxWidth: '1600px',
    margin: '0 auto',
    width: '100%',
  },
  card: {
    background: 'var(--bg-card)',
    border: '1px solid var(--border-card)',
    borderRadius: '16px',
    padding: '20px',
    boxShadow: 'var(--shadow-card)',
    display: 'flex',
    flexDirection: 'column',
    gap: '16px',
  },
  footer: {
    borderTop: '1px solid var(--border-default)',
    padding: '14px 32px',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: '8px',
    background: 'var(--bg-secondary)',
  },
}

export default function Dashboard() {
  const [appStatus,     setAppStatus]     = useState('idle')
  const [result,        setResult]        = useState(null)
  const [error,         setError]         = useState('')
  const [progress,      setProgress]      = useState(0)
  const [progressLabel, setProgressLabel] = useState('')

  const handleAnalyze = useCallback(async (file) => {
    setAppStatus('loading')
    setResult(null)
    setError('')
    setProgress(5)
    setProgressLabel('Preparing upload…')

    const timers = PROGRESS_STAGES.map(({ at, pct, label }) =>
      setTimeout(() => {
        setProgress(prev => pct > prev ? pct : prev)
        setProgressLabel(label)
      }, at)
    )
    const clearTimers = () => timers.forEach(clearTimeout)

    try {
      const pipelineResult = await analyzePDF(file, (pct, label) => {
        setProgress(prev => pct > prev ? pct : prev)
        setProgressLabel(label)
      })

      if (!pipelineResult || typeof pipelineResult !== 'object') {
        throw new Error('Invalid response from server. Check backend logs.')
      }

      clearTimers()
      setProgress(100)
      setProgressLabel('Analysis complete!')
      await new Promise(r => setTimeout(r, 600))
      setResult(pipelineResult)
      setAppStatus('done')

    } catch (err) {
      clearTimers()
      setError(err.message || 'Unexpected error during analysis.')
      setAppStatus('error')
    }
  }, [])

  const handleReset = useCallback(() => {
    setAppStatus('idle')
    setResult(null)
    setError('')
    setProgress(0)
    setProgressLabel('')
  }, [])

  const agg     = result?.aggregation    ?? null
  const metrics = result?.metrics        ?? null
  const proxy   = result?.proxy_data     ?? null
  const summary = result?.result_summary ?? null

  return (
    <div style={S.page}>
      <Header status={appStatus} />

      <main style={S.main}>

        {/* ══════════════════════════════════════════════════════════════
            IDLE
        ══════════════════════════════════════════════════════════════ */}
        {appStatus === 'idle' && (
          <div style={{ display:'flex', flexDirection:'column', alignItems:'center', gap:'40px', paddingTop:'32px' }}>

            <div style={{ textAlign:'center', maxWidth:'680px' }}>

              {/* Tagline pill */}
              <div style={{
                display:'inline-flex', alignItems:'center', gap:'8px',
                background:'var(--bg-tag)',
                border:'1px solid var(--border-strong)',
                borderRadius:'24px', padding:'8px 18px', marginBottom:'20px',
              }}>
                <Sparkles size={13} color="var(--text-accent)" />
                <span style={{
                  fontFamily:'Syne, sans-serif', fontSize:'13px', fontWeight:600,
                  color:'var(--text-accent)', letterSpacing:'0.02em',
                }}>
                  Empowering Transparency. Detecting Deception.
                </span>
              </div>

              {/* Heading */}
              <h1 style={{
                fontFamily:'Syne, sans-serif', fontWeight:800,
                fontSize:'clamp(28px,4vw,44px)',
                color:'var(--text-heading)', lineHeight:1.15,
                letterSpacing:'-0.5px', marginBottom:'20px',
              }}>
                Corporate ESG Intelligence
                <span style={{ display:'block', color:'var(--text-accent)', marginTop:'6px' }}>
                  &amp; Greenwashing Detection
                </span>
              </h1>

              {/* Description */}
              <p style={{
                color:'var(--text-muted)', fontSize:'15px',
                lineHeight:'1.75', fontFamily:'DM Sans, sans-serif',
              }}>
                Upload any corporate sustainability or annual report. Our pipeline extracts,
                normalises, and scores 17 ESG metrics across six analytical engines to
                deliver a final Green / Yellow / Red fraud risk verdict.
              </p>
            </div>

            {/* Upload */}
            <div style={{ width:'100%', maxWidth:'480px' }}>
              <UploadPanel
                onAnalyze={handleAnalyze}
                loading={false}
                progress={0}
                progressLabel=""
              />
            </div>

            {/* Feature pills */}
            <div style={{ display:'flex', flexWrap:'wrap', justifyContent:'center', gap:'8px', maxWidth:'600px' }}>
              {['Scope 1/2/3 Verification','Green CapEx Validation','Sentiment vs Metrics',
                'Non-Disclosure Signals','Cross-Field Consistency','Proxy Inference']
                .map(f => (
                  <span key={f} className="feature-pill">{f}</span>
                ))}
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════
            LOADING
        ══════════════════════════════════════════════════════════════ */}
        {appStatus === 'loading' && (
          <div style={{
            display:'flex', flexDirection:'column',
            alignItems:'center', justifyContent:'center',
            minHeight:'60vh', gap:'32px',
          }}>
            <div style={{ width:'100%', maxWidth:'460px' }}>
              <UploadPanel onAnalyze={() => {}} loading={true} progress={progress} progressLabel={progressLabel} />
            </div>
            <p style={{ fontSize:'11px', color:'var(--text-faint)', fontFamily:'DM Mono, monospace', textAlign:'center', maxWidth:'300px' }}>
              Running 6 analytical engines across 17 ESG fields — 30–90 seconds
            </p>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════
            ERROR
        ══════════════════════════════════════════════════════════════ */}
        {appStatus === 'error' && (
          <div style={{ display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center', minHeight:'50vh', gap:'20px' }}>
            <div style={{
              background:'var(--bg-card)',
              border:'1px solid rgba(244,63,94,0.25)',
              borderRadius:'16px', padding:'32px',
              maxWidth:'480px', width:'100%', textAlign:'center',
              boxShadow:'0 0 40px rgba(244,63,94,0.06)',
            }}>
              <div style={{ fontSize:'40px', marginBottom:'16px' }}>⚠</div>
              <h2 style={{ fontFamily:'Syne, sans-serif', fontWeight:700, color:'var(--text-primary)', fontSize:'18px', marginBottom:'10px' }}>
                Analysis Failed
              </h2>
              <p style={{ color:'var(--text-muted)', fontSize:'13px', lineHeight:1.6, marginBottom:'20px', fontFamily:'DM Sans, sans-serif' }}>
                {error}
              </p>
              <div style={{
                color:'var(--text-faint)', fontSize:'11px', fontFamily:'DM Mono, monospace',
                background:'var(--bg-tertiary)', border:'1px solid var(--border-default)',
                borderRadius:'8px', padding:'10px', marginBottom:'20px', textAlign:'left', lineHeight:1.6,
              }}>
                Checklist:<br />
                ✓ Backend running on port 8000?<br />
                ✓ vite.config.js proxies /api to :8000?<br />
                ✓ File is a valid PDF under 50 MB?
              </div>
              <button onClick={handleReset} className="btn-primary">
                <RefreshCw size={14} /> Try Again
              </button>
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════
            RESULTS
        ══════════════════════════════════════════════════════════════ */}
        {appStatus === 'done' && result && (
          <div className="animate-fade-in" style={{ display:'flex', flexDirection:'column', gap:'24px' }}>

            {/* Results header */}
            <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', flexWrap:'wrap', gap:'12px' }}>
              <div>
                <h2 style={{ fontFamily:'Syne, sans-serif', fontWeight:700, color:'var(--text-primary)', fontSize:'20px', margin:0 }}>
                  Analysis Complete
                </h2>
                <p style={{ color:'var(--text-faint)', fontSize:'12px', fontFamily:'DM Mono, monospace', marginTop:'4px' }}>
                  {summary?.esg_fields_found ?? '?'}/{summary?.esg_fields_total ?? 17} ESG fields extracted
                  {summary?.total_seconds ? ` · ${summary.total_seconds.toFixed(1)}s` : ''}
                </p>
              </div>
              <button onClick={handleReset} className="btn-ghost">
                <RefreshCw size={13} /> New Analysis
              </button>
            </div>

            {/* Row 1: Verdict + Gauges + Breakdown */}
            {agg && (
              <div style={{ display:'grid', gridTemplateColumns:'repeat(auto-fit,minmax(280px,1fr))', gap:'20px' }}>
                <TrafficLight
                  finalRisk={agg.final_risk}
                  riskScore={agg.risk_score}
                  confidence={agg.confidence}
                  override={agg.override}
                  overrideReasons={agg.override_reasons}
                />

                <div style={S.card}>
                  <span className="label">Engine Score Overview</span>
                  <div style={{ display:'grid', gridTemplateColumns:'repeat(3,1fr)', gap:'8px' }}>
                    {METRIC_CONFIG.map(({ key, title }) => {
                      const r = metrics?.[key]
                      if (!r) return null
                      return <ScoreGauge key={key} score={r.score ?? 0} grade={r.grade ?? 'C'} label={title.split(' ')[0]} />
                    })}
                  </div>
                </div>

                <RiskBreakdown breakdown={agg.summary?.risk_breakdown} components={agg.summary?.components} />
              </div>
            )}

            {/* Row 2: Metric cards */}
            {metrics && (
              <div style={{ display:'grid', gridTemplateColumns:'repeat(auto-fit,minmax(300px,1fr))', gap:'16px' }}>
                {METRIC_CONFIG.map(({ key, title, icon, color }) => (
                  <MetricCard key={key} icon={icon} title={title} result={metrics[key]} accentColor={color} />
                ))}
              </div>
            )}

            {/* Row 3: Fields + Risks + Pipeline */}
            <div style={{ display:'grid', gridTemplateColumns:'repeat(auto-fit,minmax(300px,1fr))', gap:'20px' }}>
              {proxy && <ESGFieldsTable proxyData={proxy} />}

              <div style={{ display:'flex', flexDirection:'column', gap:'16px' }}>
                {proxy?.non_disclosure_risks && <NonDisclosureRisks risks={proxy.non_disclosure_risks} />}
                {agg?.summary?.recommendations && (
                  <Recommendations recommendations={agg.summary.recommendations} finalRisk={agg.final_risk} />
                )}
              </div>

              <div style={{ display:'flex', flexDirection:'column', gap:'16px' }}>
                <PipelineStatus stages={result.stages ?? {}} timings={result.timings ?? {}} status={result.status ?? 'unknown'} />
                {agg?.summary?.decision_basis && (
                  <div style={S.card}>
                    <span className="label">Decision Basis</span>
                    <p style={{ fontSize:'12px', color:'var(--text-muted)', lineHeight:1.65, fontFamily:'DM Sans, sans-serif' }}>
                      {agg.summary.decision_basis}
                    </p>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* Safety net */}
        {appStatus === 'done' && !result && (
          <div style={{ textAlign:'center', paddingTop:'60px' }}>
            <p style={{ color:'var(--risk-red)', fontFamily:'DM Mono, monospace', fontSize:'13px' }}>
              Pipeline completed but no result data received. Check browser console.
            </p>
            <button onClick={handleReset} style={{ marginTop:'16px', cursor:'pointer', color:'var(--text-accent)', background:'none', border:'none', fontSize:'13px', fontFamily:'DM Sans, sans-serif' }}>
              ← Start over
            </button>
          </div>
        )}

      </main>

      <footer style={S.footer}>
        <span style={{ fontSize:'11px', color:'var(--text-faint)', fontFamily:'DM Mono, monospace' }}>
          Ecoshield AI · ESG Fraud Detection System
        </span>
        <span style={{ fontSize:'11px', color:'var(--text-faint)', fontFamily:'DM Mono, monospace' }}>
          FastAPI + Python · React + Vite
        </span>
      </footer>
    </div>
  )
}