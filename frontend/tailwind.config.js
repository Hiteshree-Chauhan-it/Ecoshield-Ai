/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        display: ['Syne', 'sans-serif'],
        body:    ['DM Sans', 'sans-serif'],
        mono:    ['DM Mono', 'monospace'],
      },
      colors: {
        slate: {
          950: '#060912',
          900: '#0b1120',
          800: '#111827',
          750: '#151e2d',
          700: '#1c2a3a',
          600: '#243447',
          500: '#334155',
        },
        emerald: {
          400: '#34d399',
          500: '#10b981',
          600: '#059669',
        },
        amber: {
          400: '#fbbf24',
          500: '#f59e0b',
        },
        rose: {
          400: '#fb7185',
          500: '#f43f5e',
        },
        sky: {
          400: '#38bdf8',
          500: '#0ea5e9',
        }
      },
      animation: {
        'pulse-slow':   'pulse 3s cubic-bezier(0.4,0,0.6,1) infinite',
        'fade-in':      'fadeIn 0.5s ease forwards',
        'slide-up':     'slideUp 0.4s ease forwards',
        'glow-green':   'glowGreen 2s ease-in-out infinite',
        'glow-amber':   'glowAmber 2s ease-in-out infinite',
        'glow-red':     'glowRed 2s ease-in-out infinite',
        'scan':         'scan 3s linear infinite',
      },
      keyframes: {
        fadeIn:    { from: { opacity: 0 }, to: { opacity: 1 } },
        slideUp:   { from: { opacity: 0, transform: 'translateY(20px)' }, to: { opacity: 1, transform: 'translateY(0)' } },
        glowGreen: { '0%,100%': { boxShadow: '0 0 20px rgba(16,185,129,0.3)' }, '50%': { boxShadow: '0 0 40px rgba(16,185,129,0.6)' } },
        glowAmber: { '0%,100%': { boxShadow: '0 0 20px rgba(245,158,11,0.3)' }, '50%': { boxShadow: '0 0 40px rgba(245,158,11,0.6)' } },
        glowRed:   { '0%,100%': { boxShadow: '0 0 20px rgba(244,63,94,0.3)' }, '50%': { boxShadow: '0 0 40px rgba(244,63,94,0.6)' } },
        scan:      { '0%': { top: '0%' }, '100%': { top: '100%' } },
      },
      backdropBlur: { xs: '2px' },
    }
  },
  plugins: []
}