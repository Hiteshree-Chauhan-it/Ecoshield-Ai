import { useState, useRef, useCallback } from 'react'
import { Upload, FileText, X, Loader, ArrowRight, Shield } from 'lucide-react'

export default function UploadPanel({ onAnalyze, loading, progress, progressLabel }) {
  const [file,     setFile]     = useState(null)
  const [dragging, setDragging] = useState(false)
  const inputRef = useRef(null)

  const acceptFile = useCallback((f) => {
    if (f && f.type === 'application/pdf') {
      setFile(f)
    } else if (f) {
      alert('Please upload a PDF file.')
    }
  }, [])

  const onDrop      = useCallback((e) => { e.preventDefault(); setDragging(false); acceptFile(e.dataTransfer.files[0]) }, [acceptFile])
  const onDragOver  = (e) => { e.preventDefault(); setDragging(true) }
  const onDragLeave = () => setDragging(false)
  const onInput     = (e) => acceptFile(e.target.files[0])
  const clearFile   = (e) => { e.stopPropagation(); setFile(null); if (inputRef.current) inputRef.current.value = '' }

  const fmtSize = (bytes) => {
    if (bytes < 1024)       return `${bytes} B`
    if (bytes < 1024 ** 2)  return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / 1024 ** 2).toFixed(1)} MB`
  }

  const displayProgress = Math.min(Math.max(progress || 0, 0), 100)

  return (
    <div className="card noise-bg" style={{ padding: '28px', display: 'flex', flexDirection: 'column', gap: '20px' }}>

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between' }}>
        <div>
          <h2 style={{ fontFamily: 'Syne, sans-serif', fontWeight: 700, color: '#fff', fontSize: '16px', margin: 0 }}>
            Upload ESG Report
          </h2>
          <p style={{ color: '#64748b', fontSize: '12px', marginTop: '4px', fontFamily: 'DM Sans, sans-serif' }}>
            Annual reports, sustainability reports, integrated reports
          </p>
        </div>
        <span className="badge-sky" style={{ fontSize: '10px' }}>PDF only</span>
      </div>

      {/* Drop zone */}
      <div
        onClick={() => !file && !loading && inputRef.current?.click()}
        onDrop={onDrop}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        style={{
          position: 'relative',
          borderRadius: '12px',
          border: `2px dashed ${file ? '#10b981' : dragging ? '#38bdf8' : '#1c2a3a'}`,
          background: file ? 'rgba(16,185,129,0.04)' : dragging ? 'rgba(56,189,248,0.04)' : 'rgba(17,24,39,0.4)',
          cursor: file || loading ? 'default' : 'pointer',
          transition: 'all 0.2s',
          minHeight: '140px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          overflow: 'hidden',
        }}
      >
        {/* Loading overlay */}
        {loading && (
          <div style={{
            position: 'absolute', inset: 0,
            display: 'flex', flexDirection: 'column',
            alignItems: 'center', justifyContent: 'center',
            gap: '12px', background: 'rgba(6,9,18,0.6)',
            zIndex: 2,
          }}>
            {/* Background fill */}
            <div style={{
              position: 'absolute', inset: 0,
              background: 'rgba(16,185,129,0.06)',
              width: `${displayProgress}%`,
              transition: 'width 0.5s ease-out',
              transformOrigin: 'left',
            }} />
            <Loader size={26} color="#10b981" style={{ animation: 'spin 1s linear infinite', position: 'relative' }} />
            <div style={{ position: 'relative', textAlign: 'center' }}>
              <div style={{ fontSize: '13px', color: '#fff', fontWeight: 500, fontFamily: 'DM Sans, sans-serif' }}>
                {progressLabel || 'Processing…'}
              </div>
              <div style={{ fontSize: '11px', color: '#64748b', fontFamily: 'DM Mono, monospace', marginTop: '4px' }}>
                {displayProgress}% complete
              </div>
            </div>
            {/* Progress bar */}
            <div style={{
              position: 'relative',
              width: '180px', height: '3px',
              background: '#1c2a3a',
              borderRadius: '2px', overflow: 'hidden',
            }}>
              <div style={{
                height: '100%',
                background: '#10b981',
                borderRadius: '2px',
                width: `${displayProgress}%`,
                transition: 'width 0.5s ease-out',
              }} />
            </div>
          </div>
        )}

        {/* File selected state */}
        {!loading && file && (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '10px', padding: '24px' }}>
            <div style={{
              width: '48px', height: '48px', borderRadius: '14px',
              background: 'rgba(16,185,129,0.1)',
              border: '1px solid rgba(16,185,129,0.3)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <FileText size={22} color="#10b981" />
            </div>
            <div style={{ textAlign: 'center' }}>
              <div style={{
                fontSize: '13px', fontWeight: 500, color: '#fff',
                maxWidth: '280px', overflow: 'hidden',
                textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                fontFamily: 'DM Sans, sans-serif',
              }}>
                {file.name}
              </div>
              <div style={{ fontSize: '11px', color: '#64748b', fontFamily: 'DM Mono, monospace', marginTop: '2px' }}>
                {fmtSize(file.size)}
              </div>
            </div>
            <button
              onClick={clearFile}
              style={{
                display: 'flex', alignItems: 'center', gap: '4px',
                background: 'none', border: 'none', cursor: 'pointer',
                color: '#475569', fontSize: '11px', fontFamily: 'DM Sans, sans-serif',
              }}
              onMouseEnter={e => e.currentTarget.style.color = '#f43f5e'}
              onMouseLeave={e => e.currentTarget.style.color = '#475569'}
            >
              <X size={11} /> Remove file
            </button>
          </div>
        )}

        {/* Empty state */}
        {!loading && !file && (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '12px', padding: '28px' }}>
            <div style={{
              width: '48px', height: '48px', borderRadius: '14px',
              background: dragging ? 'rgba(56,189,248,0.1)' : 'rgba(255,255,255,0.04)',
              border: `1px solid ${dragging ? 'rgba(56,189,248,0.4)' : 'rgba(255,255,255,0.08)'}`,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              transition: 'all 0.2s',
            }}>
              <Upload size={20} color={dragging ? '#38bdf8' : '#475569'} />
            </div>
            <div style={{ textAlign: 'center' }}>
              <div style={{ fontSize: '13px', color: '#94a3b8', fontFamily: 'DM Sans, sans-serif' }}>
                <span style={{ color: '#10b981', fontWeight: 500 }}>Click to browse</span>
                {' '}or drag & drop
              </div>
              <div style={{ fontSize: '11px', color: '#475569', fontFamily: 'DM Mono, monospace', marginTop: '4px' }}>
                Max 50 MB · PDF only
              </div>
            </div>
          </div>
        )}
      </div>

      <input
        ref={inputRef}
        type="file"
        accept="application/pdf"
        onChange={onInput}
        style={{ display: 'none' }}
      />

      {/* Feature pills */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '8px' }}>
        {[
          { label: 'Emission Scopes', sub: '17 ESG fields'       },
          { label: 'Greenwashing',    sub: 'Pattern detection'    },
          { label: 'Risk Verdict',    sub: 'Green / Yellow / Red' },
        ].map(({ label, sub }) => (
          <div key={label} style={{
            background: 'rgba(255,255,255,0.02)',
            border: '1px solid rgba(255,255,255,0.06)',
            borderRadius: '10px', padding: '10px',
            textAlign: 'center',
          }}>
            <div style={{ fontSize: '11px', fontWeight: 500, color: '#cbd5e1', fontFamily: 'DM Sans, sans-serif' }}>
              {label}
            </div>
            <div style={{ fontSize: '10px', color: '#475569', fontFamily: 'DM Mono, monospace', marginTop: '2px' }}>
              {sub}
            </div>
          </div>
        ))}
      </div>

      {/* Submit button */}
      <button
        onClick={() => file && !loading && onAnalyze(file)}
        disabled={!file || loading}
        style={{
          display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px',
          width: '100%', padding: '12px',
          borderRadius: '10px', border: 'none',
          background: !file || loading ? 'rgba(16,185,129,0.3)' : '#10b981',
          color: !file || loading ? 'rgba(0,0,0,0.4)' : '#000',
          fontFamily: 'Syne, sans-serif', fontWeight: 600,
          fontSize: '14px', cursor: !file || loading ? 'not-allowed' : 'pointer',
          transition: 'all 0.15s',
        }}
      >
        {loading
          ? <><Loader size={15} style={{ animation: 'spin 1s linear infinite' }} /> Analysing Report…</>
          : <><Shield size={15} /> Run ESG Analysis <ArrowRight size={13} /></>
        }
      </button>

      <p style={{
        textAlign: 'center', fontSize: '11px', color: '#334155',
        fontFamily: 'DM Mono, monospace',
      }}>
        Analysis typically takes 30–90 seconds
      </p>

      <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
    </div>
  )
}