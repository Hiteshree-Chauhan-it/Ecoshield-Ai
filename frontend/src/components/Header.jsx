import { useState } from 'react'
import { Leaf, Activity, X, Linkedin, Github, Instagram, Monitor, Server, Sun, Moon } from 'lucide-react'
import { useTheme } from '../context/ThemeContext'

// ─────────────────────────────────────────────────────────────────────────────
// Developer data — update names/links as needed
// ─────────────────────────────────────────────────────────────────────────────
const DEVELOPERS = [
  {
    name:     'Priyanshi Gajiwala',
    nickname: '"The Frontend Fanatic"',
    role:     'Frontend Developer',
    icon:     Monitor,
    initials: 'PG',
    desc:
      'Bringing ideas to life, one pixel at a time. Priyanshi is the craft wizard who turns wireframes into responsive, sleek, and interactive user interfaces that keep users engaged and coming back for more.',
    linkedin: '#',
    github:   '#',
    instagram:'#',
  },
  {
    name:     'Hiteshree Chauhan',
    nickname: '"The Backend Boss"',
    role:     'Backend Developer',
    icon:     Server,
    initials: 'HC',
    desc:
      'Building the logic behind the magic. Hiteshree architects and maintains the core foundation of Ecoshield AI — APIs, data pipelines, server handling — ensuring everything works seamlessly behind the scenes.',
    linkedin: '#',
    github:   '#',
    instagram:'#',
  },
]

// ─────────────────────────────────────────────────────────────────────────────
// Social icon button
// ─────────────────────────────────────────────────────────────────────────────
function SocialBtn({ href, Icon }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      style={{
        width: '34px', height: '34px',
        borderRadius: '8px',
        border: '1px solid rgba(16,185,129,0.35)',
        background: 'rgba(16,185,129,0.08)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        color: '#10b981',
        transition: 'all 0.15s',
        cursor: 'pointer',
        textDecoration: 'none',
      }}
      onMouseEnter={e => {
        e.currentTarget.style.background = 'rgba(16,185,129,0.22)'
        e.currentTarget.style.borderColor = '#10b981'
      }}
      onMouseLeave={e => {
        e.currentTarget.style.background = 'rgba(16,185,129,0.08)'
        e.currentTarget.style.borderColor = 'rgba(16,185,129,0.35)'
      }}
    >
      <Icon size={15} />
    </a>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// Developer card — mirrors the reference design with Ecoshield AI colors
// ─────────────────────────────────────────────────────────────────────────────
function DevCard({ dev }) {
  const RoleIcon = dev.icon

  return (
    <div
      style={{
        background: 'rgba(4, 18, 10, 0.9)',
        border: '1.5px solid rgba(16,185,129,0.30)',
        borderRadius: '14px',
        padding: '22px',
        display: 'flex',
        flexDirection: 'column',
        gap: '14px',
        transition: 'border-color 0.2s, box-shadow 0.2s',
      }}
      onMouseEnter={e => {
        e.currentTarget.style.borderColor = 'rgba(16,185,129,0.65)'
        e.currentTarget.style.boxShadow   = '0 0 28px rgba(16,185,129,0.10)'
      }}
      onMouseLeave={e => {
        e.currentTarget.style.borderColor = 'rgba(16,185,129,0.30)'
        e.currentTarget.style.boxShadow   = 'none'
      }}
    >
      {/* Top: avatar + name + role icon */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>

          {/* Avatar circle with gradient */}
          <div style={{
            width: '58px', height: '58px', borderRadius: '50%',
            background: 'radial-gradient(circle at 35% 35%, #10b981, #064e3b)',
            border: '2px solid rgba(16,185,129,0.5)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontFamily: 'Syne, sans-serif', fontWeight: 700,
            fontSize: '17px', color: '#fff', flexShrink: 0,
            letterSpacing: '0.5px',
          }}>
            {dev.initials}
          </div>

          {/* Name + nickname */}
          <div>
            <div style={{
              fontFamily: 'Syne, sans-serif', fontWeight: 700,
              fontSize: '15px', color: '#ffffff', lineHeight: 1.2,
            }}>
              {dev.name}
            </div>
            <div style={{
              fontFamily: 'DM Sans, sans-serif',
              fontSize: '12px', color: '#10b981',
              marginTop: '3px',
            }}>
              {dev.nickname}
            </div>
          </div>
        </div>

        {/* Role icon badge (top right) */}
        <div style={{
          width: '38px', height: '38px', borderRadius: '9px',
          background: 'rgba(16,185,129,0.10)',
          border: '1px solid rgba(16,185,129,0.28)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          flexShrink: 0,
        }}>
          <RoleIcon size={18} color="#10b981" />
        </div>
      </div>

      {/* Divider */}
      <div style={{ height: '1px', background: 'rgba(16,185,129,0.10)' }} />

      {/* Description */}
      <p style={{
        fontFamily: 'DM Sans, sans-serif',
        fontSize: '12.5px', color: '#94a3b8',
        lineHeight: '1.72', margin: 0,
      }}>
        {dev.desc}
      </p>

      {/* Social icons */}
      <div style={{ display: 'flex', gap: '8px', paddingTop: '2px' }}>
        <SocialBtn href={dev.linkedin}  Icon={Linkedin}  />
        <SocialBtn href={dev.github}    Icon={Github}    />
        <SocialBtn href={dev.instagram} Icon={Instagram} />
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// About modal
// ─────────────────────────────────────────────────────────────────────────────
function AboutModal({ onClose }) {
  const [tab, setTab] = useState('team')

  return (
    <div
      style={{
        position: 'fixed', inset: 0, zIndex: 50,
        background: 'rgba(0,0,0,0.72)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        padding: '20px',
        backdropFilter: 'blur(4px)',
      }}
      onClick={onClose}
    >
      <div
        onClick={e => e.stopPropagation()}
        style={{
          background: '#060f0a',
          border: '1px solid rgba(16,185,129,0.18)',
          borderRadius: '18px',
          width: '100%', maxWidth: '780px',
          maxHeight: '90vh', overflowY: 'auto',
          padding: '28px',
          position: 'relative',
          boxShadow: '0 0 60px rgba(16,185,129,0.07)',
        }}
      >
        {/* Close button */}
        <button
          onClick={onClose}
          style={{
            position: 'absolute', top: '16px', right: '16px',
            background: 'rgba(255,255,255,0.05)',
            border: '1px solid rgba(255,255,255,0.1)',
            borderRadius: '8px', cursor: 'pointer', color: '#64748b',
            width: '30px', height: '30px',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}
          onMouseEnter={e => { e.currentTarget.style.color = '#f43f5e' }}
          onMouseLeave={e => { e.currentTarget.style.color = '#64748b' }}
        >
          <X size={15} />
        </button>

        {/* Modal heading */}
        <div style={{ textAlign: 'center', marginBottom: '22px' }}>
          <h2 style={{
            fontFamily: 'Syne, sans-serif', fontWeight: 800,
            fontSize: '26px', color: '#fff', margin: 0,
          }}>
            Meet{' '}
            <span style={{ color: '#10b981' }}>Our Team</span>
          </h2>
          <p style={{
            fontFamily: 'DM Sans, sans-serif', fontSize: '13px',
            color: '#64748b', marginTop: '6px',
          }}>
            The minds powering Ecoshield AI ✦
          </p>
        </div>

        {/* Tab switcher */}
        <div style={{
          display: 'flex', gap: '6px', marginBottom: '22px',
          background: 'rgba(255,255,255,0.03)',
          border: '1px solid rgba(255,255,255,0.06)',
          borderRadius: '10px', padding: '4px',
        }}>
          {[
            { id: 'team',    label: '👩‍💻  Developers'         },
            { id: 'website', label: 'ℹ️  About the Website' },
          ].map(({ id, label }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              style={{
                flex: 1, padding: '8px 0', borderRadius: '7px', border: 'none',
                cursor: 'pointer', fontSize: '13px',
                fontFamily: 'DM Sans, sans-serif', fontWeight: 500,
                transition: 'all 0.15s',
                background: tab === id ? 'rgba(16,185,129,0.12)' : 'transparent',
                color:      tab === id ? '#10b981' : '#64748b',
              }}
            >
              {label}
            </button>
          ))}
        </div>

        {/* ── Developers tab ────────────────────────────── */}
        {tab === 'team' && (
          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
            gap: '16px',
          }}>
            {DEVELOPERS.map(dev => <DevCard key={dev.name} dev={dev} />)}
          </div>
        )}

        {/* ── About Website tab ─────────────────────────── */}
        {tab === 'website' && (
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '18px' }}>
              <div style={{
                width: '42px', height: '42px', borderRadius: '12px',
                background: 'rgba(16,185,129,0.1)',
                border: '1px solid rgba(16,185,129,0.28)',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
              }}>
                <Leaf size={18} color="#10b981" />
              </div>
              <div>
                <div style={{ fontFamily: 'Syne, sans-serif', fontWeight: 700, color: '#fff', fontSize: '17px' }}>
                  Ecoshield AI
                </div>
                <div style={{ color: '#64748b', fontSize: '11px', fontFamily: 'DM Mono, monospace', marginTop: '2px' }}>
                  ESG Fraud Detection System
                </div>
              </div>
            </div>

            <p style={{ color: '#94a3b8', fontSize: '13px', lineHeight: '1.75', marginBottom: '20px', fontFamily: 'DM Sans, sans-serif' }}>
              Ecoshield AI is an intelligent ESG fraud detection platform designed to help
              investors, analysts, and regulators identify greenwashing and data misreporting
              in corporate sustainability reports using AI-powered pipeline analysis.
            </p>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2,1fr)', gap: '10px', marginBottom: '16px' }}>
              {[
                { label: 'ESG Fields Analysed', value: '17' },
                { label: 'Analytical Engines',  value: '6'  },
                { label: 'Risk Levels',          value: '3'  },
                { label: 'API Endpoints',        value: '20+'},
              ].map(({ label, value }) => (
                <div key={label} style={{
                  background: 'rgba(16,185,129,0.04)',
                  border: '1px solid rgba(16,185,129,0.13)',
                  borderRadius: '12px', padding: '14px',
                }}>
                  <div style={{ color: '#10b981', fontSize: '24px', fontFamily: 'Syne, sans-serif', fontWeight: 800 }}>{value}</div>
                  <div style={{ color: '#64748b', fontSize: '11px', fontFamily: 'DM Mono, monospace', marginTop: '3px' }}>{label}</div>
                </div>
              ))}
            </div>

            <div style={{
              background: 'rgba(16,185,129,0.04)',
              border: '1px solid rgba(16,185,129,0.13)',
              borderRadius: '12px', padding: '14px',
            }}>
              <div style={{ color: '#10b981', fontSize: '10px', fontFamily: 'DM Mono, monospace', letterSpacing: '0.08em', marginBottom: '6px' }}>
                TECH STACK
              </div>
              <div style={{ color: '#94a3b8', fontSize: '12px', lineHeight: 1.7, fontFamily: 'DM Sans, sans-serif' }}>
                FastAPI · Python · PyMuPDF · pdfplumber · React · Vite · Tailwind CSS · Recharts
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// Theme toggle button
// ─────────────────────────────────────────────────────────────────────────────
function ThemeToggle() {
  const { theme, toggle } = useTheme()
  const isDark = theme === 'dark'

  return (
    <button
      onClick={toggle}
      title={isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
      style={{
        display: 'flex', alignItems: 'center', gap: '5px',
        padding: '7px 12px',
        borderRadius: '9px',
        border: '1px solid rgba(255,255,255,0.09)',
        background: isDark ? 'rgba(251,191,36,0.06)' : 'rgba(71,85,105,0.08)',
        cursor: 'pointer',
        transition: 'all 0.15s',
        color: isDark ? '#fbbf24' : '#475569',
        fontSize: '12px',
        fontFamily: 'DM Sans, sans-serif',
        fontWeight: 500,
      }}
      onMouseEnter={e => {
        e.currentTarget.style.background = isDark
          ? 'rgba(251,191,36,0.14)'
          : 'rgba(71,85,105,0.15)'
        e.currentTarget.style.borderColor = isDark
          ? 'rgba(251,191,36,0.35)'
          : 'rgba(71,85,105,0.3)'
      }}
      onMouseLeave={e => {
        e.currentTarget.style.background = isDark
          ? 'rgba(251,191,36,0.06)'
          : 'rgba(71,85,105,0.08)'
        e.currentTarget.style.borderColor = 'rgba(255,255,255,0.09)'
      }}
    >
      {isDark
        ? <><Sun  size={14} color="#fbbf24" /> <span style={{ color: '#fbbf24' }}>Light</span></>
        : <><Moon size={14} color="#475569" /> <span style={{ color: '#475569' }}>Dark</span></>
      }
    </button>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// Main Header export
// ─────────────────────────────────────────────────────────────────────────────
export default function Header({ status }) {
  const [showAbout, setShowAbout] = useState(false)
  const [activeNav, setActiveNav] = useState('dashboard')
  const { theme } = useTheme()
  const isDark = theme === 'dark'

  const hBg        = isDark ? 'rgba(6,9,18,0.90)'      : 'rgba(240,244,240,0.93)'
  const hBorder    = isDark ? 'rgba(255,255,255,0.06)'  : 'rgba(0,0,0,0.09)'
  const navBg      = isDark ? 'rgba(255,255,255,0.03)'  : 'rgba(0,0,0,0.04)'
  const navBorder  = isDark ? 'rgba(255,255,255,0.07)'  : 'rgba(0,0,0,0.08)'
  const activeBg   = isDark ? 'rgba(255,255,255,0.08)'  : 'rgba(0,0,0,0.07)'
  const activeText = isDark ? '#ffffff' : '#0a1a0a'
  const mutedText  = isDark ? '#64748b' : '#64748b'

  return (
    <>
      <header style={{
        position: 'relative', zIndex: 10,
        display: 'flex', alignItems: 'center',
        justifyContent: 'space-between',
        padding: '0 32px', height: '64px',
        borderBottom: `1px solid ${hBorder}`,
        background: hBg,
        backdropFilter: 'blur(12px)',
        transition: 'background 0.3s',
      }}>

        {/* Logo */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexShrink: 0 }}>
          <div style={{
            width: '36px', height: '36px', borderRadius: '10px',
            background: 'rgba(16,185,129,0.1)',
            border: '1px solid rgba(16,185,129,0.3)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            position: 'relative',
          }}>
            <Leaf size={16} color="#10b981" />
            <span style={{
              position: 'absolute', top: '-3px', right: '-3px',
              width: '9px', height: '9px', borderRadius: '50%',
              background: '#10b981',
              border: `2px solid ${isDark ? '#060912' : '#f0f4f0'}`,
            }} />
          </div>
          <div>
            <div style={{
              fontFamily: 'Syne, sans-serif', fontWeight: 700,
              color: isDark ? '#fff' : '#0a1a0a',
              fontSize: '15px', letterSpacing: '-0.3px',
            }}>
              Ecoshield AI
            </div>
            <div style={{
              fontFamily: 'DM Mono, monospace', fontSize: '10px',
              color: '#475569', letterSpacing: '0.05em',
            }}>
              ESG Fraud Detection
            </div>
          </div>
        </div>

        {/* Nav pill — Dashboard | About Us | ─── | 🌙 Toggle */}
        <nav style={{
          display: 'flex', alignItems: 'center', gap: '4px',
          background: navBg,
          border: `1px solid ${navBorder}`,
          borderRadius: '12px', padding: '4px',
        }}>
          <button
            onClick={() => setActiveNav('dashboard')}
            style={{
              padding: '7px 18px', borderRadius: '9px', border: 'none',
              cursor: 'pointer', fontSize: '13px',
              fontFamily: 'DM Sans, sans-serif', fontWeight: 500,
              transition: 'all 0.15s',
              background: activeNav === 'dashboard' ? activeBg : 'transparent',
              color:      activeNav === 'dashboard' ? activeText : mutedText,
            }}
          >
            Dashboard
          </button>

          <button
            onClick={() => setShowAbout(true)}
            style={{
              padding: '7px 18px', borderRadius: '9px', border: 'none',
              cursor: 'pointer', fontSize: '13px',
              fontFamily: 'DM Sans, sans-serif', fontWeight: 500,
              background: 'transparent', color: mutedText,
              transition: 'all 0.15s',
            }}
            onMouseEnter={e => { e.currentTarget.style.color = activeText }}
            onMouseLeave={e => { e.currentTarget.style.color = mutedText  }}
          >
            About Us
          </button>

          {/* Visual separator */}
          <div style={{
            width: '1px', height: '20px', margin: '0 2px',
            background: isDark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.1)',
          }} />

          {/* Light / Dark toggle */}
          <ThemeToggle />
        </nav>

        {/* Status pill */}
        <div style={{ flexShrink: 0 }}>
          {status === 'idle' && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: '#475569', fontFamily: 'DM Mono, monospace' }}>
              <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: '#334155', display: 'inline-block' }} />
              Ready
            </div>
          )}
          {status === 'loading' && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: '#fbbf24', fontFamily: 'DM Mono, monospace' }}>
              <Activity size={12} />
              Analysing…
            </div>
          )}
          {status === 'done' && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: '#10b981', fontFamily: 'DM Mono, monospace' }}>
              <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: '#10b981', display: 'inline-block' }} />
              Complete
            </div>
          )}
          {status === 'error' && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: '#f43f5e', fontFamily: 'DM Mono, monospace' }}>
              <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: '#f43f5e', display: 'inline-block' }} />
              Error
            </div>
          )}
        </div>
      </header>

      {showAbout && <AboutModal onClose={() => setShowAbout(false)} />}
    </>
  )
}